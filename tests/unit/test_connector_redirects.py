from datetime import UTC, datetime

import httpx
import pytest

from finagent.integrations.http_client import ConnectorHttpClient
from finagent.integrations.resilience import ConnectorError, ErrorKind
from finagent.integrations.sources import CaseStatusConnector


def test_redirect_body_is_not_document_content() -> None:
    calls: list[str] = []

    def respond(request: httpx.Request) -> httpx.Response:
        calls.append(str(request.url))
        return httpx.Response(302, headers={"location": "http://other.test/file"}, content=b"not a document")

    http = httpx.Client(base_url="http://synthetic.test", transport=httpx.MockTransport(respond))
    client = ConnectorHttpClient("synthetic", "http://synthetic.test", "synthetic", http=http)
    with pytest.raises(ConnectorError) as exc:
        client.get_bytes("/v1/documents/{document_id}/content", {"document_id": "test"}, 1024)
    assert exc.value.kind is ErrorKind.INVALID_RESPONSE
    assert calls == ["http://synthetic.test/v1/documents/test/content"]
    http.close()


def test_redirect_cannot_confirm_case_status_write() -> None:
    response = httpx.Response(
        302,
        headers={"location": "http://other.test/status"},
        json={
            "schema_version": "1.0",
            "as_of": datetime.now(UTC).isoformat(),
            "operation_ref": "synthetic",
            "case_ref": "case",
            "status": "DONE",
        },
    )
    http = httpx.Client(base_url="http://synthetic.test", transport=httpx.MockTransport(lambda _: response))
    client = ConnectorHttpClient("synthetic", "http://synthetic.test", "synthetic", http=http)
    with pytest.raises(ConnectorError) as exc:
        CaseStatusConnector(client, "case", "DONE", "reason").apply("key")
    assert exc.value.kind is ErrorKind.INVALID_RESPONSE
    http.close()
