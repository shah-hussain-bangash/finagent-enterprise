from datetime import UTC, datetime, timedelta
from types import SimpleNamespace
from unittest.mock import Mock
from uuid import uuid4

import pytest

from finagent.agents import prep
from finagent.database.models import Alert, EvidenceItem
from finagent.services.evidence_service.snapshots import compute_gaps, required_source_content_available


@pytest.mark.parametrize(
    "metadata",
    [
        None,
        "malformed",
        {"status": "COMPLETE", "reasons": None},
        {"status": "COMPLETE", "reasons": [42]},
        {"status": "INCOMPLETE", "reasons": ["page_missing"]},
        {"status": "COMPLETE", "reasons": ["page_missing"]},
        {"status": "COMPLETE"},
        {"reasons": []},
    ],
)
def test_malformed_or_incomplete_transaction_proof_blocks_snapshot(metadata):
    now = datetime(2026, 12, 1, tzinfo=UTC)
    alert = Alert(alert_type="TM_STRUCTURING", subject_refs=["synthetic-subject"])
    item = EvidenceItem(
        source_type="TRANSACTIONS",
        source_ref="synthetic-subject",
        completeness="COMPLETE",
        freshness="FRESH",
        as_of=now,
        content={"items": [], "completeness": metadata},
    )
    gaps = compute_gaps(alert, [item], now, timedelta(hours=1))
    assert any(
        g["code"] == "SOURCE_INCOMPLETE"
        and g["source_type"] == "TRANSACTIONS"
        and g["severity"] == "BLOCKING"
        for g in gaps
    )


@pytest.mark.parametrize("metadata", [None, "malformed", {"reasons": None}, {"reasons": [42]}])
def test_malformed_incomplete_reason_metadata_does_not_crash(metadata):
    now = datetime(2026, 12, 1, tzinfo=UTC)
    alert = Alert(alert_type="TM_STRUCTURING", subject_refs=["synthetic-subject"])
    item = EvidenceItem(
        source_type="TRANSACTIONS",
        source_ref="synthetic-subject",
        completeness="INCOMPLETE",
        freshness="FRESH",
        as_of=now,
        content={"items": [], "completeness": metadata},
    )
    gaps = compute_gaps(alert, [item], now, timedelta(hours=1))
    assert any(g["code"] == "SOURCE_INCOMPLETE" and g["severity"] == "BLOCKING" for g in gaps)


def test_valid_or_absent_legacy_metadata_is_accepted():
    assert required_source_content_available("TRANSACTIONS", {"items": []})
    assert required_source_content_available(
        "TRANSACTIONS", {"items": [], "completeness": {"status": "COMPLETE", "reasons": []}}
    )


def test_old_snapshot_cannot_compute_from_incomplete_embedded_proof(monkeypatch):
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
        completeness="COMPLETE",
        content={"items": [], "completeness": {"status": "INCOMPLETE", "reasons": ["page_missing"]}},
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
