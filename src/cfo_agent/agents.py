"""Four agents + a supervisor: P&L -> Working capital -> 13-week forecast -> Liquidity control."""
from __future__ import annotations
import math
from datetime import date, timedelta

from . import tools
from .models import (Balance, CFOReport, Doc, LedgerRow, Liquidity, OverdueInvoice, PnL, Scenario,
                     WeekFlow, WorkingCapital)

HORIZON_WEEKS = 13
SCENARIOS = [  # name, revenue factor, extra customer delay (days), collection-probability factor
    ("base", 1.00, 0, 1.00),
    ("downside", 0.85, 15, 0.90),
    ("upside", 1.10, -5, 1.00),
]


# 1) P&L Agent
def pnl_agent(ledger: list[LedgerRow], month: str) -> list[PnL]:
    return [tools.monthly_pnl(ledger, tools.prev_month(month)), tools.monthly_pnl(ledger, month)]


# 2) Working Capital Agent
def working_capital_agent(ledger, invoices: list[Doc], bills: list[Doc], bal: Balance) -> WorkingCapital:
    as_of = tools.d(bal.as_of)
    start = as_of - timedelta(days=90)
    rev90 = tools.sum_type(ledger, "revenue", start, as_of)
    cogs90 = tools.sum_type(ledger, "cogs", start, as_of)
    open_ar = [i for i in invoices if i.status == "open"]
    open_ap = [b for b in bills if b.status == "open"]
    ar, ap = sum(i.amount for i in open_ar), sum(b.amount for b in open_ap)
    s_dso, s_dio, s_dpo = tools.dso(ar, rev90), tools.dio(bal.inventory, cogs90), tools.dpo(ap, cogs90)
    cur_liab = ap + bal.short_term_debt
    overdue = []
    for i in open_ar:
        days = (as_of - tools.d(i.due_date)).days
        if days > 0:
            overdue.append(OverdueInvoice(i.doc_id, i.party, i.amount, days,
                                          tools.collection_probability(days)))
    overdue.sort(key=lambda o: -o.amount)
    wc = WorkingCapital(
        receivables=ar, payables=ap, inventory=bal.inventory,
        net_working_capital=bal.cash + ar + bal.inventory - ap - bal.short_term_debt,
        dso=round(s_dso, 1) if s_dso is not None else None,
        dio=round(s_dio, 1) if s_dio is not None else None,
        dpo=round(s_dpo, 1) if s_dpo is not None else None,
        ccc=round(s_dso + s_dio - s_dpo, 1)
            if s_dso is not None and s_dio is not None and s_dpo is not None else None,
        current_ratio=round((bal.cash + ar + bal.inventory) / cur_liab, 2) if cur_liab else None,
        quick_ratio=round((bal.cash + ar) / cur_liab, 2) if cur_liab else None,
        overdue=overdue)
    od_total = sum(o.amount for o in overdue)
    if ar and od_total / ar > 0.25:
        wc.alerts.append(f"Overdue receivables are {od_total/ar:.0%} of AR (limit 25%).")
    if wc.ccc is not None and wc.ccc > 60:
        wc.alerts.append(f"Cash conversion cycle {wc.ccc:.0f} days is long (>60).")
    if wc.quick_ratio is not None and wc.quick_ratio < 1.0:
        wc.alerts.append(f"Quick ratio {wc.quick_ratio} below 1.0.")
    if s_dso is not None and s_dpo is not None and s_dso > s_dpo + 15:
        wc.alerts.append("DSO exceeds DPO by more than 15 days: customers pay slower than we pay.")
    return wc


