import uuid

import httpx
import pytest

from finagent.integrations.http_client import ConnectorHttpClient
from finagent.integrations.notifications.port import Notification, NotificationError
from finagent.integrations.sources import HttpNotificationAdapter


def envelope(**values):
    return {"schema_version": "1.0", "as_of": "2026-09-15T00:00:00Z", **values}


def notification():
    return Notification(uuid.uuid4(), "requested-key", "ANALYST", "synthetic", "case")


def make_client(body):
    http = httpx.Client(
        base_url="http://synthetic.test",
        transport=httpx.MockTransport(lambda _: httpx.Response(200, json=body)),
    )
    return ConnectorHttpClient("synthetic", "http://synthetic.test", "synthetic", http=http)


@pytest.mark.parametrize("value", [False, None, 0, "true"])
def test_explicit_nonacceptance_or_malformed_acceptance_is_unconfirmed(value):
    client = make_client(envelope(accepted=value))
    with pytest.raises(NotificationError) as exc:
        HttpNotificationAdapter(client).send(notification())
    assert exc.value.code == "DELIVERY_UNCONFIRMED" and exc.value.transient
    client.close()


def test_conflicting_echoed_acknowledgment_key_stops_automatic_retry():
    client = make_client(envelope(accepted=True, idempotency_key="different"))
    with pytest.raises(NotificationError) as exc:
        HttpNotificationAdapter(client).send(notification())
    assert exc.value.code == "INCONSISTENT_ACKNOWLEDGMENT" and not exc.value.transient
    client.close()


@pytest.mark.parametrize("body", [envelope(), envelope(accepted=True, idempotency_key="requested-key")])
def test_noncontradictory_acknowledgment_remains_supported(body):
    def respond(request):
        return httpx.Response(200, json=body if request.method == "POST" else envelope(state="DELIVERED"))

    http = httpx.Client(base_url="http://synthetic.test", transport=httpx.MockTransport(respond))
    client = ConnectorHttpClient("synthetic", "http://synthetic.test", "synthetic", http=http)
    HttpNotificationAdapter(client).send(notification())
    client.close()
