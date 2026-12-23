from datetime import UTC, datetime
from types import SimpleNamespace
from unittest.mock import Mock
from uuid import uuid4

from finagent.agents import prep


def _prepare_with_transaction_items(monkeypatch, items, payload=None):
    alert = SimpleNamespace(
        subject_refs=["synthetic-customer"],
        alert_type="TM_STRUCTURING",
        window_start=datetime(2026, 9, 15, tzinfo=UTC),
        window_end=datetime(2026, 10, 15, tzinfo=UTC),
    )
    snapshot = SimpleNamespace(
        id=uuid4(), gaps=[], completeness_status="INCOMPLETE" if not items else "COMPLETE"
    )
    session = Mock()
    session.execute.return_value.one.return_value = (Mock(), alert)
    session.scalar.return_value = snapshot
    session.scalars.return_value = []
    settings = SimpleNamespace(
        aml_threshold_amount="10000", aml_threshold_currency="AED", aml_threshold_band_pct="10"
    )
    monkeypatch.setattr(prep, "snapshot_items", lambda *args: items)
    monkeypatch.setattr(prep, "evidence_content", lambda item: {"items": []} if payload is None else payload)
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


def test_unavailable_transaction_payload_has_no_zero_calculations(monkeypatch):
    item = SimpleNamespace(source_type="TRANSACTIONS", source_ref="synthetic-customer")
    facts = _prepare_with_transaction_items(monkeypatch, [item], payload={})
    assert facts.calcs.values == {}
    assert facts.indicators == []
    assert any("unavailable" in disclosure.lower() for disclosure in facts.calcs.disclosures)


def test_unavailable_payload_blocks_existing_complete_snapshot_without_mutating_it(monkeypatch):
    item = SimpleNamespace(source_type="TRANSACTIONS", source_ref="synthetic-customer")
    facts = _prepare_with_transaction_items(monkeypatch, [item], payload={})
    assert facts.snapshot.completeness_status == "COMPLETE"
    assert facts.snapshot.gaps == []
    assert facts.blocking
    assert facts.effective_completeness == "INCOMPLETE"
    assert any(gap["code"] == "SOURCE_INCOMPLETE" and gap["severity"] == "BLOCKING" for gap in facts.gaps)


def test_agent_input_receives_runtime_gap_without_changing_snapshot(monkeypatch):
    from finagent.agents import runner

    item = SimpleNamespace(source_type="TRANSACTIONS", source_ref="synthetic-customer")
    facts = _prepare_with_transaction_items(monkeypatch, [item], payload={})
    monkeypatch.setattr(runner, "evidence_refs_for", lambda *args: [])
    scope = SimpleNamespace(run_id=None, step_id="synthetic-step")
    agent_input = runner._input("AG-AML", facts, scope, {}, {})
    assert agent_input.evidence.completeness_status == "INCOMPLETE"
    assert any(gap["code"] == "SOURCE_INCOMPLETE" for gap in agent_input.evidence.known_gaps)
    assert facts.snapshot.completeness_status == "COMPLETE"
    assert facts.snapshot.gaps == []


def test_non_object_transaction_entry_has_no_zero_calculations(monkeypatch):
    item = SimpleNamespace(source_type="TRANSACTIONS", source_ref="synthetic-customer")
    facts = _prepare_with_transaction_items(monkeypatch, [item], payload={"items": [None]})
    assert facts.calcs.values == {}
    assert facts.blocking
