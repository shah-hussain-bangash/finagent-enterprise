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
