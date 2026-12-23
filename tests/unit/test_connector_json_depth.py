import httpx
import pytest

from finagent.integrations.http_client import ConnectorHttpClient
from finagent.integrations.resilience import ConnectorError, ErrorKind
from finagent.integrations.sources import CaseStatusConnector


def response_with_depth(depth: int) -> bytes:
    return (
        b'{"schema_version":"1.0","as_of":"2026-09-15T00:00:00Z",'
        b'"operation_ref":"ref","case_ref":"case","status":"DONE","nested":'
        + b"[" * depth
        + b"0"
        + b"]" * depth
        + b"}"
    )


@pytest.mark.parametrize("write", [False, True])
def test_excessive_json_nesting_is_classified_as_invalid(write: bool) -> None:
    body = response_with_depth(20000)
    with httpx.Client(
        base_url="http://synthetic.test",
        transport=httpx.MockTransport(lambda _: httpx.Response(200, content=body)),
    ) as http:
        client = ConnectorHttpClient("synthetic", "http://synthetic.test", "synthetic", http=http)
        with pytest.raises(ConnectorError) as exc:
            if write:
                CaseStatusConnector(client, "case", "DONE", "synthetic").apply("synthetic-key")
            else:
                client.request_json("GET", "/test")
        assert exc.value.kind is ErrorKind.INVALID_RESPONSE


def test_ordinary_nesting_is_still_accepted() -> None:
    body = response_with_depth(8)
    with httpx.Client(
        base_url="http://synthetic.test",
        transport=httpx.MockTransport(lambda _: httpx.Response(200, content=body)),
    ) as http:
        client = ConnectorHttpClient("synthetic", "http://synthetic.test", "synthetic", http=http)
        assert client.request_json("GET", "/test")["status"] == "DONE"
