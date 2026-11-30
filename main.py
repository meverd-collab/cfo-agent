from __future__ import annotations
import dataclasses
import json
import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT / "src"))
from cfo_agent import agents, explain, report, tools  # noqa: E402
from cfo_agent.preflight import missing_input_files, write_insufficient_data_report  # noqa: E402


def main() -> None:
    data_dir = Path(os.getenv("DATA_DIR", "data"))
    out = Path(os.getenv("OUTPUT_DIR", "output"))

    # Missing inputs are an expected "not ready" state, not permission to use sample data.
    missing = missing_input_files(data_dir)
    if missing:
        result = write_insufficient_data_report(missing, out)
        print((out / "report.md").read_text(encoding="utf-8"))
        summary = os.getenv("GITHUB_STEP_SUMMARY")
        if summary:
            with open(summary, "a", encoding="utf-8") as f:
                f.write((out / "report.md").read_text(encoding="utf-8"))
        print(
            "CFO analysis not performed: required inputs are missing. "
            f"See {out / 'report.json'} and {out / 'report.md'}."
        )
        return

    bal = tools.load_balance(data_dir / "balance.csv")
    bal.as_of = tools.resolve_as_of(bal.as_of, os.getenv("AS_OF"))
    ledger = tools.load_ledger(data_dir / "ledger.csv")
    invoices = tools.load_docs(data_dir / "receivables.csv", "invoice_id", "customer", as_of=bal.as_of)
    bills = tools.load_docs(data_dir / "payables.csv", "bill_id", "vendor", as_of=bal.as_of)
    as_of = tools.d(bal.as_of)
    if any(tools.d(r.date) > as_of for r in ledger):
        raise ValueError("ledger contains entries after balance.as_of")
    if any(tools.d(x.issue_date) > as_of for x in invoices + bills):
        raise ValueError("receivables/payables contain documents issued after balance.as_of")
    report_month = os.getenv("REPORT_MONTH") or None
    if report_month and report_month > bal.as_of[:7]:
        raise ValueError("REPORT_MONTH cannot be after the report date")
    rep = agents.supervisor(ledger, invoices, bills, bal, report_month)
    # LLM summaries are disabled by default; set ENABLE_LLM_SUMMARY=1 explicitly to opt in.
    rep.summary = explain.explain(rep) if os.getenv("ENABLE_LLM_SUMMARY") == "1" else explain._fallback(rep)
    out.mkdir(parents=True, exist_ok=True)
    md = report.to_markdown(rep)
    (out / "report.md").write_text(md, encoding="utf-8")
    (out / "report.json").write_text(json.dumps(dataclasses.asdict(rep), indent=2, ensure_ascii=False), encoding="utf-8")
    print(md)
    summary = os.getenv("GITHUB_STEP_SUMMARY")
    if summary:
        with open(summary, "a", encoding="utf-8") as f:
            f.write(md)
    if rep.liquidity.status == "RED" and os.getenv("FAIL_ON_RED") == "1":
        sys.exit(1)


if __name__ == "__main__":
    main()
