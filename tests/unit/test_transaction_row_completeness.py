from datetime import UTC, datetime, timedelta
from types import SimpleNamespace
from unittest.mock import Mock
from uuid import uuid4

import pytest

from finagent.agents import prep
from finagent.database.models import Alert, EvidenceItem
from finagent.services.evidence_service.snapshots import compute_gaps

ROW = {
    "source_transaction_id": "synthetic-1",
    "amount": "100.00",
    "currency": "AED",
    "direction": "CREDIT",
    "status": "POSTED",
    "channel": "CASH",
    "value_date": "2026-10-01",
}


@pytest.mark.parametrize(
    ("field", "value"),
    [
        ("source_transaction_id", ""),
        ("amount", "not-a-number"),
        ("amount", "NaN"),
        ("amount", "1e100"),
        ("amount", "1e-19"),
        ("amount", 1.25),
        ("currency", "bad"),
        ("direction", "UNKNOWN"),
        ("status", "UNKNOWN"),
        ("channel", None),
        ("value_date", "not-a-date"),
        ("value_date", "20261001"),
    ],
)
def test_invalid_calculation_field_blocks_snapshot(field, value):
    now = datetime(2026, 12, 1, tzinfo=UTC)
    alert = Alert(alert_type="TM_STRUCTURING", subject_refs=["synthetic-subject"])
    item = EvidenceItem(
        source_type="TRANSACTIONS",
        source_ref="synthetic-subject",
        completeness="COMPLETE",
        freshness="FRESH",
        as_of=now,
        content={"items": [{**ROW, field: value}]},
    )
    gaps = compute_gaps(alert, [item], now, timedelta(hours=1))
    assert any(
        g["code"] == "SOURCE_INCOMPLETE"
        and g["source_type"] == "TRANSACTIONS"
        and g["severity"] == "BLOCKING"
        for g in gaps
    )


def test_valid_calculation_fields_remain_available():
    from finagent.services.evidence_service.snapshots import required_source_content_available

    assert required_source_content_available("TRANSACTIONS", {"items": [ROW]})
    assert required_source_content_available("TRANSACTIONS", {"items": []})
    assert required_source_content_available("TRANSACTIONS", {"items": [{**ROW, "amount": "1e-18"}]})
    assert required_source_content_available(
        "TRANSACTIONS", {"items": [{**ROW, "amount": "9999999999999999999999999999"}]}
    )


@pytest.mark.parametrize("missing", list(ROW))
def test_missing_calculation_field_blocks_snapshot(missing):
    now = datetime(2026, 12, 1, tzinfo=UTC)
    alert = Alert(alert_type="TM_STRUCTURING", subject_refs=["synthetic-subject"])
    item = EvidenceItem(
        source_type="TRANSACTIONS",
        source_ref="synthetic-subject",
        completeness="COMPLETE",
        freshness="FRESH",
        as_of=now,
        content={"items": [{k: v for k, v in ROW.items() if k != missing}]},
    )
    gaps = compute_gaps(alert, [item], now, timedelta(hours=1))
    assert any(
        g["code"] == "SOURCE_INCOMPLETE"
        and g["source_type"] == "TRANSACTIONS"
        and g["severity"] == "BLOCKING"
        for g in gaps
    )


@pytest.mark.parametrize("row", [{k: v for k, v in ROW.items() if k != "amount"}, {**ROW, "amount": "NaN"}])
def test_invalid_row_blocks_old_snapshot_without_partial_totals(monkeypatch, row):
    subject = "synthetic-subject"
    alert = SimpleNamespace(
        subject_refs=[subject],
        alert_type="TM_STRUCTURING",
        window_start=datetime(2026, 9, 15, tzinfo=UTC),
        window_end=datetime(2026, 10, 15, tzinfo=UTC),
    )
    snapshot = SimpleNamespace(gaps=[], completeness_status="COMPLETE")
    item = SimpleNamespace(
        source_type="TRANSACTIONS",
        source_ref=subject,
        content={"items": [row]},
    )
    session = Mock()
    session.execute.return_value.one.return_value = (Mock(), alert)
    session.scalar.return_value = snapshot
    session.scalars.return_value = []
    settings = SimpleNamespace(
        aml_threshold_amount="10000", aml_threshold_currency="AED", aml_threshold_band_pct="10"
    )
    monkeypatch.setattr(prep, "snapshot_items", lambda *args: [item])
    monkeypatch.setattr(prep, "evidence_content", lambda item: item.content)
    monkeypatch.setattr(prep, "_checklist", lambda *args: [])
    facts = prep.prepare(session, uuid4(), uuid4(), uuid4(), settings)
    assert facts.blocking and facts.calcs.values == {}
    assert any(
        g["code"] == "SOURCE_INCOMPLETE" and g["source_type"] == "TRANSACTIONS" for g in facts.runtime_gaps
    )
    assert snapshot.gaps == [] and snapshot.completeness_status == "COMPLETE"


