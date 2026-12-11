from types import SimpleNamespace
from unittest.mock import MagicMock, patch
from uuid import uuid4

import pytest

from finagent.core.errors import AppError
from finagent.security.authorization.policy import PrincipalContext, PrincipalKind, Role
from finagent.services.document_service.quarantine import QuarantineReview, review


def context(role: Role, *, mfa: bool = True) -> PrincipalContext:
    return PrincipalContext(uuid4(), uuid4(), PrincipalKind.USER, frozenset({role}), mfa_satisfied=mfa)


def test_supervisor_review_preserves_file_quarantine() -> None:
    ctx = context(Role.AML_SUPERVISOR)
    version_id = uuid4()
    doc = SimpleNamespace(id=uuid4(), tenant_id=ctx.tenant_id)
    case = SimpleNamespace(id=uuid4())
    version = SimpleNamespace(id=version_id, status="QUARANTINED")
    record = SimpleNamespace(id=uuid4(), status="OPEN")
    session = MagicMock()
    session.scalar.side_effect = [version, record]
    body = QuarantineReview(version_id=version_id, reason="Reviewed flagged synthetic document")
    with (
        patch("finagent.services.document_service.quarantine.load_scoped_document", return_value=(doc, case)),
        patch("finagent.services.document_service.quarantine.audit.record") as audit,
    ):
        result = review(session, ctx, str(doc.id), body)
    assert result == {"review_status": "CLOSED", "file_status": "QUARANTINED"}
    assert record.status == "CLOSED" and record.resolved_by == ctx.principal_id
    assert record.resolution_note == body.reason and version.status == "QUARANTINED"
    audit.assert_called_once()


@pytest.mark.parametrize("ctx", [context(Role.ANALYST), context(Role.AML_SUPERVISOR, mfa=False)])
def test_review_rejects_unauthorized_or_unverified_principals(ctx: PrincipalContext) -> None:
    session = MagicMock()
    with pytest.raises(AppError):
        review(
            session,
            ctx,
            str(uuid4()),
            QuarantineReview(version_id=uuid4(), reason="A sufficient review reason"),
        )
    assert not session.mock_calls


def test_delegated_supervisor_cannot_record_review() -> None:
    ctx = PrincipalContext(
        uuid4(),
        uuid4(),
        PrincipalKind.USER,
        frozenset({Role.AML_SUPERVISOR}),
        mfa_satisfied=True,
        assigned_roles=frozenset(),
    )
    with pytest.raises(AppError):
        review(
            MagicMock(),
            ctx,
            str(uuid4()),
            QuarantineReview(version_id=uuid4(), reason="Review of flagged file"),
        )
