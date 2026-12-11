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
