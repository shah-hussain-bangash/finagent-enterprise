import gzip

import httpx
import pytest

from finagent.integrations.http_client import ConnectorHttpClient
from finagent.integrations.resilience import ConnectorError, ErrorKind


@pytest.mark.parametrize("status", [200, 403])
def test_encoded_response_is_rejected_before_reading(status: int) -> None:
    class CompressedStream(httpx.SyncByteStream):
        reads = 0

        def __iter__(self):  # type: ignore[no-untyped-def]
            self.reads += 1
            yield gzip.compress(b"x" * (1024 * 1024))

    stream = CompressedStream()
    requests: list[httpx.Request] = []

    def respond(request: httpx.Request) -> httpx.Response:
        requests.append(request)
        return httpx.Response(status, headers={"content-encoding": "gzip"}, stream=stream)

    http = httpx.Client(base_url="http://synthetic.test", transport=httpx.MockTransport(respond))
    client = ConnectorHttpClient("synthetic", "http://synthetic.test", "synthetic", http=http)
    with pytest.raises(ConnectorError) as exc:
        client.get_bytes("/v1/documents/{document_id}/content", {"document_id": "test"}, 1024)
    assert exc.value.kind is ErrorKind.INVALID_RESPONSE
    assert requests[0].headers["accept-encoding"] == "identity"
    assert stream.reads == 0
    http.close()


def test_unread_error_status_and_identity_content_remain_supported() -> None:
    def respond(request: httpx.Request) -> httpx.Response:
        assert request.headers["accept-encoding"] == "identity"
        if request.url.path.endswith("missing"):
            return httpx.Response(
                404, headers={"content-encoding": "gzip"}, stream=httpx.ByteStream(b"unused")
            )
        return httpx.Response(200, headers={"content-encoding": "identity"}, content=b"document")

    http = httpx.Client(base_url="http://synthetic.test", transport=httpx.MockTransport(respond))
    client = ConnectorHttpClient("synthetic", "http://synthetic.test", "synthetic", http=http)
    with pytest.raises(ConnectorError) as exc:
        client.get_bytes("/v1/documents/{document_id}", {"document_id": "missing"}, 1024)
    assert exc.value.kind is ErrorKind.NOT_FOUND
    assert client.get_bytes("/v1/documents/{document_id}", {"document_id": "present"}, 1024)[0] == b"document"
    http.close()
