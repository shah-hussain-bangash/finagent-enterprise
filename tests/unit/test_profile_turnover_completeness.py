from datetime import UTC, datetime, timedelta
from types import SimpleNamespace
from unittest.mock import Mock
from uuid import uuid4

import pytest

from finagent.agents import prep
from finagent.database.models import Alert, EvidenceItem
from finagent.services.evidence_service.snapshots import compute_gaps, required_source_content_available


@pytest.mark.parametrize(
    "turnover", [None, {"amount": "0", "currency": "AED"}, {"amount": "-1.00", "currency": "AED"}]
)
def test_valid_or_absent_turnover_does_not_invent_business_restrictions(turnover):
    assert required_source_content_available(
        "CUSTOMER_PROFILE", {"profile": {"expected_monthly_turnover": turnover}}
    )


@pytest.mark.parametrize(
    "turnover",
    [
        "unknown",
        {"currency": "AED"},
        {"amount": "not-money", "currency": "AED"},
        {"amount": "NaN", "currency": "AED"},
        {"amount": 1.25, "currency": "AED"},
        {"amount": "100", "currency": "bad"},
        {"amount": "1e100", "currency": "AED"},
    ],
)
def test_invalid_turnover_creates_blocking_source_gap(turnover):
    now = datetime(2026, 12, 1, tzinfo=UTC)
    alert = Alert(alert_type="TM_STRUCTURING", subject_refs=["synthetic-subject"])
    item = EvidenceItem(
        source_type="CUSTOMER_PROFILE",
        source_ref="synthetic-subject",
        completeness="COMPLETE",
        freshness="FRESH",
        as_of=now,
        content={"profile": {"expected_monthly_turnover": turnover}},
    )
    gaps = compute_gaps(alert, [item], now, timedelta(hours=1))
    assert any(
        gap["code"] == "SOURCE_INCOMPLETE"
        and gap["source_type"] == "CUSTOMER_PROFILE"
        and gap["severity"] == "BLOCKING"
        for gap in gaps
    )


def test_invalid_turnover_blocks_old_snapshot_before_calculation(monkeypatch):
    subject = "synthetic-subject"
    alert = SimpleNamespace(
        subject_refs=[subject],
        alert_type="TM_STRUCTURING",
        window_start=datetime(2026, 9, 15, tzinfo=UTC),
        window_end=datetime(2026, 10, 15, tzinfo=UTC),
    )
    snapshot = SimpleNamespace(gaps=[], completeness_status="COMPLETE")
    items = [
        SimpleNamespace(
            source_type="CUSTOMER_PROFILE",
            source_ref=subject,
            content={"profile": {"expected_monthly_turnover": {"currency": "AED"}}},
        ),
        SimpleNamespace(source_type="TRANSACTIONS", source_ref=subject, content={"items": []}),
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
    facts = prep.prepare(session, uuid4(), uuid4(), uuid4(), settings)
    assert facts.blocking and facts.calcs.values == {}
    assert prep.minimized_facts("AG-AML", facts)["customer"]["expected_monthly_turnover"] is None
    assert any(
        g["code"] == "SOURCE_INCOMPLETE" and g["source_type"] == "CUSTOMER_PROFILE"
        for g in facts.runtime_gaps
    )
    assert snapshot.gaps == [] and snapshot.completeness_status == "COMPLETE"
