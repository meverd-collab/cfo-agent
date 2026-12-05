"""Ownership and no-inference tests for the unit-economics report fragment."""
import importlib.util
from pathlib import Path
import pytest

SCRIPT = Path(__file__).resolve().parents[1] / "scripts" / "meverd_specialist_analysis.py"
SPEC = importlib.util.spec_from_file_location("specialist_analysis", SCRIPT)
MODULE = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(MODULE)

def test_missing_fragment_stays_empty():
    assert MODULE.extract_unit_economics_inputs("cfo", {"findings": {"price": 123}}) == []

def test_explicit_owned_fragment_is_preserved_exactly():
    fragment = {"candidate_id":"SKU-EXPLICIT-1","fixed_cost_per_period":"explicit-value"}
    assert MODULE.extract_unit_economics_inputs("cfo", {"unit_economics_inputs": [fragment]}) == [fragment]

def test_foreign_manager_fields_are_rejected():
    with pytest.raises(ValueError, match="outside manager ownership"):
        MODULE.extract_unit_economics_inputs("cfo", {"unit_economics_inputs": [{"candidate_id": "SKU-1", "purchase_price": {}}]})

def test_malformed_fragment_is_rejected():
    with pytest.raises(ValueError, match="must be a list"):
        MODULE.extract_unit_economics_inputs("cfo", {"unit_economics_inputs": {}})
