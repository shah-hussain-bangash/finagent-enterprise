import httpx
import pytest

from finagent.integrations.http_client import ConnectorHttpClient
from finagent.integrations.resilience import ConnectorError, ErrorKind


@pytest.mark.parametrize("identifier", [".", ".."])
@pytest.mark.parametrize("kind", ["json", "document"])
def test_dot_segment_identifier_is_rejected_before_request(identifier: str, kind: str) -> None:
    calls: list[str] = []

    def respond(request: httpx.Request) -> httpx.Response:
        calls.append(request.url.path)
        return httpx.Response(200, content=b"document")

    with httpx.Client(base_url="http://synthetic.test", transport=httpx.MockTransport(respond)) as http:
        client = ConnectorHttpClient("synthetic", "http://synthetic.test", "synthetic", http=http)
        with pytest.raises(ConnectorError) as exc:
            if kind == "document":
                client.get_bytes("/v1/documents/{document_id}/content", {"document_id": identifier}, 1024)
            else:
                client.request_json("GET", "/v1/customers/{customer_ref}", {"customer_ref": identifier})
        assert exc.value.kind is ErrorKind.INVALID_REQUEST
        assert calls == []


@pytest.mark.parametrize("identifier", ["v1.2", "a..b", "..."])
def test_other_dotted_identifiers_stay_in_one_path_segment(identifier: str) -> None:
    calls: list[str] = []

    def respond(request: httpx.Request) -> httpx.Response:
        calls.append(request.url.path)
        return httpx.Response(200, content=b"document")

    with httpx.Client(base_url="http://synthetic.test", transport=httpx.MockTransport(respond)) as http:
        client = ConnectorHttpClient("synthetic", "http://synthetic.test", "synthetic", http=http)
        assert (
            client.get_bytes("/v1/documents/{document_id}/content", {"document_id": identifier}, 1024)[0]
            == b"document"
        )
        assert calls == [f"/v1/documents/{identifier}/content"]
