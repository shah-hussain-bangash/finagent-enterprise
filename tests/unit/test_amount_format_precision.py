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

    def test_nonpositive_expected_turnover_is_disclosed_without_ratio(self):
        start = datetime(2026, 1, 1, tzinfo=UTC)
        for value in ("0", "-1"):
            calculation = compute(
                [
                    {
                        "source_transaction_id": "synthetic-credit",
                        "amount": "10.00",
                        "currency": "AED",
                        "direction": "CREDIT",
                        "status": "POSTED",
                        "channel": "TRANSFER",
                        "value_date": "2026-01-01",
                    }
                ],
                threshold=Threshold(Decimal(1000), "AED", Decimal(10)),
                window_start=start,
                window_end=start + timedelta(days=1),
                expected_turnover={"currency": "AED", "amount": value},
            )
            self.assertNotIn("credit_to_expected_ratio_AED", calculation.values)
            self.assertTrue(any("not positive" in note for note in calculation.disclosures))

    def test_ratio_uses_half_even_and_does_not_combine_currencies(self):
        start = datetime(2026, 1, 1, tzinfo=UTC)
        for amount, expected_ratio in (("125", "0.12"), ("135", "0.14")):
            items = [
                {
                    "source_transaction_id": currency,
                    "amount": value,
                    "currency": currency,
                    "direction": "CREDIT",
                    "status": "POSTED",
                    "channel": "TRANSFER",
                    "value_date": "2026-01-01",
                }
                for currency, value in (("AED", amount), ("USD", "999"))
            ]
            result = compute(
                items,
                threshold=Threshold(Decimal(1000), "AED", Decimal(10)),
                window_start=start,
                window_end=start + timedelta(days=1),
                expected_turnover={"currency": "AED", "amount": "1000"},
            )
            self.assertEqual(result.values["credit_to_expected_ratio_AED"].value, expected_ratio)
            self.assertNotIn("credit_to_expected_ratio_USD", result.values)
            self.assertTrue(
                any("USD" in note and "no conversion rule" in note for note in result.disclosures)
            )


if __name__ == "__main__":
    unittest.main()
