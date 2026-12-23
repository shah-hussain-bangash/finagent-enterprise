"""Unexpected provider states must not be treated as proof of absence."""

import uuid
from unittest.mock import Mock

import pytest

from finagent.integrations.notifications.port import DeliveryStatus
from finagent.integrations.sources import CaseStatusConnector, HttpNotificationAdapter
from finagent.services.workflow_service.external_ops import ProbeResult


@pytest.mark.parametrize("state", ["PENDING", "UNKNOWN", "", None, 17, {"unexpected": True}])
def test_unrecognized_probe_states_are_unknown(state: object) -> None:
    client = Mock()
    client.request_json.return_value = {"state": state}
    assert CaseStatusConnector(client, "case", "status", "reason").probe("key") is ProbeResult.UNKNOWN
    assert HttpNotificationAdapter(client).status(uuid.uuid4(), "key") is DeliveryStatus.UNKNOWN


def test_known_probe_states_keep_their_meaning() -> None:
    client = Mock()
    effect = CaseStatusConnector(client, "case", "status", "reason")
    notification = HttpNotificationAdapter(client)
    client.request_json.return_value = {"state": "APPLIED", "case_ref": "case", "status": "status"}
    assert effect.probe("key") is ProbeResult.APPLIED
    client.request_json.return_value = {"state": "DELIVERED"}
    assert notification.status(uuid.uuid4(), "key") is DeliveryStatus.DELIVERED
    client.request_json.return_value = {"state": "NOT_FOUND"}
    assert effect.probe("key") is ProbeResult.NOT_FOUND
    assert notification.status(uuid.uuid4(), "key") is DeliveryStatus.NOT_FOUND


@pytest.mark.parametrize(
    "body",
    [
        {"state": "APPLIED"},
        {"state": "APPLIED", "case_ref": "wrong", "status": "status"},
        {"state": "APPLIED", "case_ref": "case", "status": "wrong"},
    ],
)
def test_applied_probe_must_match_case_and_status(body: dict[str, str]) -> None:
    client = Mock()
    client.request_json.return_value = body
    assert CaseStatusConnector(client, "case", "status", "reason").probe("key") is ProbeResult.UNKNOWN


@pytest.mark.parametrize("reference", [None, "", "  ", 17, {"unexpected": True}])
def test_malformed_write_acknowledgment_is_not_success(reference: object) -> None:
    client = Mock()
    client.request_json.return_value = {"operation_ref": reference}
    with pytest.raises(ValueError):
        CaseStatusConnector(client, "case", "status", "reason").apply("key")


def test_valid_write_acknowledgment_preserves_reference() -> None:
    client = Mock()
    client.request_json.return_value = {
        "operation_ref": "synthetic-reference",
        "case_ref": "case",
        "status": "status",
    }
    assert CaseStatusConnector(client, "case", "status", "reason").apply("key") == "synthetic-reference"
