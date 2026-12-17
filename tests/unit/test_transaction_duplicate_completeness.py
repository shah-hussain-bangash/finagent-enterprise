"""Duplicate IDs must not hide conflicting financial source records."""

from datetime import UTC, datetime, timedelta
from typing import Any, cast

from finagent.integrations.http_client import ConnectorHttpClient
from finagent.integrations.sources import TransactionConnector


class FakeSource:
    source = "synthetic"

    def __init__(self, items: list[dict[str, Any]]) -> None:
        self.items = items

    def request_json(self, *args: Any, **kwargs: Any) -> dict[str, Any]:
        return {
            "items": self.items,
            "total_count": 1,
            "next_cursor": None,
            "as_of": "2026-09-15T00:00:00+00:00",
            "schema_version": "1.0",
        }


def test_conflicting_duplicate_is_incomplete_but_identical_replay_is_complete() -> None:
    item = {
        "source_transaction_id": "synthetic-1",
        "account_ref": "account-1",
        "booking_time": "2026-09-15T12:00:00+00:00",
        "value_date": "2026-09-15",
        "amount": "100.00",
        "currency": "AED",
        "direction": "CREDIT",
        "status": "POSTED",
        "channel": "CASH",
    }
    start = datetime(2026, 9, 15, tzinfo=UTC)
    end = start + timedelta(days=1)
    for duplicate, status in ((dict(item), "COMPLETE"), (dict(item, amount="101.00"), "INCOMPLETE")):
        client = cast(ConnectorHttpClient, FakeSource([item, duplicate]))
        result = TransactionConnector(client, timedelta(days=1)).fetch_window("customer", start, end)
        assert result.completeness.status == status
        assert result.completeness.duplicates_removed == 1
        assert ("conflicting_duplicate_transaction_id" in result.completeness.reasons) == (
            status == "INCOMPLETE"
        )
        assert len(result.items) == 1


def test_requested_window_includes_start_and_excludes_end() -> None:
    item = {
        "source_transaction_id": "synthetic-1",
        "account_ref": "account-1",
        "value_date": "2026-09-15",
        "amount": "100.00",
        "currency": "AED",
        "direction": "CREDIT",
        "status": "POSTED",
        "channel": "CASH",
    }
    start = datetime(2026, 9, 15, tzinfo=UTC)
    end = start + timedelta(days=1)
    for booking_time, status in ((start, "COMPLETE"), (end, "INCOMPLETE")):
        tx = dict(item, booking_time=booking_time.isoformat())
        client = cast(ConnectorHttpClient, FakeSource([tx]))
        result = TransactionConnector(client, timedelta(days=1)).fetch_window("customer", start, end)
        assert result.completeness.status == status
        assert ("item_outside_requested_window" in result.completeness.reasons) == (status == "INCOMPLETE")


def test_pagination_metadata_changes_make_window_incomplete() -> None:
    start = datetime(2026, 9, 15, tzinfo=UTC)
    item = {
        "account_ref": "account-1",
        "booking_time": "2026-09-15T12:00:00+00:00",
        "value_date": "2026-09-15",
        "amount": "100.00",
        "currency": "AED",
        "direction": "CREDIT",
        "status": "POSTED",
        "channel": "CASH",
    }

    class PaginatedSource:
        source = "synthetic"

        def __init__(self, first_total: int | None, first_schema: str) -> None:
            first_page: dict[str, Any] = {
                "items": [dict(item, source_transaction_id="one")],
                "as_of": start.isoformat(),
                "schema_version": first_schema,
                "next_cursor": "next",
            }
            if first_total is not None:
                first_page["total_count"] = first_total
            self.pages = iter(
                [
                    first_page,
                    {
                        "items": [dict(item, source_transaction_id="two")],
                        "total_count": 2,
                        "as_of": start.isoformat(),
                        "schema_version": "1.0",
                        "next_cursor": None,
                    },
                ]
            )

        def request_json(self, *args: Any, **kwargs: Any) -> dict[str, Any]:
            return next(self.pages)

    for total, schema, reason in (
        (2, "1.0", None),
        (None, "1.0", "reported_total_missing"),
        (1, "1.0", "reported_total_changed_between_pages"),
        (2, "2.0", "schema_version_changed_between_pages"),
    ):
        client = cast(ConnectorHttpClient, PaginatedSource(total, schema))
        result = TransactionConnector(client, timedelta(days=1)).fetch_window(
            "customer", start, start + timedelta(days=1)
        )
        assert result.completeness.status == "INCOMPLETE"
        assert "source_snapshot_consistency_unverified" in result.completeness.reasons
        if reason:
            assert reason in result.completeness.reasons


