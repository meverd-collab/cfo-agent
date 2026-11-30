"""Deterministic finance calculations. No LLM here, so results are reproducible and testable."""
from __future__ import annotations
import csv
from datetime import date, timedelta
from pathlib import Path

from .models import Balance, Doc, LedgerRow, PnL

DEFAULT_DELAY_DAYS = 10     # used when a customer has no payment history
WEEKS_PER_MONTH = 52 / 12


def d(s: str) -> date:
    return date.fromisoformat(s)


def _read(path) -> list[dict]:
    with open(Path(path), newline="", encoding="utf-8") as f:
        return list(csv.DictReader(f))


def load_ledger(path) -> list[LedgerRow]:
    return [LedgerRow(r["date"], r["type"], r["category"], float(r["amount"])) for r in _read(path)]


def load_docs(path, id_col: str, party_col: str) -> list[Doc]:
    return [Doc(r[id_col], r[party_col], float(r["amount"]), r["issue_date"], r["due_date"],
                r["status"], r["paid_date"], r.get("flexible", "no").lower() == "yes")
            for r in _read(path)]


def load_balance(path) -> Balance:
    r = _read(path)[0]
    return Balance(r["as_of"], float(r["cash"]), float(r["inventory"]), float(r["short_term_debt"]),
                   float(r["min_cash_buffer"]), float(r["monthly_fixed_cash_costs"]),
                   float(r["monthly_debt_service"]))


# ---------- P&L ----------
def monthly_pnl(ledger: list[LedgerRow], month: str) -> PnL:
    s = {k: 0.0 for k in ("revenue", "cogs", "opex", "interest", "tax")}
    for r in ledger:
        if r.date.startswith(month) and r.type in s:
            s[r.type] += r.amount
    gp = s["revenue"] - s["cogs"]
    ebit = gp - s["opex"]
    net = ebit - s["interest"] - s["tax"]
    rev = s["revenue"]
    return PnL(month, rev, s["cogs"], gp, s["opex"], ebit, s["interest"], s["tax"], net,
               round(gp / rev, 4) if rev else 0.0, round(net / rev, 4) if rev else 0.0)


def prev_month(month: str) -> str:
    y, m = int(month[:4]), int(month[5:7])
    return f"{y-1}-12" if m == 1 else f"{y}-{m-1:02d}"


def latest_month(ledger: list[LedgerRow]) -> str:
    return max(r.date for r in ledger)[:7]


def sum_type(ledger: list[LedgerRow], typ: str, start: date, end: date) -> float:
    return sum(r.amount for r in ledger if r.type == typ and start < d(r.date) <= end)


# ---------- working capital ----------
def dso(ar: float, revenue_90d: float) -> float:
    return ar / revenue_90d * 90 if revenue_90d else 0.0


def dio(inv: float, cogs_90d: float) -> float:
    return inv / cogs_90d * 90 if cogs_90d else 0.0


def dpo(ap: float, cogs_90d: float) -> float:
    return ap / cogs_90d * 90 if cogs_90d else 0.0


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
    return (day - as_of).days // 7 + 1 if day > as_of else 1
