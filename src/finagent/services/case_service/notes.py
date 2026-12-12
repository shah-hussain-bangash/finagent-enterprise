"""Case-scoped, append-only analyst notes."""

from __future__ import annotations

import uuid
from typing import Any

from sqlalchemy import select, tuple_
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.orm import Session

from finagent.core.errors import AppError, ErrorCode, not_found
from finagent.database.models import CaseNote, CaseNotePayload
from finagent.domain.states import CASE_TERMINAL, CaseStatus
from finagent.security.authorization.policy import Permission, PrincipalContext, require
from finagent.services.audit_service import writer as audit
from finagent.services.case_service.queries import load_scoped_case


def check_permission(
    session: Session, ctx: PrincipalContext, permission: Permission, operation: str
) -> AppError | None:
    """Record permission denial before the caller returns the original error."""
    try:
        require(ctx, permission)
    except AppError as exc:
        if exc.code not in (ErrorCode.FORBIDDEN, ErrorCode.MFA_REQUIRED):
            raise
        audit.record(
            session,
            tenant_id=ctx.tenant_id,
            action="CASE_NOTES_PERMISSION_DENIED",
            object_type="case",
            object_id=None,
            outcome=exc.code.value,
            actor_principal_id=ctx.principal_id,
            actor_kind=ctx.kind.value,
            details={"operation": operation},
        )
        return exc
    return None


def _view(note: CaseNote, body: str | None) -> dict[str, Any]:
    return {
        "note_id": str(note.id),
        "author_id": str(note.author_id),
        "follow_up_to": str(note.follow_up_to) if note.follow_up_to else None,
        "body": body,
        "created_at": note.created_at.isoformat(),
    }


def list_notes(
    session: Session,
    ctx: PrincipalContext,
    case_id: str,
    before: uuid.UUID | None = None,
    at: uuid.UUID | None = None,
) -> dict[str, Any] | None:
    require(ctx, Permission.CASE_READ)
    case = load_scoped_case(session, ctx, case_id)
    if case is None:
        audit.record(
            session,
            tenant_id=ctx.tenant_id,
            action="CASE_NOTES_READ_DENIED_OR_ABSENT",
            object_type="case",
            object_id=None,
            outcome="NOT_FOUND",
            actor_principal_id=ctx.principal_id,
            actor_kind=ctx.kind.value,
        )
        return None
    statement = select(CaseNote).where(CaseNote.tenant_id == ctx.tenant_id, CaseNote.case_id == case.id)
    if before is not None and at is not None:
        raise AppError(ErrorCode.MALFORMED_REQUEST, "Choose one notes history position.")
    anchor_id = before or at
    if anchor_id is not None:
        anchor = session.scalar(statement.where(CaseNote.id == anchor_id))
        if anchor is None:
            raise not_found()
        position = tuple_(CaseNote.created_at, CaseNote.id)
        statement = statement.where(
            position < (anchor.created_at, anchor.id)
            if before
            else position <= (anchor.created_at, anchor.id)
        )
    notes = list(
        session.scalars(statement.order_by(CaseNote.created_at.desc(), CaseNote.id.desc()).limit(51))
    )
    page = notes[:50]
    payloads = {
        payload.note_id: payload.body
        for payload in session.scalars(
            select(CaseNotePayload).where(
                CaseNotePayload.tenant_id == ctx.tenant_id,
                CaseNotePayload.note_id.in_([note.id for note in page]),
            )
        )
    }
    audit.record(
        session,
        tenant_id=ctx.tenant_id,
        action="CASE_NOTES_READ",
        object_type="case",
        object_id=str(case.id),
        outcome="SUCCESS",
        actor_principal_id=ctx.principal_id,
        actor_kind=ctx.kind.value,
        case_id=case.id,
        details={"returned_count": len(page), "has_more": len(notes) > 50},
    )
    return {
        "items": [_view(note, payloads.get(note.id)) for note in page],
        "has_more": len(notes) > 50,
        "next_before": str(page[-1].id) if len(notes) > 50 else None,
    }


