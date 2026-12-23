from datetime import UTC, datetime, timedelta
from types import SimpleNamespace
from typing import cast

import pytest

from finagent.database.models import Alert, EvidenceItem
from finagent.integrations import sources
from finagent.integrations.http_client import ConnectorHttpClient
from finagent.services.evidence_service.snapshots import compute_gaps

NOW = datetime(2026, 12, 1, 12, tzinfo=UTC)


@pytest.mark.parametrize(
    ("offset", "expected"),
    [
        (timedelta(microseconds=1), "UNKNOWN"),
        (timedelta(0), "FRESH"),
        (-timedelta(hours=1), "FRESH"),
        (-timedelta(hours=1, microseconds=1), "STALE"),
    ],
)
def test_source_timestamp_freshness_is_bounded(monkeypatch, offset: timedelta, expected: str) -> None:  # type: ignore[no-untyped-def]
    class FrozenDatetime(datetime):
        @classmethod
        def now(cls, tz=None):  # type: ignore[no-untyped-def]
            return NOW

    monkeypatch.setattr(sources, "datetime", FrozenDatetime)
    connector = sources._Base(
        cast(ConnectorHttpClient, SimpleNamespace(source="synthetic")), timedelta(hours=1)
    )
    meta = connector._meta({"as_of": (NOW + offset).isoformat(), "schema_version": "1"}, "synthetic", {})
    assert meta.freshness == expected


@pytest.mark.parametrize("freshness", ["UNKNOWN", "FRESH"])
def test_future_timestamp_is_a_review_gap(freshness: str) -> None:
    alert = Alert(alert_type="TM_STRUCTURING", subject_refs=["synthetic-subject"])
    item = EvidenceItem(
        source_type="CUSTOMER_PROFILE",
        source_ref="synthetic-subject",
        completeness="COMPLETE",
        freshness=freshness,
        as_of=NOW + timedelta(days=1),
        content={},
    )
    gaps = compute_gaps(alert, [item], NOW, timedelta(hours=1))
    future = [g for g in gaps if g["code"] == "SOURCE_FUTURE_TIMESTAMP"]
    assert len(future) == 1
    assert future[0]["severity"] == "REVIEW"
    assert future[0]["source_ref"] == "synthetic-subject"


def test_unknown_freshness_remains_a_review_gap_after_clock_catches_up() -> None:
    alert = Alert(alert_type="TM_STRUCTURING", subject_refs=["synthetic-subject"])
    item = EvidenceItem(
        source_type="CUSTOMER_PROFILE",
        source_ref="synthetic-subject",
        completeness="COMPLETE",
        freshness="UNKNOWN",
        as_of=NOW - timedelta(seconds=1),
        content={},
    )
    gaps = compute_gaps(alert, [item], NOW, timedelta(hours=1))
    assert any(g["code"] == "SOURCE_FRESHNESS_UNKNOWN" and g["severity"] == "REVIEW" for g in gaps)


def test_future_timestamp_on_any_transaction_page_is_unknown(monkeypatch) -> None:  # type: ignore[no-untyped-def]
    class FrozenDatetime(datetime):
        @classmethod
        def now(cls, tz=None):  # type: ignore[no-untyped-def]
            return NOW

    class Pages:
        source = "synthetic"

        def __init__(self) -> None:
            self.calls = 0

        def request_json(self, *args, **kwargs):  # type: ignore[no-untyped-def]
            self.calls += 1
            return {
                "items": [],
                "total_count": 0,
                "schema_version": "1",
                "as_of": (
                    NOW - timedelta(minutes=1) if self.calls == 1 else NOW + timedelta(days=1)
                ).isoformat(),
                "next_cursor": "next" if self.calls == 1 else None,
            }

    monkeypatch.setattr(sources, "datetime", FrozenDatetime)
    connector = sources.TransactionConnector(cast(ConnectorHttpClient, Pages()), timedelta(hours=1))
    result = connector.fetch_window("synthetic", NOW - timedelta(days=1), NOW)
    assert result.meta.as_of == NOW - timedelta(minutes=1)
    assert result.meta.freshness == "UNKNOWN"
    assert result.completeness.status == "INCOMPLETE"
