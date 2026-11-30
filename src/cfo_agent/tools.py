"""Deterministic finance calculations. No LLM here, so results are reproducible and testable."""
from __future__ import annotations
import csv
from datetime import date, timedelta
from pathlib import Path

from .models import Balance, Doc, LedgerRow, PnL

DEFAULT_DELAY_DAYS = 10     # used when a customer has no payment history
WEEKS_PER_MONTH = 52 / 12


def d(s: str) -> date:
    """Parse canonical ISO dates only; reject compact or non-zero-padded variants."""
    parsed = date.fromisoformat(s)
    if parsed.isoformat() != s:
        raise ValueError(f"Date must use YYYY-MM-DD format: {s!r}")
    return parsed


def resolve_as_of(balance_as_of: str, override: str | None = None) -> str:
    """The cash/balance snapshot date is authoritative; never roll stale balances forward."""
    authoritative = d(balance_as_of)
    if override:
        requested = d(override)
        if requested != authoritative:
            raise ValueError("AS_OF must match balance.csv as_of; update the balance snapshot for a new report date")
    return authoritative.isoformat()


def _read(path, required_columns: set[str]) -> list[dict]:
    """Read CSV rows and fail clearly on malformed or incomplete headers/records."""
    with open(Path(path), newline="", encoding="utf-8-sig") as f:
        reader = csv.DictReader(f)
        headers = reader.fieldnames
        if not headers:
            raise ValueError(f"{path}: CSV header row is missing or empty")
        if any(not name or not name.strip() for name in headers):
            raise ValueError(f"{path}: CSV contains an empty column name")
        if len(headers) != len(set(headers)):
            raise ValueError(f"{path}: CSV contains duplicate column names")
        missing = sorted(required_columns - set(headers))
        if missing:
            raise ValueError(f"{path}: missing required columns: {', '.join(missing)}")
        rows = []
        for n, row in enumerate(reader, 2):
            if None in row:
                raise ValueError(f"{path} row {n}: contains more values than the header")
            rows.append(row)
        return rows


def _amount(value: str, field: str) -> float:
    import math
    try:
        amount = float(value)
    except (TypeError, ValueError):
        raise ValueError(f"{field} must be numeric") from None
    if not math.isfinite(amount) or amount < 0:
        raise ValueError(f"{field} must be a finite non-negative number")
    return amount


def load_ledger(path) -> list[LedgerRow]:
    rows = _read(path, {"date", "type", "category", "amount"})
    allowed = {"revenue", "cogs", "opex", "interest", "tax"}
    out = []
    for n, r in enumerate(rows, 2):
        day = d(r["date"])
        typ = r["type"].strip().lower()
        if typ not in allowed:
            raise ValueError(f"ledger row {n}: unsupported type {typ!r}")
        if not r["category"].strip():
            raise ValueError(f"ledger row {n}: category is required")
        out.append(LedgerRow(day.isoformat(), typ, r["category"].strip(), _amount(r["amount"], f"ledger row {n} amount")))
    return out


def load_docs(path, id_col: str, party_col: str, as_of: str | None = None) -> list[Doc]:
    rows = _read(path, {id_col, party_col, "amount", "issue_date", "due_date", "status", "paid_date"})
    out = []
    seen = set()
    for n, r in enumerate(rows, 2):
        doc_id = r[id_col].strip()
        party = r[party_col].strip()
        if not doc_id or doc_id in seen:
            raise ValueError(f"{path} row {n}: document ID is missing or duplicated")
        seen.add(doc_id)
        issue, due = d(r["issue_date"]), d(r["due_date"])
        if as_of and issue > d(as_of):
            raise ValueError(f"{path} row {n}: issue_date is after report date")
        if due < issue:
            raise ValueError(f"{path} row {n}: due_date is before issue_date")
        status = r["status"].strip().lower()
        if status not in {"open", "paid"}:
            raise ValueError(f"{path} row {n}: status must be open or paid")
        paid_date = r["paid_date"].strip()
        if status == "paid" and not paid_date:
            raise ValueError(f"{path} row {n}: paid_date is required for paid documents")
        if status == "open" and paid_date:
            raise ValueError(f"{path} row {n}: open documents cannot have paid_date")
        if paid_date and d(paid_date) < issue:
            raise ValueError(f"{path} row {n}: paid_date is before issue_date")
        if paid_date and as_of and d(paid_date) > d(as_of):
            raise ValueError(f"{path} row {n}: paid_date is after report date")
        flex_raw = r.get("flexible", "no").strip().lower()
        if flex_raw not in {"yes", "no", ""}:
            raise ValueError(f"{path} row {n}: flexible must be yes or no")
        if not party:
            raise ValueError(f"{path} row {n}: party is required")
        out.append(Doc(doc_id, party, _amount(r["amount"], f"{path} row {n} amount"),
                       issue.isoformat(), due.isoformat(), status, paid_date,
                       flex_raw == "yes"))
    return out


