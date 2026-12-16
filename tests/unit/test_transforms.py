import math

import pytest

from src.pipeline.transforms.telemetry import clean_telemetry

pytestmark = pytest.mark.unit


def test_clean_telemetry_null_handling() -> None:
    payload = {
        "temperature_c": None,
        "pressure_psi": None,
        "vibration_mm_s": None,
        "power_consumption_kw": None,
    }
    cleaned = clean_telemetry(payload)
    assert cleaned["temperature_c"] == 0.0
    assert cleaned["pressure_psi"] == 0.0
    assert cleaned["vibration_mm_s"] == 0.0
    assert cleaned["power_consumption_kw"] == 0.0


def test_clean_telemetry_missing_keys_and_no_input_mutation() -> None:
    original: dict[str, object] = {"supplier_code": "PREC_MOTORS"}
    cleaned = clean_telemetry(original)

    assert cleaned["supplier_code"] == "PREC_MOTORS"
    assert cleaned["temperature_c"] == 0.0
    assert cleaned["pressure_psi"] == 0.0
    assert cleaned["vibration_mm_s"] == 0.0
    assert cleaned["power_consumption_kw"] == 0.0
    assert original == {"supplier_code": "PREC_MOTORS"}


def test_clean_telemetry_clipping() -> None:
    payload = {
        "temperature_c": 3000.0,
        "pressure_psi": -50.0,
        "vibration_mm_s": -10.0,
        "power_consumption_kw": -25.0,
    }
    cleaned = clean_telemetry(payload)
    assert cleaned["temperature_c"] == 2000.0
    assert cleaned["pressure_psi"] == 0.0
    assert cleaned["vibration_mm_s"] == 0.0
    assert cleaned["power_consumption_kw"] == 0.0

    below_abs_zero = clean_telemetry(
        {
            "temperature_c": -500.0,
            "pressure_psi": "42.5",
            "vibration_mm_s": 2,
            "power_consumption_kw": 100,
        }
    )
    assert below_abs_zero["temperature_c"] == -273.15
    assert below_abs_zero["pressure_psi"] == 42.5
    assert isinstance(below_abs_zero["vibration_mm_s"], float)
    assert below_abs_zero["vibration_mm_s"] == 2.0
    assert isinstance(below_abs_zero["power_consumption_kw"], float)
    assert below_abs_zero["power_consumption_kw"] == 100.0


def test_clean_telemetry_non_finite_values_reset_to_zero() -> None:
    payload = {
        "temperature_c": float("nan"),
        "pressure_psi": float("inf"),
        "vibration_mm_s": float("-inf"),
        "power_consumption_kw": float("nan"),
    }
    cleaned = clean_telemetry(payload)
    for key in ("temperature_c", "pressure_psi", "vibration_mm_s", "power_consumption_kw"):
        assert math.isfinite(cleaned[key])
        assert cleaned[key] == 0.0


def test_clean_telemetry_units_clamping() -> None:
    cleaned = clean_telemetry({"units_produced": 50, "units_passed": 65})
    assert cleaned["units_produced"] == 50
    assert cleaned["units_passed"] == 50

    negative_units = clean_telemetry({"units_produced": -5, "units_passed": -2})
    assert negative_units["units_produced"] == 0
    assert negative_units["units_passed"] == 0

    null_units = clean_telemetry({"units_produced": None, "units_passed": None})
    assert null_units["units_produced"] == 0
    assert null_units["units_passed"] == 0
