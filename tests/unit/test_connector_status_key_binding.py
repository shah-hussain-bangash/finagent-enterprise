import uuid

import httpx
import pytest

from finagent.integrations.http_client import ConnectorHttpClient
from finagent.integrations.notifications.port import DeliveryStatus, Notification, NotificationError
from finagent.integrations.sources import CaseStatusConnector, HttpNotificationAdapter
from finagent.services.workflow_service.external_ops import InconsistentAcknowledgmentError, ProbeResult


def envelope(**values):
    return {"schema_version": "1.0", "as_of": "2026-09-15T00:00:00Z", **values}


def make_client(handler):
    http = httpx.Client(base_url="http://synthetic.test", transport=httpx.MockTransport(handler))
    return ConnectorHttpClient("synthetic", "http://synthetic.test", "synthetic", http=http)


@pytest.mark.parametrize("state", ["APPLIED", "NOT_FOUND"])
@pytest.mark.parametrize("echo", ["other-key", None, 42])
def test_case_status_probe_with_conflicting_key_is_unknown(state, echo):
    client = make_client(
        lambda _: httpx.Response(
            200, json=envelope(state=state, case_ref="case", status="DONE", idempotency_key=echo)
        )
    )
    assert CaseStatusConnector(client, "case", "DONE", "reason").probe("requested-key") is ProbeResult.UNKNOWN
    client.close()


def test_case_write_ack_with_conflicting_key_is_inconsistent():
    client = make_client(
        lambda _: httpx.Response(
            200,
            json=envelope(operation_ref="ref", case_ref="case", status="DONE", idempotency_key="other-key"),
        )
    )
    with pytest.raises(InconsistentAcknowledgmentError):
        CaseStatusConnector(client, "case", "DONE", "reason").apply("requested-key")
    client.close()


@pytest.mark.parametrize("state", ["DELIVERED", "NOT_FOUND"])
def test_notification_status_with_conflicting_key_is_unknown(state):
    client = make_client(
        lambda _: httpx.Response(200, json=envelope(state=state, idempotency_key="other-key"))
    )
    assert HttpNotificationAdapter(client).status(uuid.uuid4(), "requested-key") is DeliveryStatus.UNKNOWN
    client.close()


def test_overlong_notification_key_is_not_silently_truncated():
    calls = []

    def respond(request):
        calls.append(request.url.path)
        return httpx.Response(200, json=envelope(state="DELIVERED"))

    client = make_client(respond)
    assert HttpNotificationAdapter(client).status(uuid.uuid4(), "a" * 128 + "b") is DeliveryStatus.UNKNOWN
    assert not calls
    client.close()


def test_accepted_notification_cannot_confirm_status_for_a_different_key():
    def respond(request):
        if request.method == "POST":
            return httpx.Response(202, json=envelope())
        return httpx.Response(200, json=envelope(state="DELIVERED", idempotency_key="other-key"))

    client = make_client(respond)
    notification = Notification(uuid.uuid4(), "requested-key", "ANALYST", "synthetic", "case")
    with pytest.raises(NotificationError) as exc:
        HttpNotificationAdapter(client).send(notification)
    assert exc.value.code == "DELIVERY_UNCONFIRMED"
    client.close()


def test_matching_echoed_key_and_maximum_length_remain_supported():
    key = "a" * 128
    paths = []

    def respond(request):
        paths.append(request.url.path)
        return httpx.Response(200, json=envelope(state="DELIVERED", idempotency_key=key))

    client = make_client(respond)
    assert HttpNotificationAdapter(client).status(uuid.uuid4(), key) is DeliveryStatus.DELIVERED
    assert paths[0].endswith("/" + key)
    client.close()


def test_case_status_accepts_matching_echoed_key():
    client = make_client(
        lambda _: httpx.Response(
            200,
            json=envelope(state="APPLIED", case_ref="case", status="DONE", idempotency_key="requested-key"),
        )
    )
    assert CaseStatusConnector(client, "case", "DONE", "reason").probe("requested-key") is ProbeResult.APPLIED
    client.close()


def test_case_write_missing_reference_with_conflicting_key_is_inconsistent():
    client = make_client(
        lambda _: httpx.Response(
            200, json=envelope(case_ref="case", status="DONE", idempotency_key="other-key")
        )
    )
    with pytest.raises(InconsistentAcknowledgmentError):
        CaseStatusConnector(client, "case", "DONE", "reason").apply("requested-key")
    client.close()


@pytest.mark.parametrize("field", ["case_ref", "status"])
def test_conflicting_acknowledgment_is_inconsistent_even_without_reference(field):
    body = envelope(case_ref="case", status="DONE")
    body[field] = "different"
    client = make_client(lambda _: httpx.Response(200, json=body))
    with pytest.raises(InconsistentAcknowledgmentError):
        CaseStatusConnector(client, "case", "DONE", "reason").apply("requested-key")
    client.close()


def test_missing_reference_without_contradictory_fields_remains_ambiguous():
    client = make_client(lambda _: httpx.Response(200, json=envelope()))
    with pytest.raises(ValueError, match="lacks an operation reference"):
        CaseStatusConnector(client, "case", "DONE", "reason").apply("requested-key")
    client.close()


@pytest.mark.parametrize("missing", ["case_ref", "status"])
def test_acknowledgment_missing_binding_with_reference_is_inconsistent(missing):
    body = envelope(operation_ref="ref", case_ref="case", status="DONE")
    body.pop(missing)
    client = make_client(lambda _: httpx.Response(200, json=body))
    with pytest.raises(InconsistentAcknowledgmentError):
        CaseStatusConnector(client, "case", "DONE", "reason").apply("requested-key")
    client.close()