def load_balance(path) -> Balance:
    rows = _read(path, {"as_of", "cash", "inventory", "short_term_debt", "min_cash_buffer",
                          "monthly_fixed_cash_costs", "monthly_debt_service"})
    if len(rows) != 1:
        raise ValueError("balance.csv must contain exactly one data row")
    r = rows[0]
    as_of = d(r["as_of"])
    vals = {k: _amount(r[k], f"balance.{k}") for k in
            ("cash", "inventory", "short_term_debt", "min_cash_buffer",
             "monthly_fixed_cash_costs", "monthly_debt_service")}
    return Balance(as_of.isoformat(), vals["cash"], vals["inventory"], vals["short_term_debt"],
                   vals["min_cash_buffer"], vals["monthly_fixed_cash_costs"],
                   vals["monthly_debt_service"])


# ---------- P&L ----------
def validate_month(month: str) -> str:
    if not isinstance(month, str) or len(month) != 7:
        raise ValueError("Month must use YYYY-MM format")
    try:
        parsed = date.fromisoformat(month + "-01")
    except ValueError:
        raise ValueError("Month must use a valid YYYY-MM value") from None
    if parsed.strftime("%Y-%m") != month:
        raise ValueError("Month must use YYYY-MM format")
    return month


def monthly_pnl(ledger: list[LedgerRow], month: str) -> PnL:
    validate_month(month)
    s = {k: 0.0 for k in ("revenue", "cogs", "opex", "interest", "tax")}
    for r in ledger:
        if r.date.startswith(month) and r.type in s:
            s[r.type] += r.amount
    gp = s["revenue"] - s["cogs"]
    ebit = gp - s["opex"]
    net = ebit - s["interest"] - s["tax"]
    rev = s["revenue"]
    return PnL(month, rev, s["cogs"], gp, s["opex"], ebit, s["interest"], s["tax"], net,
               round(gp / rev, 4) if rev > 0 else None,
               round(net / rev, 4) if rev > 0 else None)


def prev_month(month: str) -> str:
    validate_month(month)
    y, m = int(month[:4]), int(month[5:7])
    return f"{y-1}-12" if m == 1 else f"{y}-{m-1:02d}"


def latest_month(ledger: list[LedgerRow]) -> str:
    if not ledger:
        raise ValueError("ledger.csv contains no transactions; set REPORT_MONTH explicitly if a zero-activity period is intentional")
    return max(r.date for r in ledger)[:7]


def sum_type(ledger: list[LedgerRow], typ: str, start: date, end: date) -> float:
    return sum(r.amount for r in ledger if r.type == typ and start < d(r.date) <= end)


# ---------- working capital ----------
def dso(ar: float, revenue_90d: float) -> float | None:
    """Return None when the 90-day revenue denominator is zero; zero days would be misleading."""
    return ar / revenue_90d * 90 if revenue_90d > 0 else None


def dio(inv: float, cogs_90d: float) -> float | None:
    """Return None when the 90-day COGS denominator is zero; zero days would be misleading."""
    return inv / cogs_90d * 90 if cogs_90d > 0 else None


def dpo(ap: float, cogs_90d: float) -> float | None:
    """Return None when the 90-day COGS denominator is zero; zero days would be misleading."""
    return ap / cogs_90d * 90 if cogs_90d > 0 else None


def collection_probability(days_overdue: int) -> float:
    if days_overdue <= 0:
        return 0.97
    if days_overdue <= 30:
        return 0.90
    if days_overdue <= 60:
        return 0.75
    if days_overdue <= 90:
        return 0.50
    return 0.25


def customer_delay(invoices: list[Doc]) -> dict[str, float]:
    """Average days paid after due date, per customer, from paid invoices."""
    acc: dict[str, list[int]] = {}
    for i in invoices:
        if i.status == "paid" and i.paid_date:
            acc.setdefault(i.party, []).append((d(i.paid_date) - d(i.due_date)).days)
    return {k: sum(v) / len(v) for k, v in acc.items()}


def week_index(day: date, as_of: date) -> int:
    """1-based week number after as_of (week 1 = days 1..7)."""
    return (day - as_of - timedelta(days=1)).days // 7 + 1 if day > as_of else 1
