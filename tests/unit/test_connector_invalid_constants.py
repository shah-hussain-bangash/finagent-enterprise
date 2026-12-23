import httpx
import pytest

from finagent.integrations.http_client import ConnectorHttpClient
from finagent.integrations.resilience import ConnectorError, ErrorKind


@pytest.mark.parametrize("constant", ["NaN", "Infinity", "-Infinity"])
def test_non_json_numeric_constants_are_rejected(constant: str) -> None:
    body = (
        '{"schema_version":"1.0","as_of":"2026-09-15T00:00:00Z","nested":{"amount":' + constant + "}}"
    ).encode()
    with httpx.Client(
        base_url="http://synthetic.test",
        transport=httpx.MockTransport(lambda _: httpx.Response(200, content=body)),
    ) as http:
        client = ConnectorHttpClient("synthetic", "http://synthetic.test", "synthetic", http=http)
        with pytest.raises(ConnectorError) as exc:
            client.request_json("GET", "/test")
        assert exc.value.kind is ErrorKind.INVALID_RESPONSE


def test_literal_nan_in_string_is_not_rejected() -> None:
    body = b'{"schema_version":"1.0","as_of":"2026-09-15T00:00:00Z","label":"NaN"}'
    with httpx.Client(
        base_url="http://synthetic.test",
        transport=httpx.MockTransport(lambda _: httpx.Response(200, content=body)),
    ) as http:
        client = ConnectorHttpClient("synthetic", "http://synthetic.test", "synthetic", http=http)
        assert client.request_json("GET", "/test")["label"] == "NaN"


def test_malformed_write_acknowledgment_remains_ambiguous() -> None:
    from finagent.integrations.sources import CaseStatusConnector

    body = (
        b'{"schema_version":"1.0","as_of":"2026-09-15T00:00:00Z",'
        b'"operation_ref":"ref","case_ref":"case","status":"DONE","unexpected":NaN}'
    )
    with httpx.Client(
        base_url="http://synthetic.test",
        transport=httpx.MockTransport(lambda _: httpx.Response(200, content=body)),
    ) as http:
        client = ConnectorHttpClient("synthetic", "http://synthetic.test", "synthetic", http=http)
        with pytest.raises(ConnectorError) as exc:
            CaseStatusConnector(client, "case", "DONE", "synthetic").apply("synthetic-key")
        assert exc.value.kind is ErrorKind.INVALID_RESPONSE
