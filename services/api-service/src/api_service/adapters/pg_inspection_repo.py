"""PostgreSQL implementation of IInspectionRepository."""
from typing import Sequence
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import desc, func, or_, select

from api_service.interfaces.i_inspection_repo import IInspectionRepository
from api_service.models.db_models import Inspection


class PgInspectionRepository(IInspectionRepository):
    def __init__(self, session: AsyncSession):
        self._session = session

    async def save(self, inspection: Inspection) -> Inspection:
        self._session.add(inspection)
        await self._session.flush()
        await self._session.refresh(inspection)
        return inspection

    async def get_by_id(self, inspection_id: str) -> Inspection | None:
        result = await self._session.execute(
            select(Inspection).where(Inspection.inspection_id == inspection_id)
        )
        return result.scalar_one_or_none()

    async def list_recent(
        self, limit: int = 50, offset: int = 0, search: str | None = None
    ) -> Sequence[Inspection]:
        result = await self._session.execute(
            select(Inspection)
            .where(*self._matching(search))
            .order_by(desc(Inspection.inspected_at))
            .offset(offset)
            .limit(limit)
        )
        return result.scalars().all()

    async def count(self, search: str | None = None) -> int:
        return await self._session.scalar(
            select(func.count()).select_from(Inspection).where(*self._matching(search))
        )

    @staticmethod
    def _matching(search: str | None) -> list:
        if not search:
            return []
        columns = (
            Inspection.inspection_id, Inspection.image_id,
            Inspection.camera_id, Inspection.classification_label,
        )
        return [or_(*(column.icontains(search, autoescape=True) for column in columns))]
