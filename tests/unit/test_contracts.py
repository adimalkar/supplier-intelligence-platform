"""Unit tests for shared Pydantic API contract models."""

from __future__ import annotations

from datetime import UTC, datetime
from typing import Any

import pytest
from pydantic import ValidationError

from src.common.kafka.serializers import serialize_json
from src.ingestion_api.models.contracts import (
    AgentQuery,
    AgentResponse,
    AlertEvent,
    DetectionResult,
    FieldDefinition,
    InspectionImageMeta,
    InspectionResult,
    SchemaValidationRequest,
    SupplierCreate,
    SupplierKPIResponse,
    SupplierUpdate,
    TelemetryBatchResponse,
    TelemetryRecord,
)

NOW = datetime(2027, 1, 1, 12, 0, 0, tzinfo=UTC)


def _valid_telemetry(**overrides: Any) -> dict[str, Any]:
    payload: dict[str, Any] = {
        "supplier_code": "PREC_MOTORS",
        "equipment_code": "PREC_SMT_01",
        "product_line_code": "PREC_LINE_A",
        "timestamp": NOW,
        "cycle_time_seconds": 30.0,
        "units_produced": 100,
        "units_passed": 97,
        "temperature_c": 45.0,
        "pressure_psi": 100.0,
        "vibration_mm_s": 2.5,
        "power_consumption_kw": 12.0,
    }
    payload.update(overrides)
    return payload


def _valid_alert(**overrides: Any) -> dict[str, Any]:
    payload: dict[str, Any] = {
        "alert_id": "alert-001",
        "supplier_code": "PREC_MOTORS",
        "severity": "warning",
        "alert_type": "yield_drop",
        "title": "Yield dropped",
        "description": "Yield fell below target threshold.",
        "metric_name": "yield_rate",
        "metric_value": 0.81,
        "threshold": 0.90,
        "timestamp": NOW,
    }
    payload.update(overrides)
    return payload


@pytest.mark.unit
class TestTelemetryContracts:
    def test_valid_record_preserves_identifiers(self) -> None:
        record = TelemetryRecord(**_valid_telemetry(units_passed=100))
        assert record.supplier_code == "PREC_MOTORS"
        assert record.equipment_code == "PREC_SMT_01"
        assert record.units_passed == 100

    def test_rejects_units_passed_exceeding_produced_any_key_order(self) -> None:
        with pytest.raises(ValidationError, match="units_passed cannot exceed units_produced"):
            TelemetryRecord(
                units_passed=11,
                units_produced=10,
                supplier_code="SUP_1",
                equipment_code="EQ_1",
                product_line_code="LINE_1",
                timestamp=NOW,
                cycle_time_seconds=10.0,
            )

    @pytest.mark.parametrize("field", ["units_produced", "units_passed"])
    @pytest.mark.parametrize("value", [True, False])
    def test_rejects_bool_unit_counts(self, field: str, value: bool) -> None:
        with pytest.raises(ValidationError, match="not a boolean"):
            TelemetryRecord(**_valid_telemetry(**{field: value}))

    @pytest.mark.parametrize("field", ["supplier_code", "equipment_code", "product_line_code"])
    @pytest.mark.parametrize("value", ["", "   ", "\t\n"])
    def test_rejects_blank_identifiers(self, field: str, value: str) -> None:
        with pytest.raises(ValidationError):
            TelemetryRecord(**_valid_telemetry(**{field: value}))

    @pytest.mark.parametrize(
        "field",
        [
            "cycle_time_seconds",
            "temperature_c",
            "pressure_psi",
            "vibration_mm_s",
            "power_consumption_kw",
        ],
    )
    @pytest.mark.parametrize("value", [float("nan"), float("inf"), float("-inf")])
    def test_rejects_non_finite_numeric_fields(self, field: str, value: float) -> None:
        with pytest.raises(ValidationError):
            TelemetryRecord(**_valid_telemetry(**{field: value}))

    def test_batch_response_rejects_negative_counts(self) -> None:
        ok = TelemetryBatchResponse(accepted=0, rejected=0)
        assert ok.accepted == 0
        with pytest.raises(ValidationError):
            TelemetryBatchResponse(accepted=-1, rejected=0)
        with pytest.raises(ValidationError):
            TelemetryBatchResponse(accepted=1, rejected=-1)


