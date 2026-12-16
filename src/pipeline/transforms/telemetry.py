import math
from typing import Any

_TELEMETRY_BOUNDS: dict[str, tuple[float, float | None]] = {
    "temperature_c": (-273.15, 2000.0),
    "pressure_psi": (0.0, None),
    "vibration_mm_s": (0.0, None),
    "power_consumption_kw": (0.0, None),
}


def _normalize_metric(value: Any, min_val: float, max_val: float | None) -> float:
    """Coerce a telemetry reading to a finite float clamped within physical bounds."""
    if value is None:
        numeric = 0.0
    else:
        numeric = float(value)
        if not math.isfinite(numeric):
            numeric = 0.0

    numeric = max(min_val, numeric)
    if max_val is not None:
        numeric = min(max_val, numeric)
    return numeric


def clean_telemetry(payload: dict[str, Any]) -> dict[str, Any]:
    """Clean and normalize telemetry data."""
    cleaned = payload.copy()

    for key, (min_val, max_val) in _TELEMETRY_BOUNDS.items():
        cleaned[key] = _normalize_metric(cleaned.get(key), min_val, max_val)

    if "units_produced" in cleaned:
        raw_produced = cleaned["units_produced"]
        cleaned["units_produced"] = 0 if raw_produced is None else max(0, int(raw_produced))

    if "units_passed" in cleaned:
        raw_passed = cleaned["units_passed"]
        units_passed = 0 if raw_passed is None else max(0, int(raw_passed))
        if "units_produced" in cleaned:
            units_passed = min(units_passed, cleaned["units_produced"])
        cleaned["units_passed"] = units_passed

    return cleaned
