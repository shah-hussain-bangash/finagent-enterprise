"""Prepare a durable document-retention intent without dispatching deletion.

This is not yet connected to the retention executor. A committed PENDING intent is
not an authorization to delete: a future dispatcher must recheck holds and policy.
"""

from __future__ import annotations

import uuid
from datetime import UTC, datetime, timedelta
from typing import Any

from sqlalchemy import select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.orm import Session

from finagent.core.errors import AppError, ErrorCode, not_found
from finagent.database.models import (
    Case,
    Document,
    DocumentVersion,
    ExternalOperation,
    LegalHold,
    RetentionRule,
)
from finagent.domain.fingerprint import fingerprint
from finagent.security.authorization.policy import Permission, PrincipalContext, require
from finagent.services.audit_service import writer as audit

OPERATION_TYPE = "DOCUMENT_RETENTION_INTENT"


def prepare_intent(session: Session, ctx: PrincipalContext, version_id: uuid.UUID) -> dict[str, Any]:
    """Record metadata-only intent in the caller's transaction; never touch blob storage."""
    require(ctx, Permission.TENANT_ADMIN)
    case_id = session.scalar(
        select(Document.case_id)
        .join(
            DocumentVersion,
            (DocumentVersion.tenant_id == Document.tenant_id) & (DocumentVersion.document_id == Document.id),
        )
        .where(Document.tenant_id == ctx.tenant_id, DocumentVersion.id == version_id)
    )
    if case_id is None:
        raise not_found()
    case = session.scalar(
        select(Case).where(Case.tenant_id == ctx.tenant_id, Case.id == case_id).with_for_update()
    )
    if case is None:
        raise not_found()
    version = session.scalar(
        select(DocumentVersion)
        .join(
            Document,
            (Document.tenant_id == DocumentVersion.tenant_id) & (Document.id == DocumentVersion.document_id),
        )
        .where(
            Document.tenant_id == ctx.tenant_id, Document.case_id == case.id, DocumentVersion.id == version_id
        )
        .with_for_update(of=DocumentVersion)
    )
    if version is None:
        raise not_found()
    rule = session.scalar(
        select(RetentionRule).where(
            RetentionRule.tenant_id == ctx.tenant_id, RetentionRule.record_class == "document_content"
        )
    )
    held = session.scalar(
        select(LegalHold.id)
        .where(
            LegalHold.tenant_id == ctx.tenant_id,
            LegalHold.case_id == case.id,
            LegalHold.released_at.is_(None),
        )
        .limit(1)
    )
    if rule is None or rule.status != "APPROVED" or rule.retention_days is None or rule.retention_days <= 0:
        raise AppError(ErrorCode.CASE_INVALID_STATE, "No approved document retention period.")
    if (
        held is not None
        or case.status not in ("COMPLETED", "CANCELLED")
        or case.status_changed_at >= datetime.now(UTC) - timedelta(days=rule.retention_days)
        or version.storage_key is None
    ):
        raise AppError(ErrorCode.CASE_INVALID_STATE, "Document is not eligible for retention intent.")
    operation_key = f"document-version:{version.id}"
    request_hash = fingerprint(
        {
            "tenant_id": ctx.tenant_id,
            "case_id": case.id,
            "version_id": version.id,
            "storage_key": version.storage_key,
            "content_hash": version.sha256,
            "retention_days": rule.retention_days,
        }
    )
    created_id = session.scalar(
        insert(ExternalOperation)
        .values(
            id=uuid.uuid4(),
            tenant_id=ctx.tenant_id,
            case_id=case.id,
            operation_type=OPERATION_TYPE,
            operation_key=operation_key,
            target_system="document_storage",
            request_hash=request_hash,
            status="PENDING",
            attempts=0,
        )
        .on_conflict_do_nothing(constraint="uq_external_operation_key")
        .returning(ExternalOperation.id)
    )
    operation = session.scalar(
        select(ExternalOperation)
        .where(
            ExternalOperation.tenant_id == ctx.tenant_id,
            ExternalOperation.operation_type == OPERATION_TYPE,
            ExternalOperation.operation_key == operation_key,
        )
        .with_for_update()
    )
    if operation is None or operation.request_hash != request_hash or operation.status != "PENDING":
        raise AppError(ErrorCode.IDEMPOTENCY_CONFLICT, "Existing retention intent needs review.")
    if created_id:
        audit.record(
            session,
            tenant_id=ctx.tenant_id,
            action="DOCUMENT_RETENTION_INTENT_PREPARED",
            object_type="external_operation",
            object_id=str(operation.id),
            outcome="PENDING",
            actor_principal_id=ctx.principal_id,
            actor_kind=ctx.kind.value,
            case_id=case.id,
            details={"version_id": str(version.id), "deletion_dispatched": False},
        )
    return {"operation_id": str(operation.id), "status": "PENDING", "deletion_dispatched": False}