# 3) Forecast Agent: 13-week direct cash-flow forecast
def forecast_agent(ledger, invoices, bills, bal: Balance, wc: WorkingCapital) -> list[Scenario]:
    as_of = tools.d(bal.as_of)
    delays = tools.customer_delay(invoices)
    start90 = as_of - timedelta(days=90)
    rev_week = tools.sum_type(ledger, "revenue", start90, as_of) / (90 / 7)
    cogs_ratio = (tools.sum_type(ledger, "cogs", start90, as_of) /
                  max(tools.sum_type(ledger, "revenue", start90, as_of), 1))
    fixed_week = (bal.monthly_fixed_cash_costs + bal.monthly_debt_service) / tools.WEEKS_PER_MONTH
    # A missing ratio is only used as a zero lag when its corresponding forecast flow is zero:
    # no 90-day revenue means no projected new sales; no 90-day COGS means no projected new COGS.
    dso_w = max(0, round(wc.dso / 7)) if wc.dso is not None else 0
    dpo_w = max(0, round(wc.dpo / 7)) if wc.dpo is not None else 0
    out = []
    for name, rf, extra, cf in SCENARIOS:
        inflow = [0.0] * (HORIZON_WEEKS + 1)
        outflow = [0.0] * (HORIZON_WEEKS + 1)
        # existing receivables
        for i in (x for x in invoices if x.status == "open"):
            overdue_days = (as_of - tools.d(i.due_date)).days
            p = min(1.0, tools.collection_probability(overdue_days) * cf)
            delay = delays.get(i.party, tools.DEFAULT_DELAY_DAYS) + extra
            exp = max(tools.d(i.due_date) + timedelta(days=int(delay)), as_of + timedelta(days=7))
            w = tools.week_index(exp, as_of)
            if w <= HORIZON_WEEKS:
                inflow[w] += i.amount * p
        # existing payables are paid on due date
        for b in (x for x in bills if x.status == "open"):
            w = tools.week_index(max(tools.d(b.due_date), as_of + timedelta(days=1)), as_of)
            if w <= HORIZON_WEEKS:
                outflow[w] += b.amount
        # new sales: collected (97%) after DSO (+ extra delay); their COGS paid after DPO.
        # The collection factor (cf) only stresses EXISTING receivables, not future sales.
        lag = max(0, dso_w + round(extra / 7))
        for w in range(1, HORIZON_WEEKS + 1):
            sales = rev_week * rf
            if w + lag <= HORIZON_WEEKS:
                inflow[w + lag] += sales * 0.97
            if w + dpo_w <= HORIZON_WEEKS:
                outflow[w + dpo_w] += sales * cogs_ratio
            outflow[w] += fixed_week
        cash, weeks = bal.cash, []
        for w in range(1, HORIZON_WEEKS + 1):
            # Round the displayed flows before rolling cash forward so the report reconciles exactly.
            week_in, week_out = round(inflow[w], 2), round(outflow[w], 2)
            cash = round(cash + week_in - week_out, 2)
            weeks.append(WeekFlow(w, (as_of + timedelta(days=7 * (w - 1) + 1)).isoformat(),
                                  week_in, week_out, cash))
        low = min(weeks, key=lambda x: x.closing_cash)
        if bal.cash <= low.closing_cash:
            min_cash, min_week = bal.cash, 0
        else:
            min_cash, min_week = low.closing_cash, low.week
        out.append(Scenario(name, rf, extra, cf, weeks, min_cash, min_week))
    return out


# 4) Liquidity Control Agent
def liquidity_agent(bal: Balance, wc: WorkingCapital, scenarios: list[Scenario], bills: list[Doc]) -> Liquidity:
    by = {s.name: s for s in scenarios}
    base, down = by["base"], by["downside"]
    buffer = bal.min_cash_buffer
    if base.min_cash < buffer or bal.cash < buffer:
        status = "RED"
    elif down.min_cash < buffer:
        status = "AMBER"
    else:
        status = "GREEN"
    worst = down if down.min_cash < base.min_cash else base
    # Include current cash in the minimum; otherwise a below-buffer opening balance can show a zero gap.
    effective_min = min(bal.cash, worst.min_cash)
    gap = max(0.0, buffer - effective_min)
    breach = 0 if bal.cash < buffer else next((w.week for w in worst.weeks if w.closing_cash < buffer), None)
    first_neg = next((w.week for w in worst.weeks if w.closing_cash < 0), None)
    note = (f"Opening cash is below zero." if bal.cash < 0 else
            f"Cash falls below zero in week {first_neg} ({worst.name})." if first_neg else
            f"Lowest cash is {bal.cash:,.0f} at the report date." if bal.cash <= worst.min_cash else
            f"Lowest projected cash {worst.min_cash:,.0f} in week {worst.min_week} ({worst.name}).")
    actions: list[str] = []
    remaining = gap
    if gap > 0:
        # Week 0 means the buffer is already breached at the report date;
        # only near-term (week 1) flexible bills are relevant to immediate triage.
        horizon = 1 if breach == 0 else (breach if breach is not None else HORIZON_WEEKS)
        # Expected collections from these invoices are already included in the cash forecast.
        # List them as follow-up actions, but do not subtract them from the funding gap again.
        chase = list(wc.overdue)
        if chase:
            actions.append("Chase overdue invoices now: " + ", ".join(
                f"{o.customer} {o.invoice_id} ({o.amount:,.0f}, {o.days_overdue}d late)" for o in chase) + ".")
        as_of = tools.d(bal.as_of)
        flex = [b for b in bills if b.status == "open" and b.flexible
                and tools.week_index(tools.d(b.due_date), as_of) <= horizon]
        flex.sort(key=lambda b: -b.amount)
        deferred = []
        for b in flex:
            if remaining <= 0:
                break
            deferred.append(b)
            remaining -= b.amount
        if deferred:
            actions.append("Negotiate deferral of flexible bills: " + ", ".join(
                f"{b.party} {b.doc_id} ({b.amount:,.0f}, due {b.due_date})" for b in deferred) + ".")
        if remaining > 0:
            actions.append(f"Still short by about {remaining:,.0f}: arrange a credit line or short-term "
                           "financing, or cut discretionary spending (e.g. marketing).")
    else:
        actions.append("No action needed. Keep weekly monitoring.")
    return Liquidity(status, bal.cash, buffer, note, round(gap, 2), breach, actions)


def supervisor(ledger, invoices, bills, bal: Balance, month: str | None = None) -> CFOReport:
    month = month or tools.latest_month(ledger)
    pnl = pnl_agent(ledger, month)
    wc = working_capital_agent(ledger, invoices, bills, bal)
    scen = forecast_agent(ledger, invoices, bills, bal, wc)
    liq = liquidity_agent(bal, wc, scen, bills)
    return CFOReport(bal.as_of, pnl, wc, scen, liq)
