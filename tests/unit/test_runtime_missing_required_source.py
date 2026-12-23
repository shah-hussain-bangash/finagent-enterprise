from datetime import UTC, datetime
from types import SimpleNamespace
from unittest.mock import Mock
from uuid import uuid4

from finagent.agents import prep


def prepare_snapshot(monkeypatch, *, include_transactions, recorded_gaps=None, second_subject=False):
    subject = "synthetic-subject"
    alert = SimpleNamespace(
        subject_refs=[subject, "second-subject"] if second_subject else [subject],
        alert_type="TM_STRUCTURING",
        window_start=datetime(2026, 9, 15, tzinfo=UTC),
        window_end=datetime(2026, 10, 15, tzinfo=UTC),
    )
    snapshot = SimpleNamespace(gaps=list(recorded_gaps or []), completeness_status="COMPLETE")
    payloads = {
        "CUSTOMER_PROFILE": {"profile": {}},
        "KYC_DOCUMENT_LIST": {"documents": []},
        "SANCTIONS_SUMMARY": {"summary": {"screening_status": "NO_MATCH"}},
    }
    if include_transactions:
        payloads["TRANSACTIONS"] = {"items": []}
    items = [
        SimpleNamespace(source_type=source, source_ref=subject, content=content)
        for source, content in payloads.items()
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
    monkeypatch.setattr(prep, "_checklist", lambda *args: [])
    return prep.prepare(session, uuid4(), uuid4(), uuid4(), settings)


def test_absent_transaction_source_blocks_old_complete_snapshot(monkeypatch):
    facts = prepare_snapshot(monkeypatch, include_transactions=False)
    assert facts.blocking
    assert facts.effective_completeness == "INCOMPLETE"
    assert any(g["code"] == "SOURCE_MISSING" and g["source_type"] == "TRANSACTIONS" for g in facts.gaps)
    assert facts.snapshot.gaps == [] and facts.snapshot.completeness_status == "COMPLETE"


def test_present_empty_transaction_source_is_not_missing_but_window_is_unverified(monkeypatch):
    facts = prepare_snapshot(monkeypatch, include_transactions=True)
    assert not any(g["severity"] == "BLOCKING" for g in facts.runtime_gaps)
    assert any(g["code"] == "TRANSACTION_WINDOW_UNVERIFIED" for g in facts.runtime_gaps)
    assert facts.effective_completeness == "COMPLETE"


def test_recorded_missing_gap_is_not_duplicated(monkeypatch):
    original_gap = {
        "code": "SOURCE_MISSING",
        "severity": "BLOCKING",
        "source_type": "TRANSACTIONS",
        "source_ref": "synthetic-subject",
        "detail": "required source not retrieved",
    }
    facts = prepare_snapshot(monkeypatch, include_transactions=False, recorded_gaps=[original_gap])
    matching = [g for g in facts.gaps if g["code"] == "SOURCE_MISSING" and g["source_type"] == "TRANSACTIONS"]
    assert matching == [original_gap]
    assert facts.snapshot.gaps == [original_gap]


def test_required_sources_are_checked_for_each_subject(monkeypatch):
    facts = prepare_snapshot(monkeypatch, include_transactions=True, second_subject=True)
    missing = [gap for gap in facts.runtime_gaps if gap["code"] == "SOURCE_MISSING"]
    assert {gap["source_type"] for gap in missing} == {
        "CUSTOMER_PROFILE",
        "TRANSACTIONS",
        "KYC_DOCUMENT_LIST",
        "SANCTIONS_SUMMARY",
    }
    assert {gap["source_ref"] for gap in missing} == {"second-subject"}
