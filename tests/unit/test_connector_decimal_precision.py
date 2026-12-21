from datetime import UTC, datetime, timedelta
from decimal import Decimal

import httpx

from finagent.domain.aml_calculations import Threshold, compute
from finagent.integrations.http_client import ConnectorHttpClient
from finagent.integrations.sources import TransactionConnector


def test_json_numeric_amount_is_exact_through_connector_and_calculation() -> None:
    body = b"""{"schema_version":"1.0","as_of":"2026-09-15T00:00:00+00:00",
      "total_count":1,"next_cursor":null,"items":[{"source_transaction_id":"synthetic-1",
      "account_ref":"account-1","booking_time":"2026-09-15T12:00:00+00:00",
      "value_date":"2026-09-15","amount":0.123456789012345678,"currency":"USD",
      "direction":"CREDIT","status":"POSTED","channel":"TRANSFER"}]}"""
    http = httpx.Client(
        base_url="http://synthetic.test",
        transport=httpx.MockTransport(lambda _: httpx.Response(200, content=body)),
    )
    client = ConnectorHttpClient("synthetic", "http://synthetic.test", "synthetic", http=http)
    start = datetime(2026, 9, 15, tzinfo=UTC)
    window = TransactionConnector(client, timedelta(days=1)).fetch_window(
        "customer", start, start + timedelta(days=1)
    )
    assert window.completeness.status == "COMPLETE"
    assert window.items[0].amount == Decimal("0.123456789012345678")
    result = compute(
        [item.model_dump(mode="json") for item in window.items],
        threshold=Threshold(Decimal("100"), "USD", Decimal("10")),
        window_start=start,
        window_end=start + timedelta(days=1),
        expected_turnover=None,
    )
    assert result.values["posted_credit_total_USD"].value == "0.123456789012345678"
    http.close()


def test_json_integer_and_string_values_keep_their_types() -> None:
    body = b'{"schema_version":"1.0","as_of":"2026-09-15T00:00:00Z","count":3,"label":"1.20"}'
    http = httpx.Client(
        base_url="http://synthetic.test",
        transport=httpx.MockTransport(lambda _: httpx.Response(200, content=body)),
    )
    client = ConnectorHttpClient("synthetic", "http://synthetic.test", "synthetic", http=http)
    result = client.request_json("GET", "/test")
    assert result["count"] == 3 and isinstance(result["count"], int)
    assert result["label"] == "1.20"
    http.close()


def test_json_expected_turnover_is_exact_through_profile_and_calculation() -> None:
    from finagent.integrations.sources import CustomerKycConnector

    body = b"""{"schema_version":"1.0","as_of":"2026-09-15T00:00:00Z","customer":{
      "customer_ref":"customer-a","source_system":"synthetic","full_name":"Synthetic Person",
      "date_of_birth":null,"nationality":null,"residence_country":null,"occupation":null,
      "customer_type":"PERSON","onboarding_date":null,"kyc_status":"CURRENT","kyc_last_review":null,
      "expected_monthly_turnover":{"amount":0.123456789012345678,"currency":"USD"},
      "tax_residency":{"state":"UNKNOWN"},"classification":"CONFIDENTIAL"}}"""
    with httpx.Client(
        base_url="http://synthetic.test",
        transport=httpx.MockTransport(lambda _: httpx.Response(200, content=body)),
    ) as http:
        client = ConnectorHttpClient("synthetic", "http://synthetic.test", "synthetic", http=http)
        profile, _ = CustomerKycConnector(client, timedelta(days=1)).profile("customer-a")
        assert profile.expected_monthly_turnover is not None
        assert profile.expected_monthly_turnover.amount == Decimal("0.123456789012345678")
        expected = profile.model_dump(mode="json")["expected_monthly_turnover"]
        assert expected["amount"] == "0.123456789012345678"
        start = datetime(2026, 9, 15, tzinfo=UTC)
        result = compute(
            [],
            threshold=Threshold(Decimal("100"), "USD", Decimal("10")),
            window_start=start,
            window_end=start + timedelta(days=1),
            expected_turnover=expected,
        )
        assert result.values["expected_monthly_turnover_USD"].value == "0.123456789012345678"
