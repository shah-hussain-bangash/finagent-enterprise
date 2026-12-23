from datetime import UTC, datetime, timedelta
from types import SimpleNamespace
from unittest.mock import Mock
from uuid import uuid4

import pytest

from finagent.agents import prep
from finagent.database.models import Alert, EvidenceItem
from finagent.services.evidence_service.snapshots import compute_gaps

START = datetime(2026, 9, 15, tzinfo=UTC)
END = datetime(2026, 10, 15, tzinfo=UTC)
ROW = {
    "source_transaction_id": "synthetic-1",
    "amount": "100.00",
    "currency": "AED",
    "direction": "CREDIT",
    "status": "POSTED",
    "channel": "CASH",
    "value_date": "2026-10-01",
    "booking_time": "2026-10-01T00:00:00Z",
}
PROOF = {
    "status": "COMPLETE",
    "reasons": [],
    "reported_total": 1,
    "unique": 1,
    "fetched": 1,
    "duplicates_removed": 0,
    "pages": 1,
    "cursor_completed": True,
    "window_start": "2026-09-15T00:00:00Z",
    "window_end": "2026-10-15T00:00:00Z",
    "window_semantics": "[from, to)",
}


@pytest.mark.parametrize(
    ("proof_change", "row_change"),
    [
        ({"cursor_completed": False}, {}),
        ({"pages": 2}, {}),
        ({"pages": True}, {}),
        ({"window_semantics": "inclusive"}, {}),
        ({"window_start": "2026-09-16T00:00:00Z"}, {}),
        ({"window_end": "2026-10-14T00:00:00Z"}, {}),
        ({"window_start": "2026-09-15T00:00:00"}, {}),
        ({"window_end": None}, {}),
        ({}, {"booking_time": "2026-10-15T00:00:00Z"}),
        ({}, {"booking_time": "2026-09-14T23:59:59Z"}),
        ({}, {"booking_time": "not-a-time"}),
        ({}, {"booking_time": "2026-10-01T00:00:00"}),
        ({}, {"booking_time": None}),
    ],
)
def test_inconsistent_saved_window_blocks_snapshot(proof_change, row_change):
    now = datetime(2026, 12, 1, tzinfo=UTC)
    alert = Alert(alert_type="TM_STRUCTURING", subject_refs=["synthetic"], window_start=START, window_end=END)
    item = EvidenceItem(
        source_type="TRANSACTIONS",
        source_ref="synthetic",
        completeness="COMPLETE",
        freshness="FRESH",
        as_of=now,
        content={"items": [{**ROW, **row_change}], "completeness": {**PROOF, **proof_change}},
    )
    gaps = compute_gaps(alert, [item], now, timedelta(hours=1))
    assert any(
        g["code"] == "SOURCE_INCOMPLETE"
        and g["source_type"] == "TRANSACTIONS"
        and g["severity"] == "BLOCKING"
        for g in gaps
    )


def test_equivalent_timezone_window_remains_usable():
    now = datetime(2026, 12, 1, tzinfo=UTC)
    alert = Alert(alert_type="TM_STRUCTURING", subject_refs=["synthetic"], window_start=START, window_end=END)
    proof = {**PROOF, "window_start": "2026-09-15T04:00:00+04:00", "window_end": "2026-10-15T04:00:00+04:00"}
    item = EvidenceItem(
        source_type="TRANSACTIONS",
        source_ref="synthetic",
        completeness="COMPLETE",
        freshness="FRESH",
        as_of=now,
        content={"items": [{**ROW, "booking_time": "2026-09-15T00:00:00Z"}], "completeness": proof},
    )
    assert not any(
        g["code"] == "SOURCE_INCOMPLETE" and g["source_type"] == "TRANSACTIONS"
        for g in compute_gaps(alert, [item], now, timedelta(hours=1))
    )
    assert not any(
        g["code"] == "TRANSACTION_WINDOW_UNVERIFIED"
        for g in compute_gaps(alert, [item], now, timedelta(hours=1))
    )


def test_old_snapshot_with_wrong_window_withholds_calculations(monkeypatch):
    subject = "synthetic"
    alert = SimpleNamespace(
        subject_refs=[subject], alert_type="TM_STRUCTURING", window_start=START, window_end=END
    )
    snapshot = SimpleNamespace(gaps=[], completeness_status="COMPLETE")
    item = SimpleNamespace(
        source_type="TRANSACTIONS",
        source_ref=subject,
        completeness="COMPLETE",
        content={"items": [ROW], "completeness": {**PROOF, "window_start": "2026-09-16T00:00:00Z"}},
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
    assert facts.blocking and not facts.calcs.values
    assert any(
        g["code"] == "SOURCE_INCOMPLETE" and g["source_type"] == "TRANSACTIONS" for g in facts.runtime_gaps
    )
    assert snapshot.gaps == [] and snapshot.completeness_status == "COMPLETE"
