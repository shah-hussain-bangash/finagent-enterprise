import httpx
import pytest

from finagent.integrations.http_client import ConnectorHttpClient
from finagent.integrations.resilience import ConnectorError, ErrorKind
from finagent.integrations.sources import CaseStatusConnector


class CountingStream(httpx.SyncByteStream):
    def __init__(self, chunks: list[bytes]) -> None:
        self.chunks = chunks
        self.consumed = 0
        self.closed = False

    def __iter__(self):
        for chunk in self.chunks:
            self.consumed += len(chunk)
            yield chunk

    def close(self) -> None:
        self.closed = True


@pytest.mark.parametrize("write", [False, True])
def test_oversized_json_stops_reading_and_is_ambiguous_for_write(write: bool) -> None:
    prefix = b'{"schema_version":"1.0","as_of":"2026-09-15T00:00:00Z","data":"'
    stream = CountingStream([prefix] + [b"x" * 65536 for _ in range(145)] + [b'"}'])
    with httpx.Client(
        base_url="http://synthetic.test",
        transport=httpx.MockTransport(lambda _: httpx.Response(200, stream=stream)),
    ) as http:
        client = ConnectorHttpClient("synthetic", "http://synthetic.test", "synthetic", http=http)
        with pytest.raises(ConnectorError) as exc:
            if write:
                CaseStatusConnector(client, "case", "DONE", "synthetic").apply("synthetic-key")
            else:
                client.request_json("GET", "/test")
        assert exc.value.kind is ErrorKind.INVALID_RESPONSE
        assert stream.consumed <= 8 * 1024 * 1024 + 65536
        assert stream.closed


def test_normal_json_response_is_accepted() -> None:
    body = b'{"schema_version":"1.0","as_of":"2026-09-15T00:00:00Z","amount":0.25}'
    with httpx.Client(
        base_url="http://synthetic.test",
        transport=httpx.MockTransport(lambda _: httpx.Response(200, content=body)),
    ) as http:
        client = ConnectorHttpClient("synthetic", "http://synthetic.test", "synthetic", http=http)
        assert str(client.request_json("GET", "/test")["amount"]) == "0.25"


@pytest.mark.parametrize("status", [200, 403])
def test_compressed_response_is_rejected_before_body_read(status: int) -> None:
    stream = CountingStream([b"compressed data"])
    with httpx.Client(
        base_url="http://synthetic.test",
        transport=httpx.MockTransport(
            lambda _: httpx.Response(status, headers={"content-encoding": "gzip"}, stream=stream)
        ),
    ) as http:
        client = ConnectorHttpClient("synthetic", "http://synthetic.test", "synthetic", http=http)
        with pytest.raises(ConnectorError) as exc:
            client.request_json("GET", "/test")
        assert exc.value.kind is ErrorKind.INVALID_RESPONSE
        assert stream.consumed == 0 and stream.closed


@pytest.mark.parametrize(
    ("body", "kind"), [(b"CONSENT_REVOKED", ErrorKind.REVOKED), (b"forbidden", ErrorKind.FORBIDDEN)]
)
def test_streamed_forbidden_responses_keep_classification(body: bytes, kind: ErrorKind) -> None:
    stream = CountingStream([body])
    with httpx.Client(
        base_url="http://synthetic.test",
        transport=httpx.MockTransport(lambda _: httpx.Response(403, stream=stream)),
    ) as http:
        client = ConnectorHttpClient("synthetic", "http://synthetic.test", "synthetic", http=http)
        with pytest.raises(ConnectorError) as exc:
            client.request_json("GET", "/test")
        assert exc.value.kind is kind
        assert stream.closed


def test_exactly_at_limit_is_accepted() -> None:
    prefix = b'{"schema_version":"1.0","as_of":"2026-09-15T00:00:00Z","data":"'
    suffix = b'"}'
    body = prefix + b"x" * (8 * 1024 * 1024 - len(prefix) - len(suffix)) + suffix
    with httpx.Client(
        base_url="http://synthetic.test",
        transport=httpx.MockTransport(lambda _: httpx.Response(200, content=body)),
    ) as http:
        client = ConnectorHttpClient("synthetic", "http://synthetic.test", "synthetic", http=http)
        assert len(client.request_json("GET", "/test")["data"]) == len(body) - len(prefix) - len(suffix)


def test_configured_smaller_limit_is_enforced() -> None:
    body = b'{"schema_version":"1.0","as_of":"2026-09-15T00:00:00Z","data":"' + b"x" * 1024 + b'"}'
    with httpx.Client(
        base_url="http://synthetic.test",
        transport=httpx.MockTransport(lambda _: httpx.Response(200, content=body)),
    ) as http:
        client = ConnectorHttpClient(
            "synthetic", "http://synthetic.test", "synthetic", http=http, max_json_bytes=1024
        )
        with pytest.raises(ConnectorError) as exc:
            client.request_json("GET", "/test")
        assert exc.value.kind is ErrorKind.INVALID_RESPONSE


def test_json_client_requests_identity_encoding() -> None:
    requests: list[httpx.Request] = []

    def respond(request: httpx.Request) -> httpx.Response:
        requests.append(request)
        return httpx.Response(200, content=b'{"schema_version":"1.0","as_of":"2026-09-15T00:00:00Z"}')

    with httpx.Client(base_url="http://synthetic.test", transport=httpx.MockTransport(respond)) as http:
        client = ConnectorHttpClient("synthetic", "http://synthetic.test", "synthetic", http=http)
        client.request_json("GET", "/test")
        assert requests[0].headers["accept-encoding"] == "identity"


def test_stream_failure_is_unavailable_and_write_is_not_retried() -> None:
    class BrokenStream(httpx.SyncByteStream):
        def __iter__(self):
            yield b'{"schema_version":'
            raise httpx.ReadError("synthetic interruption")

    calls = []

    def respond(request: httpx.Request) -> httpx.Response:
        calls.append(request)
        return httpx.Response(200, stream=BrokenStream())

    with httpx.Client(base_url="http://synthetic.test", transport=httpx.MockTransport(respond)) as http:
        client = ConnectorHttpClient("synthetic", "http://synthetic.test", "synthetic", http=http)
        with pytest.raises(ConnectorError) as exc:
            CaseStatusConnector(client, "case", "DONE", "synthetic").apply("synthetic-key")
        assert exc.value.kind is ErrorKind.UNAVAILABLE
        assert len(calls) == 1


def test_settings_limit_is_configurable_and_rejects_too_small_values() -> None:
    from pydantic import ValidationError

    from finagent.core.config import Settings

    arguments = {
        "environment": "test",
        "auth_mode": "local",
        "database_url": "postgresql+psycopg://unused@localhost/unused",
        "dev_jwt_secret": "test-only-dev-secret-not-for-any-real-use-0123456789",
    }
    settings = Settings(_env_file=None, **arguments, connector_json_max_bytes=4096)
    assert settings.connector_json_max_bytes == 4096
    with pytest.raises(ValidationError):
        Settings(_env_file=None, **arguments, connector_json_max_bytes=1023)
