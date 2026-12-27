"""Inspection history endpoints."""
from fastapi import APIRouter, HTTPException, Query, Depends, Response
from api_service.schemas.inspection import InspectionRead, InspectionList
from api_service.schemas.text import Text
from api_service.container import get_container
from api_service.api.deps import get_current_user

router = APIRouter(prefix="/inspections", tags=["inspections"])


@router.get("", response_model=InspectionList)
async def list_inspections(
    page: int = Query(1, ge=1, le=2**31 - 1),  # times page_size it still fits the bigint of OFFSET
    page_size: int = Query(50, ge=1, le=200),
    search: Text | None = Query(None, max_length=128, description="Part of an ID, a camera or a defect type"),
    current_user: dict = Depends(get_current_user),
):
    container = get_container()
    offset = (page - 1) * page_size
    async with container.session_factory() as session:
        from api_service.adapters.pg_inspection_repo import PgInspectionRepository
        repo = PgInspectionRepository(session)
        items = await repo.list_recent(limit=page_size, offset=offset, search=search)
        return InspectionList(
            items=[InspectionRead.model_validate(i) for i in items],
            total=await repo.count(search=search),
            page=page,
            page_size=page_size,
        )


@router.get("/{inspection_id}", response_model=InspectionRead)
async def get_inspection(
    inspection_id: Text,
    current_user: dict = Depends(get_current_user),
):
    container = get_container()
    async with container.session_factory() as session:
        from api_service.adapters.pg_inspection_repo import PgInspectionRepository
        repo = PgInspectionRepository(session)
        item = await repo.get_by_id(inspection_id)
        if not item:
            raise HTTPException(status_code=404, detail="Inspection not found")
        return InspectionRead.model_validate(item)


@router.get("/{inspection_id}/frame", response_class=Response, responses={200: {"content": {"image/jpeg": {}}}})
async def get_frame(
    inspection_id: Text,
    current_user: dict = Depends(get_current_user),
):
    """The frame that was inspected, passed through so that the bucket stays private."""
    container = get_container()
    async with container.session_factory() as session:
        from api_service.adapters.pg_inspection_repo import PgInspectionRepository
        item = await PgInspectionRepository(session).get_by_id(inspection_id)
    frame = await container.frames.get(item.image_id) if item else None
    if frame is None:
        raise HTTPException(status_code=404, detail="Frame not found")
    return Response(frame, media_type="image/jpeg", headers={"Cache-Control": "private, max-age=3600"})
