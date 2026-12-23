from dataclasses import asdict
from datetime import UTC, datetime, timedelta
from types import SimpleNamespace
from unittest.mock import Mock
from uuid import uuid4

import pytest

from finagent.agents import prep, runner
from finagent.agents.contracts import AgentOutputModel, ReportDraftModel
from finagent.agents.providers import _document, _report
from finagent.database.models import Alert, Case, EvidenceItem, EvidenceSnapshot
from finagent.documents.extraction import extract
from finagent.domain.aml_calculations import CalcSet
from finagent.services.evidence_service.snapshots import compute_gaps


def invalid_fields():
    fields = extract(
        "PASSPORT", {"status": "PARSED", "segments": [{"text": "Expiry Date: 31/02/2026", "page": 1}]}
    )
    return [
        asdict(field) | {"value": field.value_text} for field in fields if field.field_key == "expiry_date"
    ]


def test_invalid_format_requires_review_in_snapshot():
    fields = invalid_fields()
    assert len(fields) == 1 and fields[0]["validation_status"] == "INVALID_FORMAT"
    doc = EvidenceItem(
        id=uuid4(),
        source_type="DOCUMENT_EXTRACTION",
        source_ref="synthetic-doc",
        content={"document_type": "PASSPORT", "status": "PARSED", "fields": fields},
    )
    gaps = compute_gaps(
        Alert(alert_type="TM_STRUCTURING", subject_refs=["synthetic"]),
        [doc],
        datetime(2026, 12, 1, tzinfo=UTC),
        timedelta(hours=1),
    )
    assert any(g["code"] == "DOCUMENT_FIELDS_INVALID_FORMAT" and g["severity"] == "REVIEW" for g in gaps)


def test_document_output_does_not_claim_success_for_invalid_format():
    result = _document(
        {
            "facts": {
                "documents": [
                    {"document_type": "PASSPORT", "evidence_ref": f"ev:{uuid4()}", "fields": invalid_fields()}
                ]
            }
        }
    )
    assert result["status"] == "PARTIAL" and result["limitations"]["missing_evidence"]
    assert result["findings"][0]["support_status"] == "PARTIAL"


@pytest.mark.parametrize("existing", [False, True])
def test_old_snapshot_gets_runtime_format_warning_without_mutation(monkeypatch, existing):
    alert = SimpleNamespace(
        subject_refs=["synthetic"],
        alert_type="TM_STRUCTURING",
        window_start=datetime(2026, 9, 15, tzinfo=UTC),
        window_end=datetime(2026, 10, 15, tzinfo=UTC),
    )
    saved_gaps = (
        [
            {
                "code": "DOCUMENT_FIELDS_INVALID_FORMAT",
                "severity": "REVIEW",
                "source_ref": "synthetic-doc",
                "detail": "Existing format warning",
            }
        ]
        if existing
        else []
    )
    snapshot = SimpleNamespace(gaps=list(saved_gaps), completeness_status="COMPLETE")
    doc = SimpleNamespace(
        id=uuid4(),
        source_type="DOCUMENT_EXTRACTION",
        source_ref="synthetic-doc",
        content={"document_type": "PASSPORT", "status": "PARSED", "fields": invalid_fields()},
    )
    session = Mock()
    session.execute.return_value.one.return_value = (Mock(), alert)
    session.scalar.return_value = snapshot
    session.scalars.return_value = []
    monkeypatch.setattr(prep, "snapshot_items", lambda *args: [doc])
    monkeypatch.setattr(prep, "evidence_content", lambda item: item.content)
    monkeypatch.setattr(prep, "_checklist", lambda *args: [])
    settings = SimpleNamespace(
        aml_threshold_amount="10000", aml_threshold_currency="AED", aml_threshold_band_pct="10"
    )
    facts = prep.prepare(session, uuid4(), uuid4(), uuid4(), settings)
    assert any(
        g["code"] == "DOCUMENT_FIELDS_INVALID_FORMAT" and g["source_ref"] == doc.source_ref
        for g in facts.runtime_gaps
    ) is (not existing)
    assert snapshot.gaps == saved_gaps and snapshot.completeness_status == "COMPLETE"


