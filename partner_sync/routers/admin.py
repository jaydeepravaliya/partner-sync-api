from __future__ import annotations

from datetime import datetime, timezone

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from ..database import get_session
from ..deps import require_internal_ops
from ..models import FieldConflict, SyncRun
from ..schemas import ConflictOut, ConflictResolve, SyncInResult, SyncOutResult, SyncRunOut
from ..services.sync import sync_in, sync_out

router = APIRouter(prefix="/admin", tags=["admin"], dependencies=[Depends(require_internal_ops)])


@router.get("/conflicts", response_model=list[ConflictOut])
async def list_conflicts(
    resolved: bool = Query(False),
    session: AsyncSession = Depends(get_session),
) -> list[FieldConflict]:
    stmt = select(FieldConflict).order_by(FieldConflict.detected_at.desc())
    stmt = stmt.where(FieldConflict.resolved_at.is_not(None) if resolved else FieldConflict.resolved_at.is_(None))
    result = await session.scalars(stmt)
    return list(result.all())


@router.post("/conflicts/{conflict_id}/resolve", response_model=ConflictOut)
async def resolve_conflict(
    conflict_id: int,
    payload: ConflictResolve,
    session: AsyncSession = Depends(get_session),
) -> FieldConflict:
    conflict = await session.get(FieldConflict, conflict_id)
    if conflict is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Conflict not found")
    conflict.resolved_at = datetime.now(timezone.utc)
    conflict.resolution_note = payload.resolution_note
    await session.commit()
    await session.refresh(conflict)
    return conflict


@router.get("/sync-runs", response_model=list[SyncRunOut])
async def list_sync_runs(session: AsyncSession = Depends(get_session)) -> list[SyncRun]:
    result = await session.scalars(select(SyncRun).order_by(SyncRun.started_at.desc()).limit(50))
    return list(result.all())


@router.post("/sync/trigger", response_model=SyncOutResult | SyncInResult)
async def trigger_sync(direction: str, session: AsyncSession = Depends(get_session)) -> dict:
    if direction == "out":
        return await sync_out(session)
    if direction == "in":
        return await sync_in(session)
    raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="direction must be 'out' or 'in'")
