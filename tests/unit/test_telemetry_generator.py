import math

import numpy as np
import pytest

from src.edge_simulator.config import (
    EquipmentProfile,
    ProductLineProfile,
    SupplierProfile,
    get_supplier_profile,
)
from src.edge_simulator.generators.telemetry import TelemetryGenerator


def test_telemetry_generation():
    profile = get_supplier_profile("PREC_MOTORS")
    pl = profile.product_lines[0]
    eq = pl.equipment[0]

    generator = TelemetryGenerator(profile, pl, eq)

    data = generator.generate()
    assert data["supplier_code"] == "PREC_MOTORS"
    assert data["equipment_code"] == eq.equipment_code
    assert "timestamp_ms" in data
    assert 0 <= data["units_passed"] <= data["units_produced"]
    assert "temperature_c" in data
    assert "pressure_psi" in data
    assert "vibration_mm_s" in data
    assert "power_consumption_kw" in data

def test_anomaly_injection():
    profile = get_supplier_profile("PREC_MOTORS")
    pl = profile.product_lines[0]
    eq = pl.equipment[0]

    generator = TelemetryGenerator(profile, pl, eq, anomaly_mode=True)
    data = generator.generate()

    assert data["process_params"]["anomaly_flag"] == "true"
    assert data["vibration_mm_s"] >= eq.base_vibration_mm_s

def test_correlation():
    profile = get_supplier_profile("PREC_MOTORS")
    pl = profile.product_lines[0]
    eq = pl.equipment[0]

    generator = TelemetryGenerator(profile, pl, eq)

    temps = []
    pressures = []

    for _ in range(100):
        data = generator.generate()
        temps.append(data["temperature_c"])
        pressures.append(data["pressure_psi"])

    correlation = np.corrcoef(temps, pressures)[0, 1]
    assert correlation > 0.0  # Should be positively correlated


@pytest.mark.parametrize(
    "speed_factor",
    [0, 0.0, -1.5, float("nan"), float("inf"), float("-inf"), True, False],
)
def test_invalid_speed_factor_rejected(speed_factor):
    profile = get_supplier_profile("PREC_MOTORS")
    pl = profile.product_lines[0]
    eq = pl.equipment[0]

    with pytest.raises(ValueError, match="speed_factor"):
        TelemetryGenerator(profile, pl, eq, speed_factor=speed_factor)


@pytest.mark.parametrize(
    "cycle_time",
    [0, 0.0, -5.0, float("nan"), float("inf"), float("-inf"), True, False],
)
def test_invalid_base_cycle_time_rejected(cycle_time):
    eq = EquipmentProfile("EQ_01", 45.0, 100.0, 2.5, 12.0)
    pl = ProductLineProfile("LINE_01", [eq], cycle_time, 0.95, 100)
    profile = SupplierProfile("TEST_SUP", [pl])

    with pytest.raises(ValueError, match="base_cycle_time_sec"):
        TelemetryGenerator(profile, pl, eq)


def test_anomaly_temperature_drift_stays_bounded():
    np.random.seed(42)
    profile = get_supplier_profile("PREC_MOTORS")
    pl = profile.product_lines[0]
    eq = pl.equipment[0]

    generator = TelemetryGenerator(profile, pl, eq, anomaly_mode=True)
    for _ in range(200):
        data = generator.generate()
        assert -5.0 <= generator.temp_offset <= 5.0
        assert eq.base_temperature_c - 10.0 <= data["temperature_c"] <= eq.base_temperature_c + 15.0
        assert math.isfinite(data["power_consumption_kw"])
        assert 0.0 <= data["power_consumption_kw"] <= eq.base_power_kw * 2.0


def test_physical_lower_bounds_enforced(monkeypatch):
    eq = EquipmentProfile("EQ_LOW", 20.0, 0.0, 0.0, 10.0)
    pl = ProductLineProfile("LINE_LOW", [eq], 0.1, -1.5, 100)
    profile = SupplierProfile("TEST_LOW", [pl], anomaly_rate=0.0)

    generator = TelemetryGenerator(profile, pl, eq, anomaly_mode=False)
    monkeypatch.setattr(np.random, "normal", lambda loc=0.0, scale=1.0: -200.0)

    data = generator.generate()
    assert data["pressure_psi"] == 0.0
    assert data["vibration_mm_s"] == 0.0
    assert data["power_consumption_kw"] == 0.0
    assert data["cycle_time_seconds"] > 0.0
    assert data["units_produced"] >= 1
    assert 0 <= data["units_passed"] <= data["units_produced"]


def test_timestamps_advance_monotonically_with_speed_factor():
    profile = get_supplier_profile("PREC_MOTORS")
    pl = profile.product_lines[0]
    eq = pl.equipment[0]

    speed_factor = 2.0
    expected_step_ms = int((pl.base_cycle_time_sec / speed_factor) * 1000)
    generator = TelemetryGenerator(profile, pl, eq, speed_factor=speed_factor)
    start_ms = generator.current_time_ms

    first = generator.generate()
    second = generator.generate()

    assert first["timestamp_ms"] == start_ms + expected_step_ms
    assert second["timestamp_ms"] == first["timestamp_ms"] + expected_step_ms
    assert generator.step_count == 2