def search_notes(session: Session, ctx: PrincipalContext, case_id: str, query: str) -> dict[str, Any] | None:
    """Search note content within an authorized case, without auditing the query or content."""
    require(ctx, Permission.CASE_READ)
    case = load_scoped_case(session, ctx, case_id)
    if case is None:
        audit.record(
            session,
            tenant_id=ctx.tenant_id,
            action="CASE_NOTES_SEARCH_DENIED_OR_ABSENT",
            object_type="case",
            object_id=None,
            outcome="NOT_FOUND",
            actor_principal_id=ctx.principal_id,
            actor_kind=ctx.kind.value,
        )
        return None
    rows = list(
        session.execute(
            select(CaseNote, CaseNotePayload.body)
            .join(
                CaseNotePayload,
                (CaseNotePayload.tenant_id == CaseNote.tenant_id) & (CaseNotePayload.note_id == CaseNote.id),
            )
            .where(
                CaseNote.tenant_id == ctx.tenant_id,
                CaseNote.case_id == case.id,
                CaseNotePayload.body.icontains(query, autoescape=True),
            )
            .order_by(CaseNote.created_at.desc(), CaseNote.id.desc())
            .limit(21)
        )
    )
    audit.record(
        session,
        tenant_id=ctx.tenant_id,
        action="CASE_NOTES_SEARCHED",
        object_type="case",
        object_id=str(case.id),
        outcome="SUCCESS",
        actor_principal_id=ctx.principal_id,
        actor_kind=ctx.kind.value,
        case_id=case.id,
        details={"returned_count": min(len(rows), 20), "limited": len(rows) > 20},
    )
    return {"items": [_view(note, body) for note, body in rows[:20]], "limited": len(rows) > 20}


def add_note(
    session: Session,
    ctx: PrincipalContext,
    case_id: str,
    note_id: uuid.UUID,
    body: str,
    follow_up_to: uuid.UUID | None = None,
) -> dict[str, Any] | None:
    require(ctx, Permission.CASE_UPDATE)
    case = load_scoped_case(session, ctx, case_id, for_update=True)
    if case is None:
        audit.record(
            session,
            tenant_id=ctx.tenant_id,
            action="CASE_NOTE_WRITE_DENIED_OR_ABSENT",
            object_type="case",
            object_id=None,
            outcome="NOT_FOUND",
            actor_principal_id=ctx.principal_id,
            actor_kind=ctx.kind.value,
        )
        return None
    if CaseStatus(case.status) in CASE_TERMINAL:
        raise AppError(ErrorCode.CASE_INVALID_STATE, "Notes cannot be added to a closed case.")
    if ctx.principal_id is None:
        raise AppError(ErrorCode.FORBIDDEN, "A named principal is required to create a note.")
    if follow_up_to is not None:
        parent = session.scalar(
            select(CaseNote.id).where(
                CaseNote.tenant_id == ctx.tenant_id, CaseNote.case_id == case.id, CaseNote.id == follow_up_to
            )
        )
        if parent is None or follow_up_to == note_id:
            raise not_found()
    inserted = session.scalar(
        insert(CaseNote)
        .values(
            id=note_id,
            tenant_id=ctx.tenant_id,
            case_id=case.id,
            author_id=ctx.principal_id,
            follow_up_to=follow_up_to,
        )
        .on_conflict_do_nothing(index_elements=[CaseNote.id])
        .returning(CaseNote.id)
    )
    note = session.scalar(select(CaseNote).where(CaseNote.id == note_id, CaseNote.tenant_id == ctx.tenant_id))
    if (
        note is None
        or note.case_id != case.id
        or note.author_id != ctx.principal_id
        or note.follow_up_to != follow_up_to
    ):
        raise AppError(ErrorCode.IDEMPOTENCY_CONFLICT, "This note identifier is already in use.")
    if inserted is not None:
        session.add(CaseNotePayload(tenant_id=ctx.tenant_id, note_id=note.id, body=body))
        audit.record(
            session,
            tenant_id=ctx.tenant_id,
            action="CASE_NOTE_ADDED",
            object_type="case_note",
            object_id=str(note.id),
            outcome="SUCCESS",
            actor_principal_id=ctx.principal_id,
            actor_kind=ctx.kind.value,
            case_id=case.id,
            details={"follow_up": follow_up_to is not None},
        )
    payload = session.scalar(
        select(CaseNotePayload).where(
            CaseNotePayload.tenant_id == ctx.tenant_id, CaseNotePayload.note_id == note.id
        )
    )
    if payload is None or payload.body != body:
        raise AppError(ErrorCode.IDEMPOTENCY_CONFLICT, "The original note content is unavailable or differs.")
    return _view(note, payload.body)