@pytest.mark.unit
class TestSupplierContracts:
    def test_supplier_create_and_update_valid(self) -> None:
        created = SupplierCreate(
            supplier_code="SUP_1",
            name="Precision Motors",
            location="Austin, TX",
            tier="tier_1",
        )
        assert created.supplier_code == "SUP_1"

        updated = SupplierUpdate(name=None, location=None, tier=None)
        assert updated.name is None

    @pytest.mark.parametrize("field", ["supplier_code", "name", "location"])
    def test_supplier_create_rejects_blank_strings(self, field: str) -> None:
        payload: dict[str, Any] = {
            "supplier_code": "SUP_1",
            "name": "Precision Motors",
            "location": "Austin, TX",
            "tier": "tier_1",
        }
        payload[field] = "   "
        with pytest.raises(ValidationError, match="must not be blank"):
            SupplierCreate(**payload)

    @pytest.mark.parametrize("field", ["name", "location"])
    def test_supplier_update_rejects_blank_strings(self, field: str) -> None:
        kwargs: dict[str, Any] = {field: "   "}
        with pytest.raises(ValidationError, match="must not be blank"):
            SupplierUpdate(**kwargs)

    def test_supplier_kpi_response_allows_none_and_zero(self) -> None:
        kpi = SupplierKPIResponse(supplier_code="SUP_1", avg_oee=0.0, avg_yield=None)
        assert kpi.avg_oee == 0.0
        assert kpi.avg_yield is None

    @pytest.mark.parametrize("field", ["avg_oee", "avg_yield", "avg_cycle_time"])
    @pytest.mark.parametrize("value", [-0.1, float("nan"), float("inf"), float("-inf")])
    def test_supplier_kpi_rejects_invalid_floats(self, field: str, value: float) -> None:
        kwargs: dict[str, Any] = {"supplier_code": "SUP_1", field: value}
        with pytest.raises(ValidationError):
            SupplierKPIResponse(**kwargs)

    @pytest.mark.parametrize(
        "field",
        ["total_units_produced", "total_units_passed", "total_runs", "defect_count"],
    )
    def test_supplier_kpi_rejects_negative_counts(self, field: str) -> None:
        with pytest.raises(ValidationError):
            SupplierKPIResponse(supplier_code="SUP_1", **{field: -1})

    def test_supplier_kpi_rejects_passed_gt_produced(self) -> None:
        with pytest.raises(ValidationError, match="total_units_passed cannot exceed"):
            SupplierKPIResponse(
                supplier_code="SUP_1",
                total_units_produced=10,
                total_units_passed=11,
            )


@pytest.mark.unit
class TestSchemaContracts:
    def test_field_definition_rejects_blank_name(self) -> None:
        with pytest.raises(ValidationError, match="must not be blank"):
            FieldDefinition(name="   ", type="float")

    def test_schema_request_rejects_blank_supplier_code(self) -> None:
        with pytest.raises(ValidationError, match="must not be blank"):
            SchemaValidationRequest(
                supplier_code="   ",
                schema_version="1.0.0",
                fields=[FieldDefinition(name="temperature_c", type="float")],
            )

    def test_schema_request_rejects_duplicate_field_names(self) -> None:
        with pytest.raises(ValidationError, match="Duplicate field names.*temperature_c"):
            SchemaValidationRequest(
                supplier_code="SUP_1",
                schema_version="1.0.1",
                fields=[
                    FieldDefinition(name="temperature_c", type="string", required=True),
                    FieldDefinition(name="temperature_c", type="float", required=True),
                    FieldDefinition(name="pressure_psi", type="float", required=True),
                ],
            )


