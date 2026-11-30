"""Legacy v1 tests retained for reference; v2 tests live under tests/."""
import pytest
pytest.skip("Legacy v1 tests target the old root package and sample-data layout.", allow_module_level=True)

import sys
from datetime import date
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent / "src"))
from cfo_agent import agents, tools  # noqa: E402

D = Path(__file__).parent.parent / "data"


def _load():
    return (tools.load_ledger(D / "ledger.csv"),
            tools.load_docs(D / "receivables.csv", "invoice_id", "customer"),
            tools.load_docs(D / "payables.csv", "bill_id", "vendor"),
            tools.load_balance(D / "balance.csv"))


def test_pnl_arithmetic():
    led, *_ = _load()
    p = tools.monthly_pnl(led, "2026-10")
    assert p.revenue == 200000 and p.cogs == 110000 and p.gross_profit == 90000
    assert p.net_profit == p.revenue - p.cogs - p.opex - p.interest - p.tax


def test_working_capital_formulas():
    assert round(tools.dso(100, 300), 1) == 30.0
    assert tools.dio(0, 0) == 0.0


def test_collection_probability_decreases_with_age():
    ps = [tools.collection_probability(x) for x in (0, 10, 45, 80, 200)]
    assert ps == sorted(ps, reverse=True)


def test_customer_delay_from_history():
    _, inv, *_ = _load()
    assert tools.customer_delay(inv)["Kappa Bank"] == 20  # paid 2026-11-20, due 2026-10-31


def test_cash_identity_each_week():
    led, inv, bills, bal = _load()
    r = agents.supervisor(led, inv, bills, bal)
    for s in r.scenarios:
        cash = bal.cash
        for w in s.weeks:
            cash += w.inflow - w.outflow
            assert abs(cash - w.closing_cash) < 0.05


def test_scenarios_are_ordered():
    led, inv, bills, bal = _load()
    by = {s.name: s for s in agents.supervisor(led, inv, bills, bal).scenarios}
    assert by["downside"].min_cash <= by["base"].min_cash <= by["upside"].min_cash


def test_sample_data_is_amber_with_actions():
    led, inv, bills, bal = _load()
    q = agents.supervisor(led, inv, bills, bal).liquidity
    assert q.status == "AMBER" and q.funding_gap > 0 and q.actions


def test_low_cash_is_red():
    led, inv, bills, bal = _load()
    bal.cash = 20000
    assert agents.supervisor(led, inv, bills, bal).liquidity.status == "RED"


def test_green_when_cash_is_ample():
    led, inv, bills, bal = _load()
    bal.cash = 600000
    q = agents.supervisor(led, inv, bills, bal).liquidity
    assert q.status == "GREEN" and q.funding_gap == 0


def test_overdue_detected():
    led, inv, bills, bal = _load()
    wc = agents.supervisor(led, inv, bills, bal).working_capital
    assert {o.invoice_id for o in wc.overdue} == {"I201", "I202", "I203", "I204"}
