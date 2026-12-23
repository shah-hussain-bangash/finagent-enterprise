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


@pytest.mark.parametrize("summary", [{}, {"screening_status": None}, {"screening_status": "UNKNOWN"}])
def test_missing_or_unrecognized_screening_status_requires_review(summary):
    now = datetime(2026, 12, 1, tzinfo=UTC)
    alert = Alert(alert_type="TM_STRUCTURING", subject_refs=["synthetic-subject"])
    item = EvidenceItem(
        source_type="SANCTIONS_SUMMARY",
        source_ref="synthetic-subject",
        completeness="NOT_APPLICABLE",
        freshness="FRESH",
        as_of=now,
        content={"summary": summary},
    )
    gaps = compute_gaps(alert, [item], now, timedelta(hours=1))
    assert any(g["code"] == "SCREENING_NOT_RESOLVED" and g["severity"] == "REVIEW" for g in gaps)


def test_absent_sanctions_source_remains_a_missing_source_gap():
    now = datetime(2026, 12, 1, tzinfo=UTC)
    alert = Alert(alert_type="TM_STRUCTURING", subject_refs=["synthetic-subject"])
    gaps = compute_gaps(alert, [], now, timedelta(hours=1))
    assert any(g["code"] == "SOURCE_MISSING" and g["source_type"] == "SANCTIONS_SUMMARY" for g in gaps)
    assert not any(g["code"] == "SCREENING_NOT_RESOLVED" for g in gaps)
