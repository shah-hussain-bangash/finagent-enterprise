from datetime import UTC, datetime, timedelta

import httpx
import pytest

from finagent.integrations.http_client import ConnectorHttpClient
from finagent.integrations.resilience import ConnectorError, ErrorKind
from finagent.integrations.sources import CaseStatusConnector, TransactionConnector
from finagent.services.workflow_service.external_ops import ProbeResult


def client_for(body: bytes) -> ConnectorHttpClient:
    http = httpx.Client(
        base_url="http://synthetic.test",
        transport=httpx.MockTransport(lambda _: httpx.Response(202, content=body)),
    )
    return ConnectorHttpClient("synthetic", "http://synthetic.test", "synthetic", http=http)


def test_pending_transaction_response_cannot_mark_window_complete() -> None:
    body = (
        b'{"schema_version":"1.0","as_of":"2026-09-15T00:00:00Z",'
        b'"items":[],"total_count":0,"next_cursor":null}'
    )
    client = client_for(body)
    start = datetime(2026, 9, 15, tzinfo=UTC)
    with pytest.raises(ConnectorError) as exc:
        TransactionConnector(client, timedelta(days=1)).fetch_window(
            "customer", start, start + timedelta(days=1)
        )
    assert exc.value.kind is ErrorKind.INVALID_RESPONSE
    client.close()


def test_pending_case_status_acknowledgment_is_ambiguous() -> None:
    body = (
        b'{"schema_version":"1.0","as_of":"2026-09-15T00:00:00Z",'
        b'"operation_ref":"ref","case_ref":"case","status":"DONE"}'
    )
    client = client_for(body)
    with pytest.raises(ConnectorError) as exc:
        CaseStatusConnector(client, "case", "DONE", "reason").apply("operation")
    assert exc.value.kind is ErrorKind.INVALID_RESPONSE
    client.close()


def test_pending_case_status_probe_is_unknown() -> None:
    body = (
        b'{"schema_version":"1.0","as_of":"2026-09-15T00:00:00Z",'
        b'"state":"APPLIED","case_ref":"case","status":"DONE"}'
    )
    client = client_for(body)
    assert CaseStatusConnector(client, "case", "DONE", "reason").probe("operation") is ProbeResult.UNKNOWN
    client.close()


def test_pending_generic_post_is_not_changed() -> None:
    body = b'{"schema_version":"1.0","as_of":"2026-09-15T00:00:00Z"}'
    client = client_for(body)
    assert client.request_json("POST", "/test")["schema_version"] == "1.0"
    client.close()
