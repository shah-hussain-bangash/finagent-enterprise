from datetime import UTC, datetime
from decimal import Decimal, localcontext

import pytest

from finagent.domain.aml_calculations import Threshold, _ratio_half_even, compute


@pytest.mark.parametrize(
    ("numerator", "expected"),
    [
        (201 * 10**25 - 1, "1.00"),
        (201 * 10**25, "1.00"),
        (201 * 10**25 + 1, "1.01"),
        (-(201 * 10**25 + 1), "-1.01"),
    ],
)
def test_turnover_ratio_rounds_exact_quotient_once(numerator: int, expected: str) -> None:
    item = {
        "source_transaction_id": "synthetic",
        "amount": str(numerator),
        "currency": "AED",
        "direction": "CREDIT",
        "status": "POSTED",
        "channel": "TRANSFER",
        "value_date": "2026-01-01",
    }
    with localcontext() as context:
        context.prec = 28
        result = compute(
            [item],
            threshold=Threshold(Decimal("100"), "AED", Decimal("10")),
            window_start=datetime(2026, 1, 1, tzinfo=UTC),
            window_end=datetime(2026, 2, 1, tzinfo=UTC),
            expected_turnover={"currency": "AED", "amount": str(200 * 10**25)},
        )
    assert result.values["credit_to_expected_ratio_AED"].value == expected


@pytest.mark.parametrize(
    ("numerator", "denominator", "expected"),
    [("1.005", "1", "1.00"), ("1.015", "1", "1.02"), ("-0.004", "1", "-0.00")],
)
def test_exact_half_even_ties_and_signed_zero(numerator: str, denominator: str, expected: str) -> None:
    assert _ratio_half_even(Decimal(numerator), Decimal(denominator)) == expected


def test_ratio_exceeding_active_precision_fails_closed() -> None:
    with localcontext() as context:
        context.prec = 4
        with pytest.raises(ValueError, match="turnover ratio exceeds"):
            _ratio_half_even(Decimal("1000"), Decimal("1"))
