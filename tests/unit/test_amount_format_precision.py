import unittest
from datetime import UTC, datetime, timedelta
from decimal import Decimal

from finagent.domain.aml_calculations import Threshold, compute, fmt


class AmountFormatTests(unittest.TestCase):
    def test_28_digit_integer_formats_exactly(self):
        self.assertEqual(
            fmt(Decimal("9999999999999999999999999999")),
            "9999999999999999999999999999.00",
        )

    def test_fractional_values_are_not_silently_rounded(self):
        self.assertEqual(fmt(Decimal("1.2300")), "1.23")
        self.assertEqual(fmt(Decimal("1.2340")), "1.2340")
        self.assertEqual(fmt(Decimal("-0.001")), "-0.001")

    def test_fractional_precision_limit_is_explicit(self):
        with self.assertRaises(ValueError):
            fmt(Decimal("0.0000000000000000001"))

    def test_values_beyond_active_integer_precision_fail_explicitly(self):
        with self.assertRaisesRegex(ValueError, "supported decimal precision"):
            fmt(Decimal("1e28"))

    def test_large_posted_credit_is_reported_without_rounding(self):
        start = datetime(2026, 1, 1, tzinfo=UTC)
        calculation = compute(
            [
                {
                    "source_transaction_id": "synthetic-1",
                    "amount": "9999999999999999999999999999",
                    "currency": "AED",
                    "direction": "CREDIT",
                    "status": "POSTED",
                    "channel": "TRANSFER",
                    "value_date": "2026-01-01",
                }
            ],
            threshold=Threshold(Decimal("1000"), "AED", Decimal("10")),
            window_start=start,
            window_end=start + timedelta(days=1),
            expected_turnover=None,
        )
        self.assertEqual(
            calculation.values["posted_credit_total_AED"].value,
            "9999999999999999999999999999.00",
        )


if __name__ == "__main__":
    unittest.main()
