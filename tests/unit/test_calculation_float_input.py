from datetime import UTC, datetime
from decimal import Decimal

import pytest

from finagent.domain.aml_calculations import Threshold, compute


def _calculate(amount):
    item = {
        "source_transaction_id": "synthetic",
        "amount": amount,
        "currency": "USD",
        "direction": "CREDIT",
        "status": "POSTED",
        "channel": "TRANSFER",
        "value_date": "2026-01-01",
    }
    return compute(
        [item],
        threshold=Threshold(Decimal("100"), "USD", Decimal("10")),
        window_start=datetime(2026, 1, 1, tzinfo=UTC),
        window_end=datetime(2026, 2, 1, tzinfo=UTC),
        expected_turnover=None,
    )


def test_float_transaction_amount_is_rejected():
    with pytest.raises(TypeError, match="float amounts"):
        _calculate(0.1 + 0.2)


@pytest.mark.parametrize("amount", ["0.30", Decimal("0.30")])
def test_exact_amounts_remain_supported(amount):
    assert _calculate(amount).values["posted_credit_total_USD"].value == "0.30"


def test_float_expected_turnover_is_rejected():
    with pytest.raises(TypeError, match="float amounts"):
        compute(
            [],
            threshold=Threshold(Decimal("100"), "USD", Decimal("10")),
            window_start=datetime(2026, 1, 1, tzinfo=UTC),
            window_end=datetime(2026, 2, 1, tzinfo=UTC),
            expected_turnover={"currency": "USD", "amount": 0.1 + 0.2},
        )
