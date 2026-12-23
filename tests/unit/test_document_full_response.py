import httpx
import pytest

from finagent.integrations.http_client import ConnectorHttpClient
from finagent.integrations.resilience import ConnectorError, ErrorKind


@pytest.mark.parametrize("status", [204, 206])
def test_non_full_success_response_is_not_document_content(status: int) -> None:
    def respond(_: httpx.Request) -> httpx.Response:
        return httpx.Response(
            status,
            headers={"content-range": "bytes 0-3/100", "content-type": "application/pdf"},
            content=b"part" if status == 206 else b"",
        )

    http = httpx.Client(base_url="http://synthetic.test", transport=httpx.MockTransport(respond))
    client = ConnectorHttpClient("synthetic", "http://synthetic.test", "synthetic", http=http)
    with pytest.raises(ConnectorError) as exc:
        client.get_bytes("/v1/documents/{document_id}/content", {"document_id": "test"}, 1024)
    assert exc.value.kind is ErrorKind.INVALID_RESPONSE
    http.close()


def test_success_with_content_range_is_not_treated_as_complete() -> None:
    response = httpx.Response(
        200,
        headers={"content-range": "bytes 0-3/100", "content-type": "application/pdf"},
        content=b"part",
    )
    http = httpx.Client(base_url="http://synthetic.test", transport=httpx.MockTransport(lambda _: response))
    client = ConnectorHttpClient("synthetic", "http://synthetic.test", "synthetic", http=http)
    with pytest.raises(ConnectorError) as exc:
        client.get_bytes("/v1/documents/{document_id}/content", {"document_id": "test"}, 1024)
    assert exc.value.kind is ErrorKind.INVALID_RESPONSE
    http.close()


def test_empty_successful_response_is_not_document_content() -> None:
    response = httpx.Response(200, headers={"content-type": "application/pdf"}, content=b"")
    http = httpx.Client(base_url="http://synthetic.test", transport=httpx.MockTransport(lambda _: response))
    client = ConnectorHttpClient("synthetic", "http://synthetic.test", "synthetic", http=http)
    with pytest.raises(ConnectorError) as exc:
        client.get_bytes("/v1/documents/{document_id}/content", {"document_id": "test"}, 1024)
    assert exc.value.kind is ErrorKind.INVALID_RESPONSE
    http.close()
