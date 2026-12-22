"""Deterministic AML calculations for one transaction window (AER-009, DIR-013, FR-023, SPR-031).

Every value an agent may state as a number comes from here, with a stable `calc_id`, the rule id and
version, and the excluded items with reasons. Currencies are never merged; a ratio against expected
turnover is produced only when both are in the same currency. The reporting threshold and the
"just below" band are SYNTHETIC configuration (DEC-02/AI-D02), not an institutional rule.
"""

from __future__ import annotations

from collections import defaultdict
from dataclasses import dataclass, field
from datetime import datetime
from decimal import Decimal, Inexact, getcontext, localcontext
from typing import Any

from finagent.domain.money import (
    CalculationLimitError,
    Direction,
    Money,
    Txn,
    TxStatus,
    exact_add,
    posted_credit_totals,
)

RULE_VERSION = "aml-calcs-0.5-SYNTHETIC"


def fmt(amount: Decimal) -> str:
    """Use at least two decimal places without discarding meaningful fractions."""
    exponent = amount.as_tuple().exponent
    if not isinstance(exponent, int) or exponent < -18:
        raise CalculationLimitError("amount must be finite with no more than 18 fractional digits")
    if not amount.is_zero() and amount.adjusted() >= getcontext().prec:
        raise CalculationLimitError("amount exceeds the supported decimal precision")
    if amount.is_zero():
        return "-0.00" if amount.is_signed() else "0.00"
    text = format(amount, "f")
    whole, dot, fraction = text.partition(".")
    if not dot:
        return f"{whole}.00"
    if not fraction[2:].strip("0"):
        return f"{whole}.{fraction[:2].ljust(2, '0')}"
    return text


def _ratio_half_even(numerator: Decimal, denominator: Decimal) -> str:
    """Round the exact quotient once, to two places, without intermediate rounding."""
    num, num_den = numerator.as_integer_ratio()
    den, den_den = denominator.as_integer_ratio()
    quotient, remainder = divmod(abs(num) * den_den * 100, num_den * den)
    divisor = num_den * den
    if 2 * remainder > divisor or (2 * remainder == divisor and quotient % 2):
        quotient += 1
    if len(str(quotient)) > getcontext().prec:
        raise CalculationLimitError("turnover ratio exceeds the supported decimal precision")
    sign = "-" if numerator.is_signed() else ""
    return f"{sign}{quotient // 100}.{quotient % 100:02d}"


@dataclass(frozen=True)
class CalcValue:
    calc_id: str
    label: str
    value: str  # canonical: "12" or "113000.00"
    currency: str | None
    rule_id: str

    def as_dict(self) -> dict[str, Any]:
        return {
            "calc_id": self.calc_id,
            "label": self.label,
            "value": self.value,
            "currency": self.currency,
            "rule_id": self.rule_id,
            "rule_version": RULE_VERSION,
        }


@dataclass
class CalcSet:
    values: dict[str, CalcValue] = field(default_factory=dict)
    exclusions: list[dict[str, str]] = field(default_factory=list)
    disclosures: list[str] = field(default_factory=list)

    def add(self, calc_id: str, label: str, value: str, currency: str | None, rule_id: str) -> None:
        self.values[calc_id] = CalcValue(calc_id, label, value, currency, rule_id)

    def as_dict(self) -> dict[str, Any]:
        return {
            "rule_version": RULE_VERSION,
            "values": {k: v.as_dict() for k, v in sorted(self.values.items())},
            "exclusions": self.exclusions,
            "disclosures": self.disclosures,
        }


@dataclass(frozen=True)
class Threshold:
    amount: Decimal
    currency: str
    band_pct: Decimal  # "just below" = [amount * (1 - band), amount)


