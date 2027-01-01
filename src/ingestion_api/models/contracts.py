"""
SIE Analytics — Pydantic Models (API Contracts).

These are the shared data contracts that define the shape of all data
flowing through the system. Agents import from here:

    from src.ingestion_api.models.telemetry import TelemetryBatchRequest
    from src.ingestion_api.models.supplier import SupplierCreate, SupplierResponse

These models are used by:
- Agent 2 (Ingestion API) for request/response validation
- Agent 3 (Pipeline) for data transformation type safety
- Agent 6 (Dashboard) for query result typing
"""

from __future__ import annotations

from datetime import datetime  # noqa: TC003
from typing import Any

from pydantic import BaseModel, Field, field_validator, model_validator


def _require_non_blank(value: str, field_name: str) -> str:
    """Reject empty or whitespace-only strings without mutating the identifier."""
    if not value.strip():
        raise ValueError(f"{field_name} must not be blank")
    return value


def _reject_bool(value: Any, field_name: str) -> Any:
    """Prevent booleans from silently coercing to integers (True -> 1, False -> 0)."""
    if isinstance(value, bool):
        raise ValueError(f"{field_name} must be an integer, not a boolean")
    return value


# ━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
# TELEMETRY MODELS
# ━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━


class TelemetryRecord(BaseModel):
    """A single telemetry data point from a supplier."""

    supplier_code: str = Field(..., min_length=1, max_length=50, description="Unique supplier identifier")
    equipment_code: str = Field(..., min_length=1, max_length=50, description="Equipment identifier")
    product_line_code: str = Field(..., min_length=1, max_length=50, description="Product line identifier")
    timestamp: datetime = Field(..., description="Event timestamp (ISO-8601)")
    cycle_time_seconds: float = Field(..., gt=0, le=600, description="Cycle time in seconds")
    units_produced: int = Field(..., ge=0, description="Units produced in this cycle")
    units_passed: int = Field(..., ge=0, description="Units that passed QA")
    temperature_c: float = Field(default=0.0, ge=-50, le=500, description="Equipment temperature °C")
    pressure_psi: float = Field(default=0.0, ge=0, le=1000, description="Operating pressure PSI")
    vibration_mm_s: float = Field(default=0.0, ge=0, le=100, description="Vibration mm/s")
    power_consumption_kw: float = Field(default=0.0, ge=0, le=1000, description="Power consumption kW")
    process_params: dict[str, str] = Field(default_factory=dict, description="Additional process parameters")

    @field_validator("supplier_code", "equipment_code", "product_line_code")
    @classmethod
    def identifiers_not_blank(cls, v: str, info: Any) -> str:
        """Ensure required identifier strings are not blank."""
        return _require_non_blank(v, str(info.field_name))

    @field_validator("units_produced", "units_passed", mode="before")
    @classmethod
    def units_not_bool(cls, v: Any, info: Any) -> Any:
        """Reject boolean values for unit counts."""
        return _reject_bool(v, str(info.field_name))

    @model_validator(mode="after")
    def units_passed_lte_produced(self) -> TelemetryRecord:
        """Ensure units_passed does not exceed units_produced."""
        if self.units_passed > self.units_produced:
            raise ValueError("units_passed cannot exceed units_produced")
        return self


class TelemetryBatchRequest(BaseModel):
    """Batch telemetry ingestion request."""

    records: list[TelemetryRecord] = Field(..., min_length=1, max_length=1000)


class TelemetryBatchResponse(BaseModel):
    """Response from batch telemetry ingestion."""

    accepted: int = Field(..., ge=0, description="Number of records accepted")
    rejected: int = Field(default=0, ge=0, description="Number of records rejected")
    errors: list[str] = Field(default_factory=list, description="Validation error messages")


# ━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
# SUPPLIER MODELS
# ━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━


class SupplierCreate(BaseModel):
    """Request body for creating a new supplier."""

    supplier_code: str = Field(..., min_length=1, max_length=50)
    name: str = Field(..., min_length=1, max_length=200)
    location: str = Field(..., min_length=1, max_length=200)
    tier: str = Field(..., pattern=r"^tier_[1-3]$")
    contact_info: dict[str, str] = Field(default_factory=dict)

    @field_validator("supplier_code", "name", "location")
    @classmethod
    def fields_not_blank(cls, v: str, info: Any) -> str:
        """Ensure required supplier strings are not blank."""
        return _require_non_blank(v, str(info.field_name))


