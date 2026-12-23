import uuid

import httpx
import pytest

from finagent.integrations.http_client import ConnectorHttpClient
from finagent.integrations.notifications.port import Notification, NotificationError
from finagent.integrations.sources import HttpNotificationAdapter


def envelope(**values):
    return {"schema_version": "1.0", "as_of": "2026-09-15T00:00:00Z", **values}


@pytest.mark.parametrize("code", [200, 201])
@pytest.mark.parametrize("state", ["PENDING", "NOT_FOUND"])
def test_successful_ack_does_not_confirm_pending_delivery(code, state):
    calls = []

    def respond(request):
        calls.append(request.method)
        return httpx.Response(
            code if request.method == "POST" else 200,
            json=envelope(accepted=True) if request.method == "POST" else envelope(state=state),
        )

    with httpx.Client(base_url="http://synthetic.test", transport=httpx.MockTransport(respond)) as http:
        adapter = HttpNotificationAdapter(
            ConnectorHttpClient("synthetic", "http://synthetic.test", "synthetic", http=http)
        )
        with pytest.raises(NotificationError) as exc:
            adapter.send(Notification(uuid.uuid4(), "requested-key", "ANALYST", "synthetic", "case"))
        assert exc.value.code == "DELIVERY_UNCONFIRMED" and exc.value.transient
        assert calls == ["POST", "GET"]


def test_successful_ack_with_delivered_probe_is_confirmed():
    calls = []

    def respond(request):
        calls.append(request.method)
        return httpx.Response(
            200, json=envelope(accepted=True) if request.method == "POST" else envelope(state="DELIVERED")
        )

    with httpx.Client(base_url="http://synthetic.test", transport=httpx.MockTransport(respond)) as http:
        adapter = HttpNotificationAdapter(
            ConnectorHttpClient("synthetic", "http://synthetic.test", "synthetic", http=http)
        )
        adapter.send(Notification(uuid.uuid4(), "requested-key", "ANALYST", "synthetic", "case"))
        assert calls == ["POST", "GET"]
