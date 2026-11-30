"""Safe input preflight for CFO report generation.

Missing source files produce an explicit insufficient-data report. No financial
figures are inferred, defaulted, or fabricated by this module.
"""
from __future__ import annotations

import json
from datetime import datetime, timezone
from pathlib import Path
from uuid import uuid4

REQUIRED_INPUT_FILES = (
    "balance.csv",
    "ledger.csv",
    "receivables.csv",
    "payables.csv",
)


def missing_input_files(data_dir: str | Path) -> list[str]:
    """Return required CSV names that are absent or are not regular files."""
    root = Path(data_dir)
    return [name for name in REQUIRED_INPUT_FILES if not (root / name).is_file()]


def write_insufficient_data_report(
    missing_files: list[str], output_dir: str | Path
) -> dict:
    """Write JSON/Markdown report envelope without inventing financial results."""
    generated_at = datetime.now(timezone.utc).isoformat()
    report_id = f"cfo-{uuid4().hex}"
    missing = sorted(set(missing_files))
    report = {
        "schema_version": "1.0",
        "report_id": report_id,
        "manager_id": "cfo",
        "generated_at": generated_at,
        "data_status": "partial",
        "status": "insufficient_data",
        "tasks": [],
        "risks": [{
            "severity": "blocking",
            "code": "missing_required_inputs",
            "detail": "CFO analysis was not run because required source files are missing.",
        }],
        "assumptions": [],
        "kpis": [],
        "actual_performance": [],
        "available_capacity": {},
        "unknowns": [f"Required input file is missing: {name}" for name in missing],
        "evidence_references": [],
        "missing_input_files": missing,
        "analysis_performed": False,
        "no_demo_data_used": True,
        "advisory_only": True,
    }

    out = Path(output_dir)
    out.mkdir(parents=True, exist_ok=True)
    (out / "report.json").write_text(
        json.dumps(report, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )
    lines = [
        "# گزارش مدیر مالی",
        "",
        "**وضعیت: اطلاعات ناکافی (insufficient_data)**",
        "",
        "تحلیل مالی اجرا نشد؛ فایل‌های ورودی ضروری در مسیر داده پیدا نشدند.",
        "",
        "## فایل‌های مفقود",
        "",
        *[f"- `{name}`" for name in missing],
        "",
        "## کنترل صحت",
        "",
        "- هیچ عدد مالی تخمین یا ساخته نشده است.",
        "- از داده نمونه یا ساختگی استفاده نشده است.",
        "- هیچ تصمیم، پرداخت، خرید یا تعهدی انجام نشده است.",
        "- پس از قرار دادن چهار فایل واقعی و معتبر، گزارش را دوباره اجرا کنید.",
        "",
        f"شناسه گزارش: `{report_id}`",
        "",
    ]
    markdown = "\n".join(lines)
    (out / "report.md").write_text(markdown, encoding="utf-8")
    return report