def test_valid_field_does_not_trigger_format_warning():
    field = {
        "field_key": "expiry_date",
        "value": "2036-01-01",
        "value_state": "PRESENT",
        "validation_status": "VALID",
    }
    doc = EvidenceItem(
        id=uuid4(),
        source_type="DOCUMENT_EXTRACTION",
        source_ref="synthetic-doc",
        content={"document_type": "PASSPORT", "status": "PARSED", "fields": [field]},
    )
    gaps = compute_gaps(
        Alert(alert_type="TM_STRUCTURING", subject_refs=["synthetic"]),
        [doc],
        datetime(2026, 12, 1, tzinfo=UTC),
        timedelta(hours=1),
    )
    assert not any(g["code"] == "DOCUMENT_FIELDS_INVALID_FORMAT" for g in gaps)


def test_invalid_and_conflicting_fields_each_require_review():
    fields = [
        *invalid_fields(),
        {
            "field_key": "full_name",
            "value": "Synthetic",
            "value_state": "PRESENT",
            "validation_status": "CONFLICTING",
        },
    ]
    doc = EvidenceItem(
        id=uuid4(),
        source_type="DOCUMENT_EXTRACTION",
        source_ref="synthetic-doc",
        content={"document_type": "PASSPORT", "status": "PARSED", "fields": fields},
    )
    gaps = compute_gaps(
        Alert(alert_type="TM_STRUCTURING", subject_refs=["synthetic"]),
        [doc],
        datetime(2026, 12, 1, tzinfo=UTC),
        timedelta(hours=1),
    )
    assert {"DOCUMENT_FIELDS_INVALID_FORMAT", "DOCUMENT_FIELDS_CONFLICTING"} <= {g["code"] for g in gaps}


def test_format_warning_survives_model_omission_without_docker(monkeypatch):
    evidence_id = uuid4()
    detail = "Invalid formats in saved document fields require human review."
    gap = {
        "code": "DOCUMENT_FIELDS_INVALID_FORMAT",
        "severity": "REVIEW",
        "source_type": "DOCUMENT_EXTRACTION",
        "source_ref": "synthetic-doc",
        "detail": detail,
    }
    alert = Alert(
        source_alert_id="synthetic",
        alert_type="TM_STRUCTURING",
        severity="HIGH",
        subject_refs=["synthetic"],
        window_start=datetime(2026, 9, 15, tzinfo=UTC),
        window_end=datetime(2026, 10, 15, tzinfo=UTC),
    )
    item = EvidenceItem(
        id=evidence_id,
        source_type="DOCUMENT_EXTRACTION",
        source_ref="synthetic-doc",
        content={"document_type": "PASSPORT", "status": "PARSED", "fields": invalid_fields()},
    )
    facts = prep.CaseFacts(
        uuid4(),
        Case(),
        alert,
        EvidenceSnapshot(version_no=1, gaps=[gap], completeness_status="COMPLETE"),
        [item],
        CalcSet(),
    )

    def fake_call(cap_id, _facts, _scope, _task, data, _schema):
        if cap_id == "CAP-DOCUMENT":
            output = {
                "status": "SUCCEEDED",
                "findings": [
                    {
                        "claim_id": "synthetic-doc",
                        "claim_type": "FACT",
                        "claim": "Synthetic document",
                        "support_status": "SUPPORTED",
                        "evidence_refs": [f"ev:{evidence_id}"],
                    }
                ],
                "limitations": {},
                "recommendations": [],
            }
            return AgentOutputModel.model_validate(output), {}
        output = _report({"facts": data})
        output["status"] = "SUCCEEDED"
        output["limitations"]["missing_evidence"] = []
        return ReportDraftModel.model_validate(output), {}

    monkeypatch.setattr(runner, "_call", fake_call)
    monkeypatch.setattr(runner, "_persist", lambda *args, **kwargs: uuid4())
    monkeypatch.setattr(runner, "_lineage", lambda *args, **kwargs: {})
    scope = Mock()
    document = runner.run_simple("CAP-DOCUMENT", facts, scope)
    assert document.status == "PARTIAL" and detail in document.limitations["missing_evidence"]
    report = runner.run_report(facts, scope, [document])
    assert report.status == "PARTIAL" and detail in report.limitations["missing_evidence"]
