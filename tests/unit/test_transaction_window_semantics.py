from datetime import UTC, datetime, timedelta
from typing import Any, cast

import pytest

from finagent.integrations.http_client import ConnectorHttpClient
from finagent.integrations.sources import TransactionConnector

NOW = datetime(2026, 1, 1, tzinfo=UTC)


@pytest.mark.parametrize("window", [{"semantics": "(from, to]"}, {"semantics": None}, None, []])
def test_unsupported_or_malformed_window_is_not_complete(window: Any) -> None:
    class Source:
        source = "synthetic"

        def request_json(self, *args: Any, **kwargs: Any) -> dict[str, Any]:
            return {
                "items": [],
                "total_count": 0,
                "schema_version": "1.0",
                "as_of": NOW.isoformat(),
                "next_cursor": None,
                "window": window,
            }

    result = TransactionConnector(cast(ConnectorHttpClient, Source()), timedelta(days=1)).fetch_window(
        "customer", NOW - timedelta(days=1), NOW
    )
    assert result.completeness.status == "INCOMPLETE"
    assert "source_window_semantics_unsupported" in result.completeness.reasons


def test_supported_window_semantics_is_complete() -> None:
    class Source:
        source = "synthetic"

        def request_json(self, *args: Any, **kwargs: Any) -> dict[str, Any]:
            return {
                "items": [],
                "total_count": 0,
                "schema_version": "1.0",
                "as_of": NOW.isoformat(),
                "next_cursor": None,
                "window": {"semantics": "[from, to)"},
            }

    result = TransactionConnector(cast(ConnectorHttpClient, Source()), timedelta(days=1)).fetch_window(
        "customer", NOW - timedelta(days=1), NOW
    )
    assert result.completeness.status == "COMPLETE"


def test_conflicting_first_page_semantics_is_not_lost_on_later_page() -> None:
    class Source:
        source = "synthetic"
        calls = 0

        def request_json(self, *args: Any, **kwargs: Any) -> dict[str, Any]:
            self.calls += 1
            return {
                "items": [],
                "total_count": 0,
                "schema_version": "1.0",
                "as_of": NOW.isoformat(),
                "next_cursor": "next" if self.calls == 1 else None,
                "window": {"semantics": "(from, to]" if self.calls == 1 else "[from, to)"},
            }

    result = TransactionConnector(cast(ConnectorHttpClient, Source()), timedelta(days=1)).fetch_window(
        "customer", NOW - timedelta(days=1), NOW
    )
    assert result.completeness.pages == 2
    assert "source_window_semantics_unsupported" in result.completeness.reasons