def test_empty_page_without_reported_total_is_not_complete() -> None:
    class MissingTotalSource(FakeSource):
        def request_json(self, *args: Any, **kwargs: Any) -> dict[str, Any]:
            return {"items": [], "as_of": "2026-09-15T00:00:00+00:00", "schema_version": "1.0"}

    start = datetime(2026, 9, 15, tzinfo=UTC)
    client = cast(ConnectorHttpClient, MissingTotalSource([]))
    result = TransactionConnector(client, timedelta(days=1)).fetch_window(
        "customer", start, start + timedelta(days=1)
    )
    assert result.completeness.status == "INCOMPLETE"
    assert "reported_total_missing" in result.completeness.reasons


def test_consistent_counts_do_not_prove_a_stable_multi_page_snapshot() -> None:
    start = datetime(2026, 9, 15, tzinfo=UTC)
    common = {
        "account_ref": "account-1",
        "booking_time": "2026-09-15T12:00:00+00:00",
        "value_date": "2026-09-15",
        "amount": "100.00",
        "currency": "AED",
        "direction": "CREDIT",
        "status": "POSTED",
        "channel": "CASH",
    }

    class ChangingSource:
        source = "synthetic"

        def __init__(self) -> None:
            self.pages = iter((["A", "B"], ["D", "X"]))

        def request_json(self, *args: Any, **kwargs: Any) -> dict[str, Any]:
            ids = next(self.pages)
            return {
                "items": [dict(common, source_transaction_id=identifier) for identifier in ids],
                "total_count": 4,
                "as_of": start.isoformat(),
                "schema_version": "1.0",
                "next_cursor": "next" if ids == ["A", "B"] else None,
            }

    result = TransactionConnector(
        cast(ConnectorHttpClient, ChangingSource()), timedelta(days=1)
    ).fetch_window("customer", start, start + timedelta(days=1))
    # The two source states were A,B,C,D and B,C,D,X; this result matches neither.
    assert {item.source_transaction_id for item in result.items} == {"A", "B", "D", "X"}
    assert result.completeness.unique == result.completeness.reported_total == 4
    assert result.completeness.cursor_completed
    assert result.completeness.status == "INCOMPLETE"
    assert "source_snapshot_consistency_unverified" in result.completeness.reasons


def test_malformed_page_metadata_cannot_prove_an_empty_window() -> None:
    class MalformedSource(FakeSource):
        def __init__(self, body: dict[str, Any]) -> None:
            self.body = body

        def request_json(self, *args: Any, **kwargs: Any) -> dict[str, Any]:
            return self.body

    start = datetime(2026, 9, 15, tzinfo=UTC)
    base = {"as_of": start.isoformat(), "schema_version": "1.0"}
    for body, reason in (
        ({**base, "total_count": 0}, "transaction_items_missing"),
        ({**base, "items": None, "total_count": 0}, "transaction_items_invalid"),
        ({**base, "items": {}, "total_count": 0}, "transaction_items_invalid"),
        ({**base, "items": [], "total_count": False}, "reported_total_invalid"),
        ({**base, "items": [], "total_count": 0.5}, "reported_total_invalid"),
        ({**base, "items": [], "total_count": "0"}, "reported_total_invalid"),
        ({**base, "items": [], "total_count": -1}, "reported_total_invalid"),
    ):
        client = cast(ConnectorHttpClient, MalformedSource(body))
        result = TransactionConnector(client, timedelta(days=1)).fetch_window(
            "customer", start, start + timedelta(days=1)
        )
        assert result.completeness.status == "INCOMPLETE"
        assert reason in result.completeness.reasons
