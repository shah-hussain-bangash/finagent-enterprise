from datetime import UTC, datetime
from types import SimpleNamespace
from unittest.mock import Mock
from uuid import uuid4

import pytest

from finagent.agents import prep
from finagent.agents.providers import _document


@pytest.mark.parametrize(
    "counts,expected", [([30], False), ([31], True), ([20, 20, 20], False), ([21, 20, 20], True)]
)
def test_document_summary_discloses_bounded_fields(monkeypatch, counts, expected):
    alert = SimpleNamespace(
        subject_refs=["synthetic"],
        alert_type="TM_STRUCTURING",
        window_start=datetime(2026, 9, 15, tzinfo=UTC),
        window_end=datetime(2026, 10, 15, tzinfo=UTC),
    )
    snapshot = SimpleNamespace(gaps=[], completeness_status="COMPLETE")
    docs = [
        SimpleNamespace(
            id=uuid4(),
            source_type="DOCUMENT_EXTRACTION",
            source_ref=f"doc-{index}",
            content={
                "document_type": "PASSPORT",
                "status": "PARSED",
                "fields": [
                    {
                        "field_key": f"field_{n}",
                        "value": "synthetic",
                        "value_state": "PRESENT",
                        "validation_status": "VALID",
                    }
                    for n in range(count)
                ],
            },
        )
        for index, count in enumerate(counts)
    ]
    session = Mock()
    session.execute.return_value.one.return_value = (Mock(), alert)
    session.scalar.return_value = snapshot
    session.scalars.return_value = []
    settings = SimpleNamespace(
        aml_threshold_amount="10000", aml_threshold_currency="AED", aml_threshold_band_pct="10"
    )
    monkeypatch.setattr(prep, "snapshot_items", lambda *args: docs)
    monkeypatch.setattr(prep, "evidence_content", lambda item: item.content)
    monkeypatch.setattr(prep, "_checklist", lambda *args: [])
    facts = prep.prepare(session, uuid4(), uuid4(), uuid4(), settings)
    assert any(g["code"] == "DOCUMENT_SUMMARY_TRUNCATED" for g in facts.runtime_gaps) is expected
    result = _document({"facts": prep.minimized_facts("CAP-DOCUMENT", facts)})
    assert (result["status"] == "PARTIAL") is expected
    assert snapshot.gaps == []
