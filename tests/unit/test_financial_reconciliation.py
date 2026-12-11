"""Regression coverage for exact, currency-separated investigation calculations."""

from datetime import UTC, datetime
from decimal import Decimal

from finagent.domain.aml_calculations import Threshold, compute


def test_posted_totals_reconcile_with_currency_status_and_band_boundaries() -> None:
    def tx(identifier: str, amount: str, currency: str, direction: str, status: str) -> dict[str, str]:
        return {
            "source_transaction_id": identifier,
            "amount": amount,
            "currency": currency,
            "direction": direction,
            "status": status,
            "channel": "CASH",
            "value_date": "2026-09-15",
        }

    items = [
        tx("a", "0.10", "AED", "CREDIT", "POSTED"),
        tx("b", "0.20", "AED", "CREDIT", "POSTED"),
        tx("c", "9.00", "AED", "CREDIT", "POSTED"),
        tx("d", "10.00", "AED", "CREDIT", "POSTED"),
        tx("e", "0.05", "AED", "DEBIT", "POSTED"),
        tx("f", "100.00", "AED", "CREDIT", "REVERSED"),
        tx("g", "1.10", "USD", "CREDIT", "POSTED"),
    ]
    result = compute(
        items,
        threshold=Threshold(Decimal("10"), "AED", Decimal("10")),
        window_start=datetime(2026, 9, 15, tzinfo=UTC),
        window_end=datetime(2026, 9, 16, tzinfo=UTC),
        expected_turnover={"amount": "20.00", "currency": "AED"},
    )
    values = {key: value.value for key, value in result.values.items()}
    assert values["posted_credit_total_AED"] == "19.30"
    assert values["posted_credit_total_USD"] == "1.10"
    assert values["posted_debit_total_AED"] == "0.05"
    assert values["excluded_reversed_count"] == "1"
    assert values["cash_below_threshold_count"] == "1"
    assert values["cash_below_threshold_total_AED"] == "9.00"
    assert values["credit_to_expected_ratio_AED"] == "0.96"
    assert any(
        item["source_transaction_id"] == "f" and item["reason"] == "status_reversed"
        for item in result.exclusions
    )
    assert any(
        "USD" in disclosure and "no conversion rule" in disclosure for disclosure in result.disclosures
    )


def test_refund_and_signed_amounts_are_not_silently_netted() -> None:
    items = [
        {
            "source_transaction_id": "original",
            "amount": "100.00",
            "currency": "AED",
            "direction": "CREDIT",
            "status": "POSTED",
            "channel": "TRANSFER",
            "value_date": "2026-09-15",
        },
        {
            "source_transaction_id": "refund",
            "amount": "25.00",
            "currency": "AED",
            "direction": "DEBIT",
            "status": "POSTED",
            "channel": "TRANSFER",
            "value_date": "2026-09-15",
        },
        {
            "source_transaction_id": "signed",
            "amount": "-5.00",
            "currency": "AED",
            "direction": "CREDIT",
            "status": "POSTED",
            "channel": "TRANSFER",
            "value_date": "2026-09-15",
        },
    ]
    result = compute(
        items,
        threshold=Threshold(Decimal("1000"), "AED", Decimal("10")),
        window_start=datetime(2026, 9, 15, tzinfo=UTC),
        window_end=datetime(2026, 9, 16, tzinfo=UTC),
        expected_turnover=None,
    )
    assert result.values["posted_credit_total_AED"].value == "95.00"
    assert result.values["posted_debit_total_AED"].value == "25.00"
    assert any("refund relationships and netting are not modeled" in d for d in result.disclosures)
    assert any("without sign normalization" in d for d in result.disclosures)
