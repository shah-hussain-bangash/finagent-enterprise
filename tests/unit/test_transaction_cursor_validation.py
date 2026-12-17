from datetime import UTC, datetime, timedelta
from typing import Any, cast

import pytest

from finagent.integrations.http_client import ConnectorHttpClient
from finagent.integrations.sources import TransactionConnector

NOW = datetime(2026, 1, 1, tzinfo=UTC)


class CursorSource:
    source = "synthetic"

    def __init__(self, cursor: Any) -> None:
        self.cursor = cursor
        self.calls = 0

    def request_json(self, *args: Any, **kwargs: Any) -> dict[str, Any]:
        self.calls += 1
        return {
            "items": [],
            "total_count": 0,
            "schema_version": "1.0",
            "as_of": NOW.isoformat(),
            "next_cursor": self.cursor,
        }


@pytest.mark.parametrize("cursor", [False, True, 0, 1, [], {}, ["opaque"], {"token": "x"}])
def test_non_string_cursor_cannot_prove_the_end(cursor: Any) -> None:
    source = CursorSource(cursor)
    result = TransactionConnector(
        cast(ConnectorHttpClient, source), timedelta(days=1), max_pages=1
    ).fetch_window("customer", NOW - timedelta(days=1), NOW)
    assert result.completeness.status == "INCOMPLETE"
    assert not result.completeness.cursor_completed
    assert "invalid_next_cursor" in result.completeness.reasons
    assert "page_limit_reached_before_cursor_end" not in result.completeness.reasons
    assert source.calls == 1


@pytest.mark.parametrize("cursor", [None, ""])
def test_supported_end_cursor_is_complete(cursor: Any) -> None:
    source = CursorSource(cursor)
    result = TransactionConnector(cast(ConnectorHttpClient, source), timedelta(days=1)).fetch_window(
        "customer", NOW - timedelta(days=1), NOW
    )
    assert result.completeness.status == "COMPLETE"
    assert result.completeness.cursor_completed
    assert source.calls == 1


def test_invalid_cursor_after_first_page_still_discloses_partial_window() -> None:
    class TwoPages(CursorSource):
        def request_json(self, *args: Any, **kwargs: Any) -> dict[str, Any]:
            page = super().request_json(*args, **kwargs)
            page["next_cursor"] = "opaque" if self.calls == 1 else 0
            return page

    source = TwoPages(None)
    result = TransactionConnector(cast(ConnectorHttpClient, source), timedelta(days=1)).fetch_window(
        "customer", NOW - timedelta(days=1), NOW
    )
    assert result.completeness.status == "INCOMPLETE"
    assert result.completeness.pages == 2
    assert not result.completeness.cursor_completed
    assert "invalid_next_cursor" in result.completeness.reasons
    assert "source_snapshot_consistency_unverified" in result.completeness.reasons
    assert source.calls == 2


def test_missing_cursor_does_not_prove_end_of_window() -> None:
    class MissingCursor(CursorSource):
        def request_json(self, *args: Any, **kwargs: Any) -> dict[str, Any]:
            page = super().request_json(*args, **kwargs)
            del page["next_cursor"]
            return page

    source = MissingCursor(None)
    result = TransactionConnector(cast(ConnectorHttpClient, source), timedelta(days=1)).fetch_window(
        "customer", NOW - timedelta(days=1), NOW
    )
    assert result.completeness.status == "INCOMPLETE"
    assert not result.completeness.cursor_completed
    assert "missing_next_cursor" in result.completeness.reasons
    assert source.calls == 1


def test_missing_cursor_on_later_page_is_disclosed() -> None:
    class MissingSecondCursor(CursorSource):
        def request_json(self, *args: Any, **kwargs: Any) -> dict[str, Any]:
            page = super().request_json(*args, **kwargs)
            if self.calls == 1:
                page["next_cursor"] = "opaque"
            else:
                del page["next_cursor"]
            return page

    source = MissingSecondCursor(None)
    result = TransactionConnector(cast(ConnectorHttpClient, source), timedelta(days=1)).fetch_window(
        "customer", NOW - timedelta(days=1), NOW
    )
    assert result.completeness.status == "INCOMPLETE"
    assert not result.completeness.cursor_completed
    assert "missing_next_cursor" in result.completeness.reasons
    assert source.calls == 2
