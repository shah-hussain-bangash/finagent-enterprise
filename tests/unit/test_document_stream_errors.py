import httpx
import pytest

from finagent.integrations.http_client import ConnectorHttpClient
from finagent.integrations.resilience import ConnectorError, ErrorKind


@pytest.mark.parametrize(
    ("body", "kind"),
    [(b"CONSENT_REVOKED", ErrorKind.REVOKED), (b"denied", ErrorKind.FORBIDDEN)],
)
def test_streamed_forbidden_document_response_is_classified(body: bytes, kind: ErrorKind) -> None:
    response = httpx.Response(403, stream=httpx.ByteStream(body))
    http = httpx.Client(base_url="http://synthetic.test", transport=httpx.MockTransport(lambda _: response))
    client = ConnectorHttpClient("synthetic", "http://synthetic.test", "synthetic", http=http)
    with pytest.raises(ConnectorError) as exc:
        client.get_bytes("/v1/documents/{document_id}/content", {"document_id": "test"}, 1024)
    assert exc.value.kind is kind
    http.close()


def test_forbidden_error_body_is_not_fully_consumed() -> None:
    class LongStream(httpx.SyncByteStream):
        reads = 0

        def __iter__(self):  # type: ignore[no-untyped-def]
            for _ in range(10):
                self.reads += 1
                yield b"x" * 800

    stream = LongStream()
    response = httpx.Response(403, stream=stream)
    http = httpx.Client(base_url="http://synthetic.test", transport=httpx.MockTransport(lambda _: response))
    client = ConnectorHttpClient("synthetic", "http://synthetic.test", "synthetic", http=http)
    with pytest.raises(ConnectorError) as exc:
        client.get_bytes("/v1/documents/{document_id}/content", {"document_id": "test"}, 1024)
    assert exc.value.kind is ErrorKind.FORBIDDEN
    assert stream.reads == 1
    http.close()


def test_other_stream_errors_and_document_size_limit_are_preserved() -> None:
    def respond(request: httpx.Request) -> httpx.Response:
        if request.url.path.endswith("missing"):
            return httpx.Response(404, stream=httpx.ByteStream(b"not found"))
        return httpx.Response(200, stream=httpx.ByteStream(b"12345"))

    http = httpx.Client(base_url="http://synthetic.test", transport=httpx.MockTransport(respond))
    client = ConnectorHttpClient("synthetic", "http://synthetic.test", "synthetic", http=http)
    with pytest.raises(ConnectorError) as exc:
        client.get_bytes("/v1/documents/{document_id}", {"document_id": "missing"}, 4)
    assert exc.value.kind is ErrorKind.NOT_FOUND
    with pytest.raises(ConnectorError) as exc:
        client.get_bytes("/v1/documents/{document_id}", {"document_id": "large"}, 4)
    assert exc.value.kind is ErrorKind.INVALID_RESPONSE
    assert client.get_bytes("/v1/documents/{document_id}", {"document_id": "valid"}, 5)[0] == b"12345"
    http.close()
