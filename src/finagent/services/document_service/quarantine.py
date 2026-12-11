"""Record a supervisor's review without releasing quarantined content."""

from datetime import UTC, datetime
from typing import Annotated, Any
from uuid import UUID

from pydantic import BaseModel, ConfigDict, StringConstraints
from sqlalchemy import select
from sqlalchemy.orm import Session

from finagent.core.errors import AppError, ErrorCode, not_found
from finagent.database.models import DocumentVersion, QuarantineRecord
from finagent.security.authorization.policy import Permission, PrincipalContext, Role, require
from finagent.services.audit_service import writer as audit
from finagent.services.document_service.queries import load_scoped_document


class QuarantineReview(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)
    version_id: UUID
    reason: Annotated[str, StringConstraints(strip_whitespace=True, min_length=10, max_length=500)]


def review(
    session: Session, ctx: PrincipalContext, document_id: str, body: QuarantineReview
) -> dict[str, Any]:
    require(ctx, Permission.QUARANTINE_REVIEW)
    if Role.AML_SUPERVISOR not in ctx.direct_roles:
        raise AppError(ErrorCode.FORBIDDEN)
    if not ctx.mfa_satisfied:
        raise AppError(ErrorCode.MFA_REQUIRED)
    found = load_scoped_document(session, ctx, document_id, for_update=True)
    if found is None:
        raise not_found()
    doc, case = found
    version = session.scalar(
        select(DocumentVersion)
        .where(
            DocumentVersion.tenant_id == ctx.tenant_id,
            DocumentVersion.document_id == doc.id,
            DocumentVersion.id == body.version_id,
        )
        .with_for_update()
    )
    if version is None:
        raise not_found()
    record = session.scalar(
        select(QuarantineRecord)
        .where(
            QuarantineRecord.tenant_id == ctx.tenant_id,
            QuarantineRecord.document_version_id == version.id,
        )
        .with_for_update()
    )
    if record is None:
        raise not_found()
    if record.status != "OPEN" or version.status != "QUARANTINED":
        raise AppError(ErrorCode.VERSION_CONFLICT, "This quarantine is no longer open; reload the document.")
    record.status = "CLOSED"
    record.resolved_at = datetime.now(UTC)
    record.resolved_by = ctx.principal_id
    record.resolution_note = body.reason
    audit.record(
        session,
        tenant_id=doc.tenant_id,
        action="QUARANTINE_REVIEWED",
        object_type="document",
        object_id=str(doc.id),
        outcome="SUCCESS",
        actor_principal_id=ctx.principal_id,
        actor_kind=ctx.kind.value,
        case_id=case.id,
        details={
            "version_id": str(version.id),
            "quarantine_id": str(record.id),
            "reason": body.reason,
            "file_status": "QUARANTINED",
        },
    )
    session.flush()
    return {"review_status": "CLOSED", "file_status": version.status}
