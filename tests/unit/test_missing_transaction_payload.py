from datetime import UTC, datetime, timedelta

import pytest

from finagent.database.models import Alert, EvidenceItem
from finagent.services.evidence_service.snapshots import compute_gaps


@pytest.mark.parametrize("content", [{}, {"items": None}, {"items": "not-a-list"}])
def test_unavailable_transaction_payload_creates_blocking_gap(content):
    now = datetime(2026, 12, 1, tzinfo=UTC)
    alert = Alert(alert_type="TM_STRUCTURING", subject_refs=["synthetic-subject"])
    item = EvidenceItem(
        source_type="TRANSACTIONS",
        source_ref="synthetic-subject",
        completeness="COMPLETE",
        freshness="FRESH",
        as_of=now,
        content=content,
    )
    gaps = compute_gaps(alert, [item], now, timedelta(hours=1))
    assert any(
        g["code"] == "SOURCE_INCOMPLETE"
        and g["source_type"] == "TRANSACTIONS"
        and g["severity"] == "BLOCKING"
        for g in gaps
    )


def test_present_empty_transaction_list_is_not_an_incomplete_source():
    now = datetime(2026, 12, 1, tzinfo=UTC)
    alert = Alert(alert_type="TM_STRUCTURING", subject_refs=["synthetic-subject"])
    item = EvidenceItem(
        source_type="TRANSACTIONS",
        source_ref="synthetic-subject",
        completeness="COMPLETE",
        freshness="FRESH",
        as_of=now,
        content={"items": []},
    )
    gaps = compute_gaps(alert, [item], now, timedelta(hours=1))
    assert not any(g["code"] == "SOURCE_INCOMPLETE" and g["source_type"] == "TRANSACTIONS" for g in gaps)
