"""Regression coverage for exact, currency-separated investigation calculations."""

from datetime import UTC, datetime
from decimal import Decimal, localcontext

import pytest

from finagent.agents.prep import _indicators
from finagent.agents.providers import _aml
from finagent.domain.aml_calculations import RULE_VERSION, Threshold, compute, fmt
from finagent.domain.money import Money


def test_three_decimal_currency_totals_are_not_rounded_to_cents() -> None:
    items = [
        {
            "source_transaction_id": "kwd-1",
            "amount": "1.001",
            "currency": "KWD",
            "direction": "CREDIT",
            "status": "POSTED",
            "channel": "TRANSFER",
            "value_date": "2026-09-15",
        },
        {
            "source_transaction_id": "kwd-2",
            "amount": "0.002",
            "currency": "KWD",
            "direction": "CREDIT",
            "status": "POSTED",
            "channel": "TRANSFER",
            "value_date": "2026-09-15",
        },
    ]
    result = compute(
        items,
        threshold=Threshold(Decimal("10.000"), "KWD", Decimal("10")),
        window_start=datetime(2026, 9, 15, tzinfo=UTC),
        window_end=datetime(2026, 9, 16, tzinfo=UTC),
        expected_turnover=None,
    )
    assert result.values["posted_credit_total_KWD"].value == "1.003"
    assert result.values["posted_credit_total_KWD"].rule_id == "posted-credit-total"
    assert result.as_dict()["rule_version"] == RULE_VERSION == "aml-calcs-0.4-SYNTHETIC"
    draft = _aml({"facts": {"calculations": result.as_dict()}, "evidence": {}})
    finding = next(item for item in draft["findings"] if item["claim_id"] == "aml-posted_credit_total_KWD")
    assert finding["value"] == "1.003"
    assert "KWD 1.003" in finding["claim"]


def test_amount_format_rejects_excessive_fractional_precision() -> None:
    with pytest.raises(ValueError, match="no more than 18 fractional digits"):
        fmt(Decimal("0.0000000000000000001"))


def test_money_addition_rejects_inexact_result() -> None:
    with localcontext() as context:
        context.prec = 28
        with pytest.raises(ValueError, match="monetary sum exceeds"):
            _ = Money("10000000000000000000000000", "KWD") + Money("0.001", "KWD")


@pytest.mark.parametrize("direction", ["CREDIT", "DEBIT"])
def test_monetary_totals_fail_instead_of_silently_rounding(direction: str) -> None:
    items = [
        {
            "source_transaction_id": identifier,
            "amount": amount,
            "currency": "KWD",
            "direction": direction,
            "status": "POSTED",
            "channel": "TRANSFER",
            "value_date": "2026-09-15",
        }
        for identifier, amount in (("large", "10000000000000000000000000"), ("small", "0.001"))
    ]
    with localcontext() as context:
        context.prec = 28
        with pytest.raises(ValueError, match="monetary sum exceeds"):
            compute(
                items,
                threshold=Threshold(Decimal("10"), "KWD", Decimal("10")),
                window_start=datetime(2026, 9, 15, tzinfo=UTC),
                window_end=datetime(2026, 9, 16, tzinfo=UTC),
                expected_turnover=None,
            )


def test_threshold_band_fails_instead_of_silently_rounding() -> None:
    with localcontext() as context:
        context.prec = 28
        with pytest.raises(ValueError, match="threshold band exceeds"):
            compute(
                [],
                threshold=Threshold(Decimal("99999999999999999999999999.99"), "AED", Decimal("33")),
                window_start=datetime(2026, 9, 15, tzinfo=UTC),
                window_end=datetime(2026, 9, 16, tzinfo=UTC),
                expected_turnover=None,
            )


def test_largest_signed_debit_is_an_actual_posted_value() -> None:
    items = [
        {
            "source_transaction_id": identifier,
            "amount": amount,
            "currency": "AED",
            "direction": "DEBIT",
            "status": status,
            "channel": "TRANSFER",
            "value_date": "2026-09-15",
        }
        for identifier, amount, status in (
            ("first", "-5.00", "POSTED"),
            ("second", "-10.00", "POSTED"),
            ("pending", "100.00", "PENDING"),
        )
    ]
    result = compute(
        items,
        threshold=Threshold(Decimal("1000"), "AED", Decimal("10")),
        window_start=datetime(2026, 9, 15, tzinfo=UTC),
        window_end=datetime(2026, 9, 16, tzinfo=UTC),
        expected_turnover=None,
    )
    assert result.values["largest_posted_debit_AED"].value == "-5.00"
    assert any("numerically greatest source-signed value" in disclosure for disclosure in result.disclosures)


def test_large_debit_indicator_does_not_claim_transfer_or_deposit_sequence() -> None:
    item = {
        "source_transaction_id": "cash-debit-only",
        "amount": "1000",
        "currency": "AED",
        "direction": "DEBIT",
        "status": "POSTED",
        "channel": "CASH",
        "value_date": "2026-09-15",
    }
    threshold = Threshold(Decimal("1000"), "AED", Decimal("10"))
    result = compute(
        [item],
        threshold=threshold,
        window_start=datetime(2026, 9, 15, tzinfo=UTC),
        window_end=datetime(2026, 9, 16, tzinfo=UTC),
        expected_turnover=None,
    )
    indicator = next(
        i
        for i in _indicators(result, threshold, None)  # type: ignore[arg-type]
        if i["indicator_id"] == "LARGE_OUTGOING_TRANSFER"
    )
    assert indicator["observed"] is True
    assert indicator["label"] == "A posted debit at or above the SYNTHETIC threshold (source-signed)"
    assert "transfer" not in indicator["label"].lower()
    assert "deposit" not in indicator["label"].lower()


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
