from datetime import UTC, datetime
from types import SimpleNamespace
from unittest.mock import Mock
from uuid import uuid4

import pytest

from finagent.agents import prep


@pytest.mark.parametrize(
    "incomplete_source", ["TRANSACTIONS", "CUSTOMER_PROFILE", "KYC_DOCUMENT_LIST", "SANCTIONS_SUMMARY"]
)
def test_old_complete_snapshot_respects_incomplete_source(monkeypatch, incomplete_source):
    subject = "synthetic-subject"
    alert = SimpleNamespace(
        subject_refs=[subject],
        alert_type="TM_STRUCTURING",
        window_start=datetime(2026, 9, 15, tzinfo=UTC),
        window_end=datetime(2026, 10, 15, tzinfo=UTC),
    )
    snapshot = SimpleNamespace(gaps=[], completeness_status="COMPLETE")
    payloads = {
        "TRANSACTIONS": {
            "items": [
                {
                    "source_transaction_id": "synthetic-1",
                    "amount": "100.00",
                    "currency": "AED",
                    "direction": "CREDIT",
                    "status": "POSTED",
                    "channel": "CASH",
                    "value_date": "2026-10-01",
                }
            ]
        },
        "CUSTOMER_PROFILE": {"profile": {}},
        "KYC_DOCUMENT_LIST": {"documents": []},
        "SANCTIONS_SUMMARY": {"summary": {"screening_status": "NO_MATCH"}},
    }
    items = [
        SimpleNamespace(
            source_type=kind,
            source_ref=subject,
            content=content,
            completeness="INCOMPLETE" if kind == incomplete_source else "COMPLETE",
        )
        for kind, content in payloads.items()
    ]
    session = Mock()
    session.execute.return_value.one.return_value = (Mock(), alert)
    session.scalar.return_value = snapshot
    session.scalars.return_value = []
    settings = SimpleNamespace(
        aml_threshold_amount="10000", aml_threshold_currency="AED", aml_threshold_band_pct="10"
    )
    monkeypatch.setattr(prep, "snapshot_items", lambda *args: items)
    monkeypatch.setattr(prep, "evidence_content", lambda item: item.content)
    monkeypatch.setattr(prep, "_checklist", lambda *args: [{"item": "synthetic-checklist"}])
    facts = prep.prepare(session, uuid4(), uuid4(), uuid4(), settings)
    assert facts.blocking and facts.effective_completeness == "INCOMPLETE"
    assert any(
        g["code"] == "SOURCE_INCOMPLETE"
        and g["source_type"] == incomplete_source
        and g["severity"] == "BLOCKING"
        for g in facts.runtime_gaps
    )
    if incomplete_source in ("TRANSACTIONS", "CUSTOMER_PROFILE"):
        assert not facts.calcs.values
        assert not facts.indicators
    if incomplete_source in ("CUSTOMER_PROFILE", "KYC_DOCUMENT_LIST", "SANCTIONS_SUMMARY"):
        assert facts.checklist[0]["state"] == "UNVERIFIED"
        assert facts.checklist[0]["refs"] == ["gap:SOURCE_INCOMPLETE"]
        from finagent.agents.contracts import AgentOutputModel
        from finagent.agents.providers import _kyc
        from finagent.agents.validation import ValidationContext, validate_output

        output = _kyc({"facts": prep.minimized_facts("AG-KYC", facts)})
        assert output["status"] == "PARTIAL"
        report = validate_output(
            AgentOutputModel.model_validate(output),
            ValidationContext(
                evidence={}, calculations={}, citations={}, gap_codes=facts.gap_codes, blocking_gaps=True
            ),
        )
        assert report.status == "PARTIAL" and report.accepted and not report.rejected
    if incomplete_source == "CUSTOMER_PROFILE":
        assert all(value is None for value in prep.minimized_facts("AG-AML", facts)["customer"].values())
    assert snapshot.gaps == [] and snapshot.completeness_status == "COMPLETE"
