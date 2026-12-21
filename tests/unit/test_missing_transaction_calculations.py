from datetime import UTC, datetime
from types import SimpleNamespace
from unittest.mock import Mock
from uuid import uuid4

from finagent.agents import prep


def _prepare_with_transaction_items(monkeypatch, items):
    alert = SimpleNamespace(
        subject_refs=["synthetic-customer"],
        window_start=datetime(2026, 9, 15, tzinfo=UTC),
        window_end=datetime(2026, 10, 15, tzinfo=UTC),
    )
    snapshot = SimpleNamespace(gaps=[], completeness_status="INCOMPLETE" if not items else "COMPLETE")
    session = Mock()
    session.execute.return_value.one.return_value = (Mock(), alert)
    session.scalar.return_value = snapshot
    session.scalars.return_value = []
    settings = SimpleNamespace(
        aml_threshold_amount="10000", aml_threshold_currency="AED", aml_threshold_band_pct="10"
    )
    monkeypatch.setattr(prep, "snapshot_items", lambda *args: items)
    monkeypatch.setattr(prep, "evidence_content", lambda item: {"items": []})
    monkeypatch.setattr(prep, "_checklist", lambda *args: [])
    return prep.prepare(session, uuid4(), uuid4(), uuid4(), settings)


def test_missing_transaction_evidence_has_no_transaction_calculations(monkeypatch):
    facts = _prepare_with_transaction_items(monkeypatch, [])
    assert facts.calcs.values == {}
    assert "No transaction evidence in the snapshot: totals are not computed." in facts.calcs.disclosures
    assert facts.indicators == []


def test_present_empty_transaction_evidence_retains_zero_calculations(monkeypatch):
    item = SimpleNamespace(source_type="TRANSACTIONS", source_ref="synthetic-customer")
    facts = _prepare_with_transaction_items(monkeypatch, [item])
    assert facts.calcs.values["cash_below_threshold_count"].value == "0"
    assert facts.calcs.values["cash_below_threshold_total_AED"].value == "0.00"


def test_mock_aml_does_not_emit_zero_claims_without_transaction_evidence(monkeypatch):
    from finagent.agents.providers import _aml

    facts = _prepare_with_transaction_items(monkeypatch, [])
    out = _aml({"facts": prep.minimized_facts("AG-AML", facts), "evidence": {"known_gaps": []}})
    assert out["findings"] == []
    assert (
        "No transaction evidence in the snapshot: totals are not computed."
        in out["limitations"]["unresolved_questions"]
    )
