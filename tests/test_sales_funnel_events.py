import importlib.util
from pathlib import Path
import pytest

SCRIPT = Path(__file__).resolve().parents[1] / "scripts" / "meverd_specialist_analysis.py"
SPEC = importlib.util.spec_from_file_location("cfo_specialist_analysis", SCRIPT)
MODULE = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(MODULE)


def payment_event(**changes):
    item = {
        "event_id": "PAY-EVENT-1", "mission_id": "MISSION-0100",
        "lead_id": "LEAD-1", "stage": "paid",
        "observed_at": "2026-12-01T10:00:00Z",
        "source_id": "bank-ledger", "source_url": "https://example.com/payments/1",
        "evidence_ids": ["PAY-REC-1"], "payment_id": "PAY-1",
        "payment_record_id": "PAY-REC-1", "currency": "IRR", "amount": 100000,
    }
    item.update(changes)
    return item


def test_cfo_only_passes_through_payment_confirmations():
    result = MODULE.extract_sales_funnel_events("cfo", {
        "manager_id": "cfo", "mission_id": "MISSION-0100",
        "sales_funnel_events": [payment_event(phone="+000000000")],
    })
    assert len(result) == 1
    assert result[0]["payment_id"] == "PAY-1"
    assert "phone" not in result[0]


def test_cfo_rejects_non_payment_and_cross_mission_events():
    with pytest.raises(ValueError, match="stage not owned"):
        MODULE.extract_sales_funnel_events("cfo", {
            "manager_id": "cfo", "mission_id": "MISSION-0100",
            "sales_funnel_events": [payment_event(stage="order_confirmed")],
        })
    with pytest.raises(ValueError, match="mission_id mismatch"):
        MODULE.extract_sales_funnel_events("cfo", {
            "manager_id": "cfo", "mission_id": "MISSION-0100",
            "sales_funnel_events": [payment_event(mission_id="MISSION-0099")],
        })
