from __future__ import annotations

import json

from cfo_agent.preflight import (
    REQUIRED_INPUT_FILES,
    missing_input_files,
    write_insufficient_data_report,
)


def test_all_required_files_are_reported_when_data_directory_is_empty(tmp_path):
    assert missing_input_files(tmp_path) == list(REQUIRED_INPUT_FILES)


def test_missing_input_report_is_written_without_financial_numbers(tmp_path):
    output = tmp_path / "output"
    report = write_insufficient_data_report(
        ["balance.csv", "ledger.csv"], output
    )

    assert report["status"] == "insufficient_data"
    assert report["data_status"] == "partial"
    assert report["analysis_performed"] is False
    assert report["no_demo_data_used"] is True
    assert report["manager_id"] == "cfo"
    assert report["schema_version"] == "1.0"
    assert report["tasks"] == []
    assert report["missing_input_files"] == ["balance.csv", "ledger.csv"]

    saved = json.loads((output / "report.json").read_text(encoding="utf-8"))
    markdown = (output / "report.md").read_text(encoding="utf-8")
    assert saved == report
    assert "insufficient_data" in markdown
    assert "هیچ عدد مالی تخمین یا ساخته نشده است" in markdown


def test_preflight_accepts_only_regular_required_files(tmp_path):
    for name in REQUIRED_INPUT_FILES:
        (tmp_path / name).write_text("header\n", encoding="utf-8")

    assert missing_input_files(tmp_path) == []

    (tmp_path / "ledger.csv").unlink()
    (tmp_path / "receivables.csv").unlink()
    (tmp_path / "receivables.csv").mkdir()
    assert missing_input_files(tmp_path) == ["ledger.csv", "receivables.csv"]


def test_main_writes_insufficient_data_artifact_when_inputs_are_missing(tmp_path, monkeypatch):
    import main as cfo_main

    data_dir = tmp_path / "empty-data"
    output_dir = tmp_path / "output"
    monkeypatch.setenv("DATA_DIR", str(data_dir))
    monkeypatch.setenv("OUTPUT_DIR", str(output_dir))
    monkeypatch.delenv("GITHUB_STEP_SUMMARY", raising=False)

    cfo_main.main()

    saved = json.loads((output_dir / "report.json").read_text(encoding="utf-8"))
    assert saved["status"] == "insufficient_data"
    assert saved["analysis_performed"] is False
    assert set(saved["missing_input_files"]) == set(REQUIRED_INPUT_FILES)
    assert (output_dir / "report.md").is_file()
