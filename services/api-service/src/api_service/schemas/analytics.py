"""Analytics schemas."""
from datetime import datetime
from pydantic import BaseModel
from typing import Any


class InspectionSummary(BaseModel):
    since: datetime
    inspections: int
    defects: int
    active_cameras: int
    avg_processing_time_ms: float | None


class DefectRatePoint(BaseModel):
    period: datetime | str
    total: int
    defects: int
    defect_rate_pct: float | None


class DefectRateSummary(BaseModel):
    data: list[DefectRatePoint]
    days: int


class ModelPerformanceSummary(BaseModel):
    models: list[dict[str, Any]]