class SupplierUpdate(BaseModel):
    """Request body for updating a supplier."""

    name: str | None = Field(default=None, min_length=1, max_length=200)
    location: str | None = Field(default=None, min_length=1, max_length=200)
    tier: str | None = Field(default=None, pattern=r"^tier_[1-3]$")
    contact_info: dict[str, str] | None = None

    @field_validator("name", "location")
    @classmethod
    def optional_fields_not_blank(cls, v: str | None, info: Any) -> str | None:
        """Ensure provided supplier strings are not blank."""
        if v is None:
            return None
        return _require_non_blank(v, str(info.field_name))


class SupplierResponse(BaseModel):
    """Supplier data returned in API responses."""

    supplier_id: int
    supplier_code: str
    name: str
    location: str
    tier: str
    contact_info: dict[str, str]
    created_at: datetime
    updated_at: datetime

    model_config = {"from_attributes": True}


class SupplierKPIResponse(BaseModel):
    """Supplier KPI summary returned by the API."""

    supplier_code: str
    avg_oee: float | None = Field(default=None, ge=0.0, allow_inf_nan=False)
    avg_yield: float | None = Field(default=None, ge=0.0, allow_inf_nan=False)
    total_units_produced: int = Field(default=0, ge=0)
    total_units_passed: int = Field(default=0, ge=0)
    total_runs: int = Field(default=0, ge=0)
    defect_count: int = Field(default=0, ge=0)
    avg_cycle_time: float | None = Field(default=None, ge=0.0, allow_inf_nan=False)

    @field_validator("supplier_code")
    @classmethod
    def supplier_code_not_blank(cls, v: str) -> str:
        """Ensure supplier_code is not blank."""
        return _require_non_blank(v, "supplier_code")

    @model_validator(mode="after")
    def passed_units_lte_produced(self) -> SupplierKPIResponse:
        """Ensure total_units_passed does not exceed total_units_produced."""
        if self.total_units_passed > self.total_units_produced:
            raise ValueError("total_units_passed cannot exceed total_units_produced")
        return self


# ━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
# SCHEMA VALIDATION MODELS
# ━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━


class FieldDefinition(BaseModel):
    """Definition of a single field in a supplier schema."""

    name: str = Field(..., min_length=1)
    type: str = Field(..., description="Data type: string, integer, float, boolean, datetime, json")
    required: bool = Field(default=True)
    description: str = Field(default="")
    constraints: dict[str, Any] = Field(default_factory=dict, description="E.g., min, max, pattern")

    @field_validator("name")
    @classmethod
    def name_not_blank(cls, v: str) -> str:
        """Ensure field name is not blank."""
        return _require_non_blank(v, "name")


class SchemaValidationRequest(BaseModel):
    """Request to validate a proposed supplier data schema."""

    supplier_code: str
    schema_version: str = Field(..., pattern=r"^\d+\.\d+\.\d+$")
    fields: list[FieldDefinition] = Field(..., min_length=1)

    @field_validator("supplier_code")
    @classmethod
    def supplier_code_not_blank(cls, v: str) -> str:
        """Ensure supplier_code is not blank."""
        return _require_non_blank(v, "supplier_code")

    @field_validator("fields")
    @classmethod
    def field_names_unique(cls, fields: list[FieldDefinition]) -> list[FieldDefinition]:
        """Reject duplicate field names so compatibility checks cannot be bypassed."""
        seen: set[str] = set()
        duplicates: list[str] = []
        for field in fields:
            if field.name in seen and field.name not in duplicates:
                duplicates.append(field.name)
            seen.add(field.name)
        if duplicates:
            dup_str = ", ".join(duplicates)
            raise ValueError(f"Duplicate field names are not allowed: {dup_str}")
        return fields


class SchemaCompatibilityResult(BaseModel):
    """Result of schema compatibility check."""

    is_compatible: bool
    added_fields: list[str] = Field(default_factory=list)
    removed_fields: list[str] = Field(default_factory=list)
    type_changes: list[dict[str, str]] = Field(default_factory=list)
    warnings: list[str] = Field(default_factory=list)
    errors: list[str] = Field(default_factory=list)


