"""Contract tests for explicit, manager-owned KPI record pass-through."""
import importlib.util
from pathlib import Path

SCRIPT = Path(__file__).resolve().parents[1] / "scripts" / "meverd_specialist_analysis.py"
SPEC = importlib.util.spec_from_file_location("meverd_specialist_analysis", SCRIPT)
MODULE = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(MODULE)


def record(**changes):
    item = {
        "record_id": "sales-order-001",
        "mission_id": "MISSION-0100",
        "kpi_id": "orders_confirmed",
        "kind": "actual",
        "value": 1,
        "unit": "order",
        "period_start": "2026-12-01T00:00:00+00:00",
        "period_end": "2026-12-01T23:59:59+00:00",
        "observed_at": "2026-12-02T08:00:00+00:00",
        "source_ids": ["sales-order-ledger"],
        "source_record_ids": ["ORD-1001"],
    }
    item.update(changes)
    return item


def test_empty_input_produces_no_invented_kpi_records():
    assert MODULE.extract_manager_kpi_records("sales", {"mission_id": "MISSION-0100"}) == []


def test_explicit_owned_record_is_passed_through_unchanged():
    item = record()
    assert MODULE.extract_manager_kpi_records(
        "sales", {"mission_id": "MISSION-0100", "kpi_records": [item]}
    ) == [item]


def test_cross_manager_kpi_is_rejected():
    try:
        MODULE.extract_manager_kpi_records(
            "crm", {"mission_id": "MISSION-0100", "kpi_records": [record()]}
        )
    except ValueError as exc:
        assert "not owned" in str(exc)
    else:
        raise AssertionError("cross-manager KPI must be rejected")


def test_cross_mission_kpi_is_rejected():
    try:
        MODULE.extract_manager_kpi_records(
            "sales", {"mission_id": "MISSION-0100",
                      "kpi_records": [record(mission_id="MISSION-0099")]}
        )
    except ValueError as exc:
        assert "mission_id mismatch" in str(exc)
    else:
        raise AssertionError("cross-mission KPI must be rejected")


def test_demo_report_cannot_submit_actual_kpi_records():
    try:
        MODULE.extract_manager_kpi_records(
            "sales", {"mission_id": "MISSION-0100", "demo_mode": True,
                      "kpi_records": [record()]}
        )
    except ValueError as exc:
        assert "demo/synthetic" in str(exc)
    else:
        raise AssertionError("demo KPI record must be rejected")
