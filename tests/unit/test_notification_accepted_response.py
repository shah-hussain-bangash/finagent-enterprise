import uuid

import httpx
import pytest

from finagent.integrations.http_client import ConnectorHttpClient
from finagent.integrations.notifications.port import Notification, NotificationError
from finagent.integrations.sources import HttpNotificationAdapter


def notification() -> Notification:
    return Notification(uuid.uuid4(), "synthetic-key", "ANALYST", "synthetic", "case")


def response(state: str) -> dict[str, str]:
    return {"schema_version": "1.0", "as_of": "2026-09-15T00:00:00Z", "state": state}


@pytest.mark.parametrize("state", ["PENDING", "NOT_FOUND"])
def test_accepted_notification_is_unconfirmed_until_status_delivered(state: str) -> None:
    calls: list[str] = []

    def handler(request: httpx.Request) -> httpx.Response:
        calls.append(request.method)
        if request.method == "POST":
            return httpx.Response(202, json=response("PENDING"))
        return httpx.Response(200, json=response(state))

    with httpx.Client(base_url="http://synthetic.test", transport=httpx.MockTransport(handler)) as http:
        client = ConnectorHttpClient("synthetic", "http://synthetic.test", "synthetic", http=http)
        with pytest.raises(NotificationError) as exc:
            HttpNotificationAdapter(client).send(notification())
        assert exc.value.code == "DELIVERY_UNCONFIRMED" and exc.value.transient
        assert calls == ["POST", "GET"]


def test_accepted_notification_is_successful_only_after_delivery_probe() -> None:
    calls: list[str] = []

    def handler(request: httpx.Request) -> httpx.Response:
        calls.append(request.method)
        return httpx.Response(
            202 if request.method == "POST" else 200,
            json=response("PENDING" if request.method == "POST" else "DELIVERED"),
        )

    with httpx.Client(base_url="http://synthetic.test", transport=httpx.MockTransport(handler)) as http:
        client = ConnectorHttpClient("synthetic", "http://synthetic.test", "synthetic", http=http)
        HttpNotificationAdapter(client).send(notification())
        assert calls == ["POST", "GET"]


def test_forbidden_notification_remains_a_permanent_error() -> None:
    calls: list[str] = []

    def handler(request: httpx.Request) -> httpx.Response:
        calls.append(request.method)
        return httpx.Response(403, content=b"forbidden")

    with httpx.Client(base_url="http://synthetic.test", transport=httpx.MockTransport(handler)) as http:
        client = ConnectorHttpClient("synthetic", "http://synthetic.test", "synthetic", http=http)
        with pytest.raises(NotificationError) as exc:
            HttpNotificationAdapter(client).send(notification())
        assert exc.value.code == "FORBIDDEN" and not exc.value.transient
        assert calls == ["POST"]


def test_timeout_is_probed_without_reposting() -> None:
    calls: list[str] = []

    def handler(request: httpx.Request) -> httpx.Response:
        calls.append(request.method)
        if request.method == "POST":
            raise httpx.ReadTimeout("synthetic timeout", request=request)
        return httpx.Response(200, json=response("NOT_FOUND"))

    with httpx.Client(base_url="http://synthetic.test", transport=httpx.MockTransport(handler)) as http:
        client = ConnectorHttpClient("synthetic", "http://synthetic.test", "synthetic", http=http)
        with pytest.raises(NotificationError) as exc:
            HttpNotificationAdapter(client).send(notification())
        assert exc.value.code == "DELIVERY_UNCONFIRMED" and exc.value.transient
        assert calls == ["POST", "GET"]


def test_pending_delivery_probe_does_not_confirm_delivery() -> None:
    calls: list[str] = []

    def handler(request: httpx.Request) -> httpx.Response:
        calls.append(request.method)
        return httpx.Response(202, json=response("DELIVERED"))

    with httpx.Client(base_url="http://synthetic.test", transport=httpx.MockTransport(handler)) as http:
        client = ConnectorHttpClient("synthetic", "http://synthetic.test", "synthetic", http=http)
        with pytest.raises(NotificationError) as exc:
            HttpNotificationAdapter(client).send(notification())
        assert exc.value.code == "DELIVERY_UNCONFIRMED" and exc.value.transient
        assert calls == ["POST", "GET"]
