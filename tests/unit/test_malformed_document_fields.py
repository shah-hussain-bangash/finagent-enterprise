from datetime import UTC, date, datetime, timedelta
from types import SimpleNamespace
from unittest.mock import Mock
from uuid import uuid4

import pytest

from finagent.agents import prep
from finagent.agents.contracts import AgentOutputModel
from finagent.agents.providers import _document
from finagent.agents.validation import ValidationContext, validate_output
from finagent.database.models import Alert, Case, EvidenceItem, EvidenceSnapshot
from finagent.domain.aml_calculations import CalcSet
from finagent.services.evidence_service.snapshots import compute_gaps, detect_conflicts


@pytest.mark.parametrize("fields_content", [{}, {"fields": []}])
def test_parsed_document_without_saved_fields_requires_review(fields_content):
    now = datetime(2026, 12, 1, tzinfo=UTC)
    alert = Alert(alert_type="TM_STRUCTURING", subject_refs=["synthetic"])
    doc = EvidenceItem(
        id=uuid4(),
        source_type="DOCUMENT_EXTRACTION",
        source_ref="synthetic-doc",
        content={"document_type": "PASSPORT", "status": "PARSED", **fields_content},
    )
    gaps = compute_gaps(alert, [doc], now, timedelta(hours=1))
    assert any(g["code"] == "DOCUMENT_FIELDS_UNAVAILABLE" and g["source_ref"] == doc.source_ref for g in gaps)


@pytest.mark.parametrize(
    "fields",
    [
        None,
        "malformed",
        {},
        [None],
        [{}],
        [{"field_key": "x", "value_state": [], "validation_status": "VALID"}],
        [{"field_key": "x", "value_state": "PRESENT", "validation_status": "VALID"}],
    ],
)
def test_malformed_document_fields_create_review_gap_without_crashing(fields):
    now = datetime(2026, 12, 1, tzinfo=UTC)
    alert = Alert(alert_type="TM_STRUCTURING", subject_refs=["synthetic"])
    doc = EvidenceItem(
        id=uuid4(),
        source_type="DOCUMENT_EXTRACTION",
        source_ref="synthetic-doc",
        content={"document_type": "PASSPORT", "status": "PARSED", "fields": fields},
    )
    gaps = compute_gaps(alert, [doc], now, timedelta(hours=1))
    assert any(
        g["code"] == "DOCUMENT_FIELDS_UNAVAILABLE"
        and g["severity"] == "REVIEW"
        and g["source_ref"] == "synthetic-doc"
        for g in gaps
    )


def test_malformed_passport_fields_do_not_crash_checklist_or_conflict_detection():
    subject = "synthetic"
    profile = EvidenceItem(
        id=uuid4(),
        source_type="CUSTOMER_PROFILE",
        source_ref=subject,
        content={"profile": {"full_name": "Synthetic Person"}},
    )
    doc = EvidenceItem(
        id=uuid4(),
        source_type="DOCUMENT_EXTRACTION",
        source_ref="synthetic-doc",
        content={"document_type": "PASSPORT", "customer_ref": subject, "status": "PARSED", "fields": None},
    )
    facts = prep.CaseFacts(
        uuid4(), Case(), Alert(subject_refs=[subject]), EvidenceSnapshot(), [profile, doc], CalcSet()
    )
    checklist = prep._checklist(facts, [], date(2026, 12, 1))
    assert next(row for row in checklist if row["item"] == "IDENTITY_DOCUMENT")["state"] == "UNVERIFIED"
    session = Mock()
    session.scalars.return_value = []
    detect_conflicts(session, facts.tenant_id, uuid4(), [profile, doc])
    session.add.assert_not_called()


@pytest.mark.parametrize(
    "fields_content",
    [
        {},
        {"fields": []},
        {"fields": [None]},
        {"fields": [{}]},
        {"fields": [{"field_key": "x", "value_state": "PRESENT", "validation_status": "VALID"}]},
    ],
)
def test_old_snapshot_discloses_malformed_document_fields_and_validates_gap(monkeypatch, fields_content):
    subject = "synthetic"
    alert = SimpleNamespace(
        subject_refs=[subject],
        alert_type="TM_STRUCTURING",
        window_start=datetime(2026, 9, 15, tzinfo=UTC),
        window_end=datetime(2026, 10, 15, tzinfo=UTC),
    )
    snapshot = SimpleNamespace(gaps=[], completeness_status="COMPLETE")
    doc = SimpleNamespace(
        id=uuid4(),
        source_type="DOCUMENT_EXTRACTION",
        source_ref="synthetic-doc",
        content={"document_type": "PASSPORT", "status": "PARSED", **fields_content},
    )
    session = Mock()
    session.execute.return_value.one.return_value = (Mock(), alert)
    session.scalar.return_value = snapshot
    session.scalars.return_value = []
    settings = SimpleNamespace(
        aml_threshold_amount="10000", aml_threshold_currency="AED", aml_threshold_band_pct="10"
    )
    monkeypatch.setattr(prep, "snapshot_items", lambda *args: [doc])
    monkeypatch.setattr(prep, "evidence_content", lambda item: item.content)
    monkeypatch.setattr(prep, "_checklist", lambda *args: [])
    facts = prep.prepare(session, uuid4(), uuid4(), uuid4(), settings)
    assert any(
        g["code"] == "DOCUMENT_FIELDS_UNAVAILABLE" and g["severity"] == "REVIEW" for g in facts.runtime_gaps
    )
    result = _document({"facts": prep.minimized_facts("CAP-DOCUMENT", facts)})
    assert result["status"] == "PARTIAL" and result["limitations"]["missing_evidence"]
    validation = validate_output(
        AgentOutputModel.model_validate(result),
        ValidationContext(
            evidence={str(doc.id): doc.content},
            calculations={},
            citations={},
            gap_codes=facts.gap_codes,
            blocking_gaps=True,
        ),
    )
    assert validation.status == "PARTIAL" and validation.accepted and not validation.rejected
    assert snapshot.gaps == [] and snapshot.completeness_status == "COMPLETE"
