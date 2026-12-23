from dataclasses import asdict
from datetime import UTC, datetime, timedelta
from types import SimpleNamespace
from unittest.mock import Mock
from uuid import uuid4

import pytest

from finagent.agents import prep
from finagent.agents.providers import _document
from finagent.database.models import Alert, EvidenceItem
from finagent.documents.extraction import extract
from finagent.services.evidence_service.snapshots import compute_gaps


def conflicting_fields():
    fields = extract(
        "PASSPORT",
        {
            "status": "PARSED",
            "segments": [{"text": "Full Name: Synthetic Alice\nFull Name: Synthetic Bob", "page": 1}],
        },
    )
    return [asdict(field) | {"value": field.value_text} for field in fields if field.field_key == "full_name"]


def test_document_output_does_not_claim_success_for_conflicting_values():
    result = _document(
        {
            "facts": {
                "documents": [
                    {
                        "document_type": "PASSPORT",
                        "evidence_ref": f"ev:{uuid4()}",
                        "fields": conflicting_fields(),
                    }
                ]
            }
        }
    )
    assert result["status"] == "PARTIAL"


def test_conflicting_fields_require_review_in_snapshot_and_document_output():
    fields = conflicting_fields()
    assert len(fields) == 2 and all(field["validation_status"] == "CONFLICTING" for field in fields)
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
    assert any(g["code"] == "DOCUMENT_FIELDS_CONFLICTING" and g["severity"] == "REVIEW" for g in gaps)
    result = _document(
        {
            "facts": {
                "documents": [{"document_type": "PASSPORT", "evidence_ref": f"ev:{doc.id}", "fields": fields}]
            }
        }
    )
    assert result["status"] == "PARTIAL"
    assert result["limitations"]["missing_evidence"]
    assert len(result["findings"]) == 2 and all(f["support_status"] == "PARTIAL" for f in result["findings"])


@pytest.mark.parametrize("existing", [False, True])
def test_old_snapshot_gets_runtime_conflict_warning_without_mutation(monkeypatch, existing):
    alert = SimpleNamespace(
        subject_refs=["synthetic"],
        alert_type="TM_STRUCTURING",
        window_start=datetime(2026, 9, 15, tzinfo=UTC),
        window_end=datetime(2026, 10, 15, tzinfo=UTC),
    )
    saved_gaps = (
        [
            {
                "code": "DOCUMENT_FIELDS_CONFLICTING",
                "severity": "REVIEW",
                "source_ref": "synthetic-doc",
                "detail": "Existing conflict warning",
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
        content={"document_type": "PASSPORT", "status": "PARSED", "fields": conflicting_fields()},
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
        g["code"] == "DOCUMENT_FIELDS_CONFLICTING" and g["source_ref"] == doc.source_ref
        for g in facts.runtime_gaps
    ) is (not existing)
    assert snapshot.gaps == saved_gaps and snapshot.completeness_status == "COMPLETE"


def test_non_conflicting_fields_do_not_create_conflict_warning():
    field = {
        "field_key": "full_name",
        "value": "Synthetic Alice",
        "value_state": "PRESENT",
        "validation_status": "UNVERIFIED",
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
    assert not any(g["code"] == "DOCUMENT_FIELDS_CONFLICTING" for g in gaps)
