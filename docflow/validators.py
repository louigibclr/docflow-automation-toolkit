"""Mathematical and business-rule validators for document triage pipelines."""

from __future__ import annotations

from datetime import date
import re


def validate_cpf_mod11(raw_id: str) -> tuple[bool, str]:
    """Validate a Brazilian CPF (11 digits) using Mod-11 check digits.

    Returns (is_valid, formatted_or_digits).
    """
    digits = re.sub(r"\D", "", raw_id or "")
    if len(digits) != 11 or len(set(digits)) == 1:
        return False, digits

    for check_pos in (9, 10):
        weight = check_pos + 1
        total = sum(int(digits[i]) * (weight - i) for i in range(check_pos))
        expected = (total * 10) % 11
        if expected == 10:
            expected = 0
        if int(digits[check_pos]) != expected:
            return False, digits

    formatted = f"{digits[:3]}.{digits[3:6]}.{digits[6:9]}-{digits[9:]}"
    return True, formatted


def is_time_barred(purchase_date: date, reference_date: date, years: int = 5) -> bool:
    """Return True when purchase_date is older than `years` years from reference_date."""
    try:
        cutoff = reference_date.replace(year=reference_date.year - years)
    except ValueError:
        # Handle Feb 29 on leap years safely
        cutoff = reference_date.replace(year=reference_date.year - years, day=28)
    return purchase_date < cutoff


def reconcile_balance(
    total_amount: float,
    payments: list[float],
    reported_balance: float | None = None,
    tolerance: float = 0.01,
) -> dict:
    """Compute exact total paid, remaining balance, and discrepancy against a reported balance."""
    total_paid = round(sum(float(p) for p in payments), 2)
    computed_balance = round(float(total_amount) - total_paid, 2)
    has_discrepancy = False
    discrepancy_amount = 0.0

    if reported_balance is not None:
        discrepancy_amount = round(computed_balance - float(reported_balance), 2)
        has_discrepancy = abs(discrepancy_amount) > tolerance

    return {
        "total_amount": round(float(total_amount), 2),
        "total_paid": total_paid,
        "computed_balance": computed_balance,
        "reported_balance": round(float(reported_balance), 2) if reported_balance is not None else None,
        "has_discrepancy": has_discrepancy,
        "discrepancy_amount": discrepancy_amount,
    }
