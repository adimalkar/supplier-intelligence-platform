import json
import uuid
from datetime import UTC, datetime
from typing import Any

import pytest

from src.common.kafka.serializers import (
    deserialize_json,
    make_event_id,
    make_timestamp,
    serialize_json,
    wrap_alert_event,
    wrap_image_event,
    wrap_telemetry_event,
)

pytestmark = pytest.mark.unit


def test_serialize_and_deserialize_roundtrip() -> None:
    event_id = uuid.uuid4()
    ts = datetime(2026, 12, 24, 14, 0, 0, tzinfo=UTC)
    payload: dict[str, Any] = {
        "event_id": event_id,
        "timestamp": ts,
        "raw": b"sensor-ok",
        "metrics": {"temperature_c": 42.5, "units_produced": 10},
    }

    encoded = serialize_json(payload)
    assert isinstance(encoded, bytes)

    decoded = deserialize_json(encoded)
    assert decoded == {
        "event_id": str(event_id),
        "timestamp": ts.isoformat(),
        "raw": "sensor-ok",
        "metrics": {"temperature_c": 42.5, "units_produced": 10},
    }


def test_serialize_json_replaces_invalid_utf8_bytes_and_rejects_unknown_types() -> None:
    encoded = serialize_json({"raw": b"\xff\xfeok"})
    assert json.loads(encoded.decode("utf-8")) == {"raw": "\ufffd\ufffdok"}

    with pytest.raises(TypeError, match="not JSON serializable"):
        serialize_json({"bad": {1, 2, 3}})


@pytest.mark.parametrize("bad_value", [float("nan"), float("inf"), float("-inf")])
def test_serialize_json_rejects_non_finite_floats(bad_value: float) -> None:
    with pytest.raises(ValueError, match="Out of range float values"):
        serialize_json({"temperature_c": bad_value})


@pytest.mark.parametrize(
    "raw_message",
    [
        b"",
        b"{not valid json",
        b"\xff\xfe",
        b'{"temperature_c": NaN}',
        b'{"temperature_c": Infinity}',
        b'{"temperature_c": -Infinity}',
    ],
)
def test_deserialize_json_returns_empty_dict_on_invalid_input(
    raw_message: bytes, caplog: pytest.LogCaptureFixture
) -> None:
    with caplog.at_level("ERROR"):
        result = deserialize_json(raw_message)

    assert result == {}
    assert any("Failed to deserialize Kafka message" in r.message for r in caplog.records)


@pytest.mark.parametrize(
    "raw_message",
    [
        b"[]",
        b"[1, 2, 3]",
        b"null",
        b"123",
        b'"hello"',
        b"true",
    ],
)
def test_deserialize_json_returns_empty_dict_for_non_object_json(
    raw_message: bytes, caplog: pytest.LogCaptureFixture
) -> None:
    with caplog.at_level("ERROR"):
        result = deserialize_json(raw_message)

    assert result == {}
    assert any("Expected JSON object from Kafka message" in r.message for r in caplog.records)


def test_make_event_id_and_make_timestamp() -> None:
    first = make_event_id()
    second = make_event_id()
    assert first != second
    assert str(uuid.UUID(first)) == first

    parsed = datetime.fromisoformat(make_timestamp())
    assert parsed.tzinfo == UTC


def test_wrap_event_helpers() -> None:
    telemetry = wrap_telemetry_event(
        supplier_code="PREC_MOTORS",
        equipment_code="PREC_SMT_01",
        product_line_code="PREC_LINE_A",
        timestamp="2026-12-24T14:00:00+00:00",
        cycle_time_seconds=30.0,
        units_produced=12,
        units_passed=11,
        temperature_c=45.2,
        pressure_psi=100.5,
        vibration_mm_s=2.3,
        power_consumption_kw=12.1,
    )
    assert str(uuid.UUID(telemetry["event_id"])) == telemetry["event_id"]
    assert telemetry["process_params"] == {}
    assert datetime.fromisoformat(telemetry["ingested_at"]).tzinfo == UTC
    assert deserialize_json(serialize_json(telemetry)) == telemetry

    image = wrap_image_event(
        supplier_code="PREC_MOTORS",
        equipment_code="PREC_AOI_01",
        timestamp="2026-12-24T14:00:00+00:00",
        image_path="/tmp/sie_images/sample.jpeg",
    )
    assert str(uuid.UUID(image["image_id"])) == image["image_id"]
    assert image["image_format"] == "jpeg"
    assert image["inspection_type"] == "visual"
    assert datetime.fromisoformat(image["ingested_at"]).tzinfo == UTC
    assert deserialize_json(serialize_json(image)) == image

    alert = wrap_alert_event(
        supplier_code="PREC_MOTORS",
        severity="warning",
        alert_type="yield_drop",
        title="Yield drop detected",
        description="Yield fell below threshold",
        metric_name="yield_rate",
        metric_value=0.82,
        threshold=0.90,
    )
    assert str(uuid.UUID(alert["alert_id"])) == alert["alert_id"]
    assert alert["metadata"] == {}
    assert datetime.fromisoformat(alert["timestamp"]).tzinfo == UTC
    assert deserialize_json(serialize_json(alert)) == alert
