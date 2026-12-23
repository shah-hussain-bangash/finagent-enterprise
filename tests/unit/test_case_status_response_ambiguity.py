import httpx
import pytest

from finagent.integrations.http_client import ConnectorHttpClient
from finagent.integrations.resilience import ConnectorError, ErrorKind
from finagent.integrations.sources import CaseStatusConnector
from finagent.services.workflow_service.external_ops import EffectRejectedError


@pytest.mark.parametrize(
    "response,kind",
    [
        (httpx.Response(200, content=b"not-json"), ErrorKind.INVALID_RESPONSE),
        (httpx.Response(200, json={"schema_version": "2.0"}), ErrorKind.SCHEMA_UNSUPPORTED),
        (httpx.Response(200, json={"schema_version": "1.0", "as_of": "bad"}), ErrorKind.INVALID_RESPONSE),
    ],
)
def test_unreadable_successful_response_is_ambiguous(response: httpx.Response, kind: ErrorKind) -> None:
    requests: list[httpx.Request] = []

    def handler(request: httpx.Request) -> httpx.Response:
        requests.append(request)
        return response

    client = ConnectorHttpClient(
        "synthetic",
        "http://example.test",
        "synthetic",
        http=httpx.Client(base_url="http://example.test", transport=httpx.MockTransport(handler)),
    )
    with pytest.raises(ConnectorError) as raised:
        CaseStatusConnector(client, "case", "DONE", "reason").apply("operation")
    assert raised.value.kind is kind
    assert len(requests) == 1 and requests[0].method == "PUT"


def test_explicit_forbidden_response_remains_rejected() -> None:
    client = ConnectorHttpClient(
        "synthetic",
        "http://example.test",
        "synthetic",
        http=httpx.Client(
            base_url="http://example.test", transport=httpx.MockTransport(lambda _: httpx.Response(403))
        ),
    )
    with pytest.raises(EffectRejectedError):
        CaseStatusConnector(client, "case", "DONE", "reason").apply("operation")