# ━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
# IMAGE / CV MODELS
# ━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━


class InspectionImageMeta(BaseModel):
    """Metadata for an inspection image (passed through Kafka)."""

    image_id: str
    supplier_code: str
    equipment_code: str
    timestamp: datetime
    image_path: str
    image_format: str = "jpeg"
    inspection_type: str = "visual"  # "visual", "xray", "thermal"

    @field_validator("image_id", "supplier_code", "equipment_code", "image_path")
    @classmethod
    def required_fields_not_blank(cls, v: str, info: Any) -> str:
        """Ensure required image metadata strings are not blank."""
        return _require_non_blank(v, str(info.field_name))


class DetectionResult(BaseModel):
    """Result from the CV defect detection model."""

    class_name: str
    confidence: float = Field(..., ge=0.0, le=1.0)
    bbox: tuple[int, int, int, int]  # (x1, y1, x2, y2)

    @field_validator("class_name")
    @classmethod
    def class_name_not_blank(cls, v: str) -> str:
        """Ensure class_name is not blank."""
        return _require_non_blank(v, "class_name")

    @field_validator("bbox", mode="before")
    @classmethod
    def bbox_coords_not_bool(cls, v: Any) -> Any:
        """Reject boolean values inside bounding box coordinates."""
        if isinstance(v, (tuple, list)):
            for coord in v:
                _reject_bool(coord, "bbox coordinate")
        return v

    @field_validator("bbox")
    @classmethod
    def bbox_valid_geometry(cls, v: tuple[int, int, int, int]) -> tuple[int, int, int, int]:
        """Ensure bounding box has non-negative coordinates and positive area."""
        x1, y1, x2, y2 = v
        if x1 < 0 or y1 < 0:
            raise ValueError("bbox coordinates must be non-negative")
        if x2 <= x1 or y2 <= y1:
            raise ValueError("bbox must satisfy x2 > x1 and y2 > y1")
        return v


class InspectionResult(BaseModel):
    """Full inspection result combining image metadata + detections."""

    image_id: str
    supplier_code: str
    equipment_code: str
    timestamp: datetime
    detections: list[DetectionResult]
    overall_result: str = Field(..., pattern=r"^(pass|fail)$")  # "pass" or "fail"

    @field_validator("image_id", "supplier_code", "equipment_code")
    @classmethod
    def identifiers_not_blank(cls, v: str, info: Any) -> str:
        """Ensure required identifier strings are not blank."""
        return _require_non_blank(v, str(info.field_name))


# ━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
# ALERT MODELS
# ━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━


class AlertEvent(BaseModel):
    """An alert event (consumed from Kafka, displayed in dashboard)."""

    alert_id: str
    supplier_code: str
    severity: str = Field(..., pattern=r"^(critical|warning|info)$")
    alert_type: str  # "yield_drop", "equipment_fault", "quality_fail", "defect_detected"
    title: str
    description: str
    metric_name: str = ""
    metric_value: float = Field(default=0.0, allow_inf_nan=False)
    threshold: float = Field(default=0.0, allow_inf_nan=False)
    timestamp: datetime
    metadata: dict[str, Any] = Field(default_factory=dict)

    @field_validator("alert_id", "supplier_code", "alert_type", "title")
    @classmethod
    def required_fields_not_blank(cls, v: str, info: Any) -> str:
        """Ensure required alert strings are not blank."""
        return _require_non_blank(v, str(info.field_name))


# ━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
# AGENT AI MODELS
# ━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━


class AgentQuery(BaseModel):
    """Request to the Agentic AI module."""

    message: str = Field(..., min_length=1, max_length=2000)
    conversation_id: str | None = None

    @field_validator("message")
    @classmethod
    def message_not_blank(cls, v: str) -> str:
        """Ensure query message is not blank."""
        return _require_non_blank(v, "message")


class AgentResponse(BaseModel):
    """Response from the Agentic AI module."""

    text: str
    data: dict[str, Any] | None = None
    visualization_type: str | None = None  # "table", "line_chart", "bar_chart"
    sources: list[str] = Field(default_factory=list)