def test_aggregate_overflow_is_blocked_without_partial_totals(monkeypatch):
    subject = "synthetic-subject"
    alert = SimpleNamespace(
        subject_refs=[subject],
        alert_type="TM_STRUCTURING",
        window_start=datetime(2026, 9, 15, tzinfo=UTC),
        window_end=datetime(2026, 10, 15, tzinfo=UTC),
    )
    snapshot = SimpleNamespace(gaps=[], completeness_status="COMPLETE")
    rows = [
        {**ROW, "source_transaction_id": str(i), "amount": "9999999999999999999999999999"} for i in range(2)
    ]
    item = SimpleNamespace(source_type="TRANSACTIONS", source_ref=subject, content={"items": rows})
    session = Mock()
    session.execute.return_value.one.return_value = (Mock(), alert)
    session.scalar.return_value = snapshot
    session.scalars.return_value = []
    settings = SimpleNamespace(
        aml_threshold_amount="10000", aml_threshold_currency="AED", aml_threshold_band_pct="10"
    )
    monkeypatch.setattr(prep, "snapshot_items", lambda *args: [item])
    monkeypatch.setattr(prep, "evidence_content", lambda item: item.content)
    monkeypatch.setattr(prep, "_checklist", lambda *args: [])
    facts = prep.prepare(session, uuid4(), uuid4(), uuid4(), settings)
    assert facts.blocking and not facts.calcs.values
    assert any(
        g["code"] == "CALCULATION_UNAVAILABLE" and g["severity"] == "BLOCKING" for g in facts.runtime_gaps
    )
    from finagent.agents.providers import _aml

    result = _aml({"facts": prep.minimized_facts("AG-AML", facts), "evidence": {"known_gaps": facts.gaps}})
    assert result["status"] == "PARTIAL"
    assert any(
        finding["claim_type"] == "GAP" and "gap:CALCULATION_UNAVAILABLE" in finding["evidence_refs"]
        for finding in result["findings"]
    )
    assert snapshot.gaps == [] and snapshot.completeness_status == "COMPLETE"


def test_unexpected_calculation_error_is_not_mislabeled_as_precision_limit(monkeypatch):
    subject = "synthetic-subject"
    alert = SimpleNamespace(
        subject_refs=[subject],
        alert_type="TM_STRUCTURING",
        window_start=datetime(2026, 9, 15, tzinfo=UTC),
        window_end=datetime(2026, 10, 15, tzinfo=UTC),
    )
    item = SimpleNamespace(source_type="TRANSACTIONS", source_ref=subject, content={"items": []})
    session = Mock()
    session.execute.return_value.one.return_value = (Mock(), alert)
    session.scalar.return_value = SimpleNamespace(gaps=[], completeness_status="COMPLETE")
    settings = SimpleNamespace(
        aml_threshold_amount="10000", aml_threshold_currency="AED", aml_threshold_band_pct="10"
    )
    monkeypatch.setattr(prep, "snapshot_items", lambda *args: [item])
    monkeypatch.setattr(prep, "evidence_content", lambda item: item.content)
    monkeypatch.setattr(prep, "compute", Mock(side_effect=ValueError("unexpected")))
    with pytest.raises(ValueError, match="unexpected"):
        prep.prepare(session, uuid4(), uuid4(), uuid4(), settings)
