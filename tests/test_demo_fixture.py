from __future__ import annotations

import json
from pathlib import Path

import main


def test_synthetic_demo_end_to_end_report(tmp_path, monkeypatch):
    root = Path(__file__).parents[1]
    output = tmp_path / "output"
    monkeypatch.setenv("DATA_DIR", str(root / "data"))
    monkeypatch.setenv("OUTPUT_DIR", str(output))
    monkeypatch.setenv("REPORT_MONTH", "2026-11")
    monkeypatch.delenv("ENABLE_LLM_SUMMARY", raising=False)
    monkeypatch.delenv("GITHUB_STEP_SUMMARY", raising=False)

    main.main()
    report = json.loads((output / "report.json").read_text(encoding="utf-8"))

    assert report["as_of"] == "2026-11-30"
    assert report["pnl"][-1]["revenue"] == 3_000_000
    assert report["pnl"][-1]["net_profit"] == 220_000
    assert report["pnl"][-1]["gross_margin"] == 0.4
    assert report["pnl"][-1]["net_margin"] == 0.0733

    wc = report["working_capital"]
    assert wc["net_working_capital"] == 5_450_000
    assert wc["ccc"] == 31.8
    assert wc["current_ratio"] == 3.48
    assert wc["quick_ratio"] == 2.48
    assert any("Overdue receivables" in alert for alert in wc["alerts"])

    assert len(report["scenarios"]) == 3
    for scenario in report["scenarios"]:
        assert len(scenario["weeks"]) == 13
        cash = report["liquidity"]["cash"]
        for week in scenario["weeks"]:
            cash = round(cash + week["inflow"] - week["outflow"], 2)
            assert abs(cash - week["closing_cash"]) < 0.02
        assert abs(min([report["liquidity"]["cash"]] +
                       [w["closing_cash"] for w in scenario["weeks"]]) -
                   scenario["min_cash"]) < 0.02

    downside = next(s for s in report["scenarios"] if s["name"] == "downside")
    assert downside["min_cash"] > report["liquidity"]["buffer"]
    assert report["liquidity"]["status"] == "GREEN"
    assert any("Follow up overdue receivables" in action
               for action in report["liquidity"]["actions"])
    assert (output / "report.md").is_file()


def test_demo_notice_explicitly_forbids_production_use():
    notice = (Path(__file__).parents[1] / "data" / "DEMO_NOTICE.md").read_text(encoding="utf-8")
    assert "داده مصنوعی" in notice
    assert "هرگز اطلاعات مالی محرمانه را در مخزن عمومی قرار ندهید" in notice
