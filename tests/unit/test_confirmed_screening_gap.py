from datetime import UTC, datetime, timedelta

import pytest

from finagent.database.models import Alert, EvidenceItem
from finagent.services.evidence_service.snapshots import compute_gaps


@pytest.mark.parametrize("status", ["CONFIRMED_MATCH", "POTENTIAL_MATCH_PENDING_REVIEW", "NOT_SCREENED"])
def test_unresolved_screening_status_requires_human_review(status):
    now = datetime(2026, 12, 1, tzinfo=UTC)
    alert = Alert(alert_type="TM_STRUCTURING", subject_refs=["synthetic-subject"])
    item = EvidenceItem(
        source_type="SANCTIONS_SUMMARY",
        source_ref="synthetic-subject",
        completeness="NOT_APPLICABLE",
        freshness="FRESH",
        as_of=now,
        content={"summary": {"screening_status": status}},
    )
    gaps = compute_gaps(alert, [item], now, timedelta(hours=1))
    assert any(
        g["code"] == "SCREENING_NOT_RESOLVED" and g["severity"] == "REVIEW" and status in g["detail"]
        for g in gaps
    )


def test_no_match_does_not_create_screening_review_gap():
    now = datetime(2026, 12, 1, tzinfo=UTC)
    alert = Alert(alert_type="TM_STRUCTURING", subject_refs=["synthetic-subject"])
    item = EvidenceItem(
        source_type="SANCTIONS_SUMMARY",
        source_ref="synthetic-subject",
        completeness="NOT_APPLICABLE",
        freshness="FRESH",
        as_of=now,
        content={"summary": {"screening_status": "NO_MATCH"}},
    )
    gaps = compute_gaps(alert, [item], now, timedelta(hours=1))
    assert not any(g["code"] == "SCREENING_NOT_RESOLVED" for g in gaps)