def compute(
    items: list[dict[str, Any]],
    *,
    threshold: Threshold,
    window_start: datetime,
    window_end: datetime,
    expected_turnover: dict[str, Any] | None,
) -> CalcSet:
    out = CalcSet()
    if any(isinstance(item["amount"], float) for item in items):
        raise TypeError("float amounts are forbidden; use Decimal or str")
    txns = [
        Txn(
            str(t["source_transaction_id"]),
            Money(str(t["amount"]), str(t["currency"])),
            Direction(str(t["direction"])),
            TxStatus(str(t["status"])),
        )
        for t in items
    ]
    credits = posted_credit_totals(txns)
    for ccy, money in credits.totals.items():
        out.add(
            f"posted_credit_total_{ccy}", f"Posted credits ({ccy})", fmt(money.amount), ccy, credits.rule_id
        )
        out.add(
            f"posted_credit_count_{ccy}",
            f"Posted credit count ({ccy})",
            str(credits.counts[ccy]),
            None,
            credits.rule_id,
        )
    out.exclusions += [
        {"source_transaction_id": e.source_transaction_id, "reason": e.reason} for e in credits.exclusions
    ]
    debits: dict[str, Decimal] = defaultdict(Decimal)
    largest: dict[str, Decimal] = {}
    for tx in txns:
        if tx.direction is Direction.DEBIT and tx.status is TxStatus.POSTED:
            debits[tx.amount.currency] = exact_add(debits[tx.amount.currency], tx.amount.amount)
            prior = largest.get(tx.amount.currency)
            largest[tx.amount.currency] = tx.amount.amount if prior is None else max(prior, tx.amount.amount)
    for ccy, total in sorted(debits.items()):
        out.add(f"posted_debit_total_{ccy}", f"Posted debits ({ccy})", fmt(total), ccy, "posted-debit-total")
        out.add(
            f"largest_posted_debit_{ccy}",
            f"Largest posted debit ({ccy})",
            fmt(largest[ccy]),
            ccy,
            "largest-debit",
        )
    pending = sum(1 for t in txns if t.status is TxStatus.PENDING)
    reversed_ = sum(1 for t in txns if t.status is TxStatus.REVERSED)
    out.add("excluded_pending_count", "Pending transactions excluded", str(pending), None, "status-exclusion")
    out.add(
        "excluded_reversed_count", "Reversed transactions excluded", str(reversed_), None, "status-exclusion"
    )
    try:
        with localcontext() as context:
            context.traps[Inexact] = True
            low = threshold.amount * (1 - threshold.band_pct / 100)
    except Inexact as exc:
        raise CalculationLimitError("threshold band exceeds the supported decimal precision") from exc
    band = [
        t
        for t in items
        if t["channel"] == "CASH"
        and t["direction"] == "CREDIT"
        and t["status"] == "POSTED"
        and t["currency"] == threshold.currency
        and low <= Decimal(str(t["amount"])) < threshold.amount
    ]
    rule = "cash-below-threshold"
    out.add(
        "cash_below_threshold_count", "Cash deposits just below the threshold", str(len(band)), None, rule
    )
    band_total = Decimal(0)
    for transaction in band:
        band_total = exact_add(band_total, Decimal(str(transaction["amount"])))
    out.add(
        f"cash_below_threshold_total_{threshold.currency}",
        f"Total of those deposits ({threshold.currency})",
        fmt(band_total),
        threshold.currency,
        rule,
    )
    out.add(
        "cash_below_threshold_days",
        "Distinct days with such deposits",
        str(len({t["value_date"] for t in band})),
        None,
        rule,
    )
    out.add(
        "threshold_amount",
        f"SYNTHETIC reporting threshold ({threshold.currency})",
        fmt(threshold.amount),
        threshold.currency,
        rule,
    )
    out.add(
        "window_days",
        "Investigation window length (days)",
        str((window_end - window_start).days),
        None,
        "window",
    )
    if expected_turnover and expected_turnover.get("currency"):
        if isinstance(expected_turnover["amount"], float):
            raise TypeError("float amounts are forbidden; use Decimal or str")
        ccy = str(expected_turnover["currency"])
        expected = Decimal(str(expected_turnover["amount"]))
        out.add(
            f"expected_monthly_turnover_{ccy}",
            f"Expected monthly turnover ({ccy})",
            fmt(expected),
            ccy,
            "profile",
        )
        observed = credits.totals.get(ccy)
        if expected <= 0:
            out.disclosures.append(
                f"Expected monthly turnover ({ccy}) is not positive; "
                "the credit-to-expected ratio was not calculated."
            )
        if observed is not None and expected > 0:
            ratio = _ratio_half_even(observed.amount, expected)
            out.add(
                f"credit_to_expected_ratio_{ccy}",
                f"Posted credits / expected turnover ({ccy})",
                ratio,
                None,
                "turnover-ratio",
            )
        other = sorted(c for c in credits.totals if c != ccy)
        if other:
            out.disclosures.append(
                f"Credits in {', '.join(other)} are not compared with the {ccy} expected turnover "
                "(no conversion rule)."
            )
    out.disclosures.append(
        f"Window semantics [start, end); threshold and band are SYNTHETIC ({RULE_VERSION})."
    )
    out.disclosures.append(
        "Posted credits and debits are summed separately by supplied direction; "
        "refund relationships and netting are not modeled."
    )
    if any(t.amount.amount < 0 for t in txns):
        out.disclosures.append(
            "Negative transaction amounts are included as supplied without sign normalization; "
            "verify the source's direction and sign conventions."
        )
    if any(
        t.amount.amount < 0 and t.direction is Direction.DEBIT and t.status is TxStatus.POSTED for t in txns
    ):
        out.disclosures.append(
            "Largest posted debit is the numerically greatest source-signed value, not the largest absolute "
            "amount; validate the source's sign conventions before interpreting it."
        )
    return out
