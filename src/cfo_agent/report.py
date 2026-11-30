from __future__ import annotations
from .models import CFOReport

ICON = {"GREEN": "🟢 GREEN", "AMBER": "🟡 AMBER", "RED": "🔴 RED"}


def _pct(x: float | None) -> str:
    return "N/A" if x is None else f"{x:.1%}"


def _ratio(x: float | None) -> str:
    return "N/A" if x is None else f"{x:.2f}"


def _days(x: float | None) -> str:
    return "N/A" if x is None else f"{x:.1f}"


def to_markdown(r: CFOReport) -> str:
    p0, p1 = r.pnl
    L = [f"# CFO Report (as of {r.as_of})", "", "## Summary", "", r.summary, "",
         f"## 1. Profit & Loss ({p1.month} vs {p0.month})", "",
         "| Line | " + p0.month + " | " + p1.month + " | Change |", "|---|---|---|---|"]
    for label, a, b in [("Revenue", p0.revenue, p1.revenue), ("COGS", p0.cogs, p1.cogs),
                        ("Gross profit", p0.gross_profit, p1.gross_profit), ("Opex", p0.opex, p1.opex),
                        ("EBIT", p0.ebit, p1.ebit), ("Interest", p0.interest, p1.interest),
                        ("Tax", p0.tax, p1.tax), ("**Net profit**", p0.net_profit, p1.net_profit)]:
        L.append(f"| {label} | {a:,.0f} | {b:,.0f} | {b-a:+,.0f} |")
    L += [f"| Gross margin | {_pct(p0.gross_margin)} | {_pct(p1.gross_margin)} | |",
          f"| Net margin | {_pct(p0.net_margin)} | {_pct(p1.net_margin)} | |", ""]
    w = r.working_capital
    L += ["## 2. Working capital", "", "| Metric | Value |", "|---|---|",
          f"| Receivables (AR) | {w.receivables:,.0f} |", f"| Payables (AP) | {w.payables:,.0f} |",
          f"| Inventory | {w.inventory:,.0f} |", f"| **Net working capital** | {w.net_working_capital:,.0f} |",
          f"| DSO / DIO / DPO (days) | {_days(w.dso)} / {_days(w.dio)} / {_days(w.dpo)} |",
          f"| Cash conversion cycle | {_days(w.ccc)} days |",
          f"| Current ratio / Quick ratio | {_ratio(w.current_ratio)} / {_ratio(w.quick_ratio)} |", ""]
    if w.alerts:
        L += ["**Alerts:** " + " ".join(w.alerts), ""]
    if w.overdue:
        L += ["| Overdue invoice | Customer | Amount | Days late | Collect prob. |", "|---|---|---|---|---|"]
        L += [f"| {o.invoice_id} | {o.customer} | {o.amount:,.0f} | {o.days_overdue} | {o.collect_prob:.0%} |"
              for o in w.overdue]
        L.append("")
    q = r.liquidity
    L += ["## 3. Liquidity control", "", f"**Status: {ICON[q.status]}**. Cash {q.cash:,.0f}, "
          f"minimum buffer {q.buffer:,.0f}. {q.runway_note}", ""]
    if q.funding_gap:
        L += [f"Funding gap vs buffer: **{q.funding_gap:,.0f}**"
              + (f" (first breach in week {q.first_breach_week})" if q.first_breach_week else ""), ""]
    L += [f"- {a}" for a in q.actions]
    L += ["", "## 4. 13-week cash forecast", "",
          "| Scenario | Revenue | Customer delay | Lowest cash | Week |", "|---|---|---|---|---|"]
    L += [f"| {s.name} | {s.revenue_factor:.0%} | {s.extra_delay_days:+d}d | {s.min_cash:,.0f} | {s.min_week} |"
          for s in r.scenarios]
    base = next(s for s in r.scenarios if s.name == "base")
    by = {s.name: s for s in r.scenarios}
    L += ["", "| Week | Start | Base in | Base out | Base closing | Downside closing | Upside closing |",
          "|---|---|---|---|---|---|---|"]
    for i, wk in enumerate(base.weeks):
        L.append(f"| {wk.week} | {wk.start} | {wk.inflow:,.0f} | {wk.outflow:,.0f} | {wk.closing_cash:,.0f} | "
                 f"{by['downside'].weeks[i].closing_cash:,.0f} | {by['upside'].weeks[i].closing_cash:,.0f} |")
    return "\n".join(L) + "\n"
