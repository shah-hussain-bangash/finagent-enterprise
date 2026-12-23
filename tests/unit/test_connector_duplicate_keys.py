import httpx
import pytest

from finagent.integrations.http_client import ConnectorHttpClient
from finagent.integrations.resilience import ConnectorError, ErrorKind
from finagent.integrations.sources import CaseStatusConnector


@pytest.mark.parametrize(
    "extra",
    [
        '"amount":1,"amount":2',
        '"nested":{"amount":1,"amount":2}',
        '"nested":{"amount":1,"amount":1}',
    ],
)
def test_duplicate_object_keys_are_not_accepted(extra: str) -> None:
    body = ('{"schema_version":"1.0","as_of":"2026-09-15T00:00:00Z",' + extra + "}").encode()
    with httpx.Client(
        base_url="http://synthetic.test",
        transport=httpx.MockTransport(lambda _: httpx.Response(200, content=body)),
    ) as http:
        client = ConnectorHttpClient("synthetic", "http://synthetic.test", "synthetic", http=http)
        with pytest.raises(ConnectorError) as exc:
            client.request_json("GET", "/test")
        assert exc.value.kind is ErrorKind.INVALID_RESPONSE


def test_duplicated_acknowledgment_is_ambiguous() -> None:
    body = (
        b'{"schema_version":"1.0","as_of":"2026-09-15T00:00:00Z",'
        b'"operation_ref":"ref","case_ref":"case","status":"DONE","status":"DONE"}'
    )
    with httpx.Client(
        base_url="http://synthetic.test",
        transport=httpx.MockTransport(lambda _: httpx.Response(200, content=body)),
    ) as http:
        client = ConnectorHttpClient("synthetic", "http://synthetic.test", "synthetic", http=http)
        with pytest.raises(ConnectorError) as exc:
            CaseStatusConnector(client, "case", "DONE", "synthetic").apply("synthetic-key")
        assert exc.value.kind is ErrorKind.INVALID_RESPONSE


def test_equal_keys_in_separate_objects_are_allowed() -> None:
    body = b'{"schema_version":"1.0","as_of":"2026-09-15T00:00:00Z","items":[{"amount":1},{"amount":2}]}'
    with httpx.Client(
        base_url="http://synthetic.test",
        transport=httpx.MockTransport(lambda _: httpx.Response(200, content=body)),
    ) as http:
        client = ConnectorHttpClient("synthetic", "http://synthetic.test", "synthetic", http=http)
        assert client.request_json("GET", "/test")["items"] == [{"amount": 1}, {"amount": 2}]