@pytest.mark.unit
class TestInspectionAndAlertContracts:
    def test_inspection_image_meta_rejects_blank_required_fields(self) -> None:
        for field in ("image_id", "supplier_code", "equipment_code", "image_path"):
            payload: dict[str, Any] = {
                "image_id": "img-1",
                "supplier_code": "SUP_1",
                "equipment_code": "EQ_1",
                "timestamp": NOW,
                "image_path": "/tmp/img.jpg",
            }
            payload[field] = "  "
            with pytest.raises(ValidationError, match="must not be blank"):
                InspectionImageMeta(**payload)

    def test_detection_result_valid_bbox(self) -> None:
        det = DetectionResult(class_name="scratch", confidence=0.92, bbox=(0, 5, 10, 20))
        assert det.bbox == (0, 5, 10, 20)

    def test_detection_result_rejects_blank_class_name(self) -> None:
        with pytest.raises(ValidationError, match="must not be blank"):
            DetectionResult(class_name="   ", confidence=0.5, bbox=(0, 0, 10, 10))

    @pytest.mark.parametrize(
        "bbox",
        [
            (-1, 0, 10, 10),
            (0, -1, 10, 10),
            (10, 0, 10, 10),
            (0, 10, 10, 10),
            (20, 0, 10, 10),
            (0, 20, 10, 10),
        ],
    )
    def test_detection_result_rejects_invalid_bbox_geometry(
        self, bbox: tuple[int, int, int, int]
    ) -> None:
        with pytest.raises(ValidationError):
            DetectionResult(class_name="scratch", confidence=0.5, bbox=bbox)

    def test_detection_result_rejects_bool_bbox_coords(self) -> None:
        with pytest.raises(ValidationError, match="not a boolean"):
            DetectionResult(
                class_name="scratch",
                confidence=0.5,
                bbox=(False, 0, True, 10),  # type: ignore[arg-type]
            )

    @pytest.mark.parametrize("overall_result", ["pass", "fail"])
    def test_inspection_result_accepts_valid_outcomes(self, overall_result: str) -> None:
        result = InspectionResult(
            image_id="img-1",
            supplier_code="SUP_1",
            equipment_code="EQ_1",
            timestamp=NOW,
            detections=[],
            overall_result=overall_result,
        )
        assert result.overall_result == overall_result

    @pytest.mark.parametrize("overall_result", ["PASS", "unknown", ""])
    def test_inspection_result_rejects_invalid_outcomes(self, overall_result: str) -> None:
        with pytest.raises(ValidationError):
            InspectionResult(
                image_id="img-1",
                supplier_code="SUP_1",
                equipment_code="EQ_1",
                timestamp=NOW,
                detections=[],
                overall_result=overall_result,
            )

    def test_alert_event_valid_serializes_to_json(self) -> None:
        alert = AlertEvent(**_valid_alert(metric_value=-2.5, threshold=0.0))
        encoded = serialize_json(alert.model_dump())
        assert b'"metric_value": -2.5' in encoded

    @pytest.mark.parametrize("field", ["metric_value", "threshold"])
    @pytest.mark.parametrize("value", [float("nan"), float("inf"), float("-inf")])
    def test_alert_event_rejects_non_finite_values(self, field: str, value: float) -> None:
        with pytest.raises(ValidationError):
            AlertEvent(**_valid_alert(**{field: value}))

    @pytest.mark.parametrize("field", ["alert_id", "supplier_code", "alert_type", "title"])
    def test_alert_event_rejects_blank_required_fields(self, field: str) -> None:
        with pytest.raises(ValidationError, match="must not be blank"):
            AlertEvent(**_valid_alert(**{field: "   "}))

    def test_agent_query_and_response(self) -> None:
        query = AgentQuery(message="Show yield trends", conversation_id=None)
        assert query.message == "Show yield trends"
        response = AgentResponse(text="Yield is stable.")
        assert response.data is None
        with pytest.raises(ValidationError, match="must not be blank"):
            AgentQuery(message="   ")
