"""PostgreSQL analytics queries."""
from datetime import datetime, timezone
from typing import Any
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import case, distinct, func, select, text

from api_service.interfaces.i_analytics_repo import IAnalyticsRepository
from api_service.models.db_models import Inspection


class PgAnalyticsRepository(IAnalyticsRepository):
    def __init__(self, session: AsyncSession):
        self._session = session

    async def get_summary(self, since: datetime) -> dict[str, Any]:
        result = await self._session.execute(
            select(
                func.count().label("inspections"),
                func.coalesce(func.sum(case((Inspection.is_defective, 1), else_=0)), 0).label("defects"),
                func.count(distinct(Inspection.camera_id)).label("active_cameras"),
                func.avg(Inspection.processing_time_ms).label("avg_processing_time_ms"),
            ).where(Inspection.inspected_at >= since.astimezone(timezone.utc))
        )
        return dict(result.one()._mapping)

    async def get_defect_rates(self, days: int = 7) -> list[dict[str, Any]]:
        sql = text("""
            SELECT
                date_trunc('hour', inspected_at) AS period,
                count(*) AS total,
                sum(CASE WHEN is_defective THEN 1 ELSE 0 END) AS defects,
                round(
                    100.0 * sum(CASE WHEN is_defective THEN 1 ELSE 0 END) / NULLIF(count(*), 0), 2
                ) AS defect_rate_pct
            FROM inspections
            WHERE inspected_at >= now() - make_interval(days => :days)
            GROUP BY 1
            ORDER BY 1
        """)
        result = await self._session.execute(sql, {"days": days})
        return [dict(row._mapping) for row in result]

    async def get_model_performance(self) -> list[dict[str, Any]]:
        sql = text("""
            SELECT
                model_name, version, status, accuracy, f1_score, promoted_at, created_at
            FROM model_versions
            ORDER BY created_at DESC
            LIMIT 20
        """)
        result = await self._session.execute(sql)
        return [dict(row._mapping) for row in result]
