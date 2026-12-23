from datetime import UTC, datetime, timedelta

import httpx
import pytest

from finagent.integrations.http_client import ConnectorHttpClient
from finagent.integrations.resilience import ConnectorError, ErrorKind
from finagent.integrations.sources import CaseStatusConnector, TransactionConnector


@pytest.mark.parametrize(("status", "headers"), [(206, {}), (200, {"content-range": "bytes 0-10/100"})])
def test_partial_json_cannot_make_transaction_window_complete(status: int, headers: dict[str, str]) -> None:
    body = (
        b'{"schema_version":"1.0","as_of":"2026-09-15T00:00:00Z",'
        b'"items":[],"total_count":0,"next_cursor":null}'
    )
    with httpx.Client(
        base_url="http://synthetic.test",
        transport=httpx.MockTransport(lambda _: httpx.Response(status, headers=headers, content=body)),
    ) as http:
        client = ConnectorHttpClient("synthetic", "http://synthetic.test", "synthetic", http=http)
        start = datetime(2026, 9, 15, tzinfo=UTC)
        with pytest.raises(ConnectorError) as exc:
            TransactionConnector(client, timedelta(days=1)).fetch_window(
                "customer", start, start + timedelta(days=1)
            )
        assert exc.value.kind is ErrorKind.INVALID_RESPONSE


@pytest.mark.parametrize(("status", "headers"), [(206, {}), (200, {"content-range": "bytes 0-10/100"})])
def test_partial_write_acknowledgment_remains_ambiguous(status: int, headers: dict[str, str]) -> None:
    body = (
        b'{"schema_version":"1.0","as_of":"2026-09-15T00:00:00Z",'
        b'"operation_ref":"ref","case_ref":"case","status":"DONE"}'
    )
    with httpx.Client(
        base_url="http://synthetic.test",
        transport=httpx.MockTransport(lambda _: httpx.Response(status, headers=headers, content=body)),
    ) as http:
        client = ConnectorHttpClient("synthetic", "http://synthetic.test", "synthetic", http=http)
        with pytest.raises(ConnectorError) as exc:
            CaseStatusConnector(client, "case", "DONE", "synthetic").apply("synthetic-key")
        assert exc.value.kind is ErrorKind.INVALID_RESPONSE


def test_full_created_response_remains_accepted() -> None:
    body = b'{"schema_version":"1.0","as_of":"2026-09-15T00:00:00Z"}'
    with httpx.Client(
        base_url="http://synthetic.test",
        transport=httpx.MockTransport(lambda _: httpx.Response(201, content=body)),
    ) as http:
        client = ConnectorHttpClient("synthetic", "http://synthetic.test", "synthetic", http=http)
        assert client.request_json("POST", "/test")["schema_version"] == "1.0"
