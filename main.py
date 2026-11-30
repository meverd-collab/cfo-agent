import dataclasses
import json
import os
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent / "src"))
from cfo_agent import agents, explain, report, tools  # noqa: E402


def main() -> None:
    p = Path(os.getenv("DATA_DIR", "data"))
    bal = tools.load_balance(p / "balance.csv")
    if os.getenv("AS_OF"):
        bal.as_of = os.environ["AS_OF"]
    rep = agents.supervisor(
        tools.load_ledger(p / "ledger.csv"),
        tools.load_docs(p / "receivables.csv", "invoice_id", "customer"),
        tools.load_docs(p / "payables.csv", "bill_id", "vendor"),
        bal, os.getenv("REPORT_MONTH") or None)
    rep.summary = explain.explain(rep)
    out = Path("output")
    out.mkdir(exist_ok=True)
    md = report.to_markdown(rep)
    (out / "report.md").write_text(md, encoding="utf-8")
    (out / "report.json").write_text(json.dumps(dataclasses.asdict(rep), indent=2, ensure_ascii=False),
                                     encoding="utf-8")
    print(md)
    summary = os.getenv("GITHUB_STEP_SUMMARY")
    if summary:
        with open(summary, "a", encoding="utf-8") as f:
            f.write(md)
    # a RED status makes the workflow visibly fail so someone is notified
    if rep.liquidity.status == "RED" and os.getenv("FAIL_ON_RED") == "1":
        sys.exit(1)


if __name__ == "__main__":
    main()
