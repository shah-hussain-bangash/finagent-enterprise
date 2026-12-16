from datetime import UTC, datetime, timedelta
from typing import Any, cast

import pytest

from finagent.integrations.http_client import ConnectorHttpClient
from finagent.integrations.resilience import ConnectorError, ErrorKind
from finagent.integrations.sources import CustomerKycConnector, PolicyConnector, SanctionsConnector

NOW = datetime.now(UTC).isoformat()


class FakeSource:
    source = "synthetic"

    def __init__(self, payload: dict[str, Any]):
        self.payload = {"as_of": NOW, "schema_version": "1", **payload}

    def request_json(self, *args: Any, **kwargs: Any) -> dict[str, Any]:
        return self.payload


def customer(payload: dict[str, Any]) -> CustomerKycConnector:
    return CustomerKycConnector(cast(ConnectorHttpClient, FakeSource(payload)), timedelta(hours=1))


def document(ref: str) -> dict[str, Any]:
    return {
        "document_id": "synthetic-doc",
        "customer_ref": ref,
        "document_type": "PASSPORT",
        "version": 1,
        "issued_on": None,
        "expires_on": None,
        "media_type": "application/pdf",
        "classification": "CONFIDENTIAL",
        "status": "CURRENT",
    }


def profile(ref: str) -> dict[str, Any]:
    return {
        "customer_ref": ref,
        "source_system": "synthetic",
        "full_name": "Synthetic Person",
        "date_of_birth": None,
        "nationality": None,
        "residence_country": None,
        "occupation": None,
        "customer_type": "PERSON",
        "onboarding_date": None,
        "kyc_status": "CURRENT",
        "kyc_last_review": None,
        "expected_monthly_turnover": None,
        "tax_residency": {"state": "UNKNOWN"},
        "classification": "CONFIDENTIAL",
    }


@pytest.mark.parametrize("items", [None, "not-a-list", {"unexpected": 1}])
def test_kyc_documents_require_a_list(items: Any) -> None:
    payload = {} if items is None else {"items": items}
    with pytest.raises(ConnectorError) as exc:
        customer(payload).documents("customer-a")
    assert exc.value.kind == ErrorKind.INVALID_RESPONSE


def test_empty_kyc_list_is_an_explicit_valid_response() -> None:
    docs, _ = customer({"items": []}).documents("customer-a")
    assert docs == []


def test_other_customer_document_is_rejected() -> None:
    with pytest.raises(ConnectorError) as exc:
        customer({"items": [document("customer-b")]}).documents("customer-a")
    assert exc.value.kind == ErrorKind.INVALID_RESPONSE


def test_other_customer_profile_is_rejected() -> None:
    with pytest.raises(ConnectorError) as exc:
        customer({"customer": profile("customer-b")}).profile("customer-a")
    assert exc.value.kind == ErrorKind.INVALID_RESPONSE


def test_other_customer_sanctions_summary_is_rejected() -> None:
    data = {
        "summary": {
            "customer_ref": "customer-b",
            "screening_status": "NO_MATCH",
            "list_version": "v1",
            "screened_at": NOW,
        }
    }
    connector = SanctionsConnector(cast(ConnectorHttpClient, FakeSource(data)), timedelta(hours=1))
    with pytest.raises(ConnectorError) as exc:
        connector.summary("customer-a")
    assert exc.value.kind == ErrorKind.INVALID_RESPONSE


def test_missing_policy_items_is_not_a_valid_empty_list() -> None:
    connector = PolicyConnector(cast(ConnectorHttpClient, FakeSource({})), timedelta(hours=1))
    with pytest.raises(ConnectorError) as exc:
        connector.policies()
    assert exc.value.kind == ErrorKind.INVALID_RESPONSE


@pytest.mark.parametrize("items", [None, "", {}, 0])
def test_explicit_non_list_kyc_items_are_invalid(items: Any) -> None:
    with pytest.raises(ConnectorError) as exc:
        customer({"items": items}).documents("customer-a")
    assert exc.value.kind == ErrorKind.INVALID_RESPONSE


def test_matching_customer_responses_are_accepted() -> None:
    result, _ = customer({"customer": profile("customer-a")}).profile("customer-a")
    docs, _ = customer({"items": [document("customer-a")]}).documents("customer-a")
    data = {
        "summary": {
            "customer_ref": "customer-a",
            "screening_status": "NO_MATCH",
            "list_version": "v1",
            "screened_at": NOW,
        }
    }
    summary, _ = SanctionsConnector(cast(ConnectorHttpClient, FakeSource(data)), timedelta(hours=1)).summary(
        "customer-a"
    )
    assert result.customer_ref == docs[0].customer_ref == summary.customer_ref == "customer-a"


def test_empty_policy_list_is_an_explicit_valid_response() -> None:
    connector = PolicyConnector(cast(ConnectorHttpClient, FakeSource({"items": []})), timedelta(hours=1))
    assert connector.policies()[0] == []


def test_cross_customer_document_never_reaches_content_connector() -> None:
    import uuid
    from types import SimpleNamespace

    from finagent.integrations.tool_gateway.gateway import ToolGateway

    class ContentSpy:
        calls = 0

        def content(self, document_id: str) -> tuple[bytes, str]:
            self.calls += 1
            return b"synthetic", "application/pdf"

    content = ContentSpy()
    connectors = SimpleNamespace(
        customers=lambda tenant_id: customer({"items": [document("customer-b")]}),
        documents=lambda tenant_id: content,
    )
    gateway = SimpleNamespace(_connectors=connectors)
    args = SimpleNamespace(customer_ref="customer-a", document_id="synthetic-doc")
    with pytest.raises(ConnectorError) as exc:
        ToolGateway._run(gateway, uuid.uuid4(), "fetch_kyc_document", args, None)  # type: ignore[arg-type]
    assert exc.value.kind == ErrorKind.INVALID_RESPONSE
    assert content.calls == 0


@pytest.mark.parametrize("items", [None, "", {}, 0])
def test_explicit_non_list_policy_items_are_invalid(items: Any) -> None:
    connector = PolicyConnector(cast(ConnectorHttpClient, FakeSource({"items": items})), timedelta(hours=1))
    with pytest.raises(ConnectorError) as exc:
        connector.policies()
    assert exc.value.kind == ErrorKind.INVALID_RESPONSE
