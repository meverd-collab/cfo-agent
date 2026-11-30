"""Optional LLM layer. Numbers come from code; Claude only writes the executive summary.
Without ANTHROPIC_API_KEY a template summary is used."""
from __future__ import annotations
import dataclasses
import json
import os

from .models import CFOReport

MODEL = os.getenv("ANTHROPIC_MODEL", "claude-sonnet-5-5")


def _fallback(r: CFOReport) -> str:
    cur, prev = r.pnl[1], r.pnl[0]
    quick_ratio = "N/A" if r.working_capital.quick_ratio is None else f"{r.working_capital.quick_ratio:.2f}"
    ccc = "N/A" if r.working_capital.ccc is None else f"{r.working_capital.ccc:.0f} days"
    chg = (cur.net_profit - prev.net_profit)
    base = next(s for s in r.scenarios if s.name == "base")
    down = next(s for s in r.scenarios if s.name == "downside")
    return (f"{cur.month}: revenue {cur.revenue:,.0f}, net profit {cur.net_profit:,.0f} "
            f"({chg:+,.0f} vs {prev.month}). CCC {ccc}, "
            f"quick ratio {quick_ratio}. Liquidity status {r.liquidity.status}: "
            f"lowest cash {base.min_cash:,.0f} (base) / {down.min_cash:,.0f} (downside) against a "
            f"buffer of {r.liquidity.buffer:,.0f}.")


def explain(r: CFOReport) -> str:
    key = os.getenv("ANTHROPIC_API_KEY")
    if not key:
        return _fallback(r)
    try:
        import anthropic
        data = dataclasses.asdict(r)
        data.pop("summary", None)
        for s in data["scenarios"]:
            s["weeks"] = [{"week": w["week"], "closing_cash": w["closing_cash"]} for w in s["weeks"]]
        msg = anthropic.Anthropic(api_key=key).messages.create(
            model=MODEL, max_tokens=500,
            system=("You are a CFO advisor. Write a 4-6 sentence executive summary in English for the "
                    "CEO. Use ONLY the numbers provided. Cover profitability trend, working capital, "
                    "liquidity status and the top recommended actions. Do not invent facts."),
            messages=[{"role": "user", "content": json.dumps(data, ensure_ascii=False)}])
        return "".join(b.text for b in msg.content if getattr(b, "type", "") == "text").strip()
    except Exception as exc:
        return _fallback(r) + f" (LLM unavailable: {type(exc).__name__})"
