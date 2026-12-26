"""Quản lý & xử lý cảnh báo kho lạnh (Mục 18)."""

from __future__ import annotations

import logging
from datetime import datetime, timezone
from typing import Literal

from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel, Field
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

from app.auth import get_current_user, get_room_ids
from app.database import get_session
from app.event_bus import event_bus

logger = logging.getLogger("dadn.alerts")
router = APIRouter(prefix="/api/alerts", tags=["Alerts"])

AlertStatus = Literal["CHUA_XU_LY", "DA_LEO_THANG", "DA_XU_LY"]

ALLOWED_TRANSITIONS: dict[str, set[str]] = {
    "CHUA_XU_LY": {"DA_LEO_THANG", "DA_XU_LY"},
    "DA_LEO_THANG": {"DA_XU_LY"},
    "DA_XU_LY": set(),
}


class AlertUpdateRequest(BaseModel):
    trang_thai_xu_ly: AlertStatus
    ghi_chu_xu_ly: str | None = Field(default=None, max_length=2000)


def _extract_user_id(user: dict) -> int | None:
    for key in ("user_id", "ma_nguoi_dung", "id", "sub"):
        val = user.get(key)
        if val is not None:
            try:
                return int(val)
            except (TypeError, ValueError):
                continue
    return None


@router.get("")
async def list_alerts(
    trang_thai: AlertStatus | None = Query(default=None),
    ma_phong_kho: int | None = Query(default=None),
    ma_thiet_bi: int | None = Query(default=None),
    limit: int = Query(default=50, ge=1, le=200),
    user: dict = Depends(get_current_user),
    session: AsyncSession = Depends(get_session),
):
    allowed_rooms = await get_room_ids(session, user)
    if not allowed_rooms:
        return []

    conditions = ["tb.ma_phong_kho IN :room_ids"]
    params: dict[str, object] = {"limit": limit}

    if trang_thai is not None:
        conditions.append("nk.trang_thai_xu_ly = :trang_thai")
        params["trang_thai"] = trang_thai
    if ma_phong_kho is not None:
        if ma_phong_kho not in allowed_rooms:
            raise HTTPException(403, "Phòng kho nằm ngoài phạm vi quản lý")
        conditions.append("tb.ma_phong_kho = :ma_phong_kho")
        params["ma_phong_kho"] = ma_phong_kho
    if ma_thiet_bi is not None:
        conditions.append("nk.ma_thiet_bi = :ma_thiet_bi")
        params["ma_thiet_bi"] = ma_thiet_bi

    sql = f"""
        SELECT
            nk.ma_nhat_ki_canh_bao,
            nk.ma_canh_bao,
            nk.ma_thiet_bi,
            tb.ten_thiet_bi,
            tb.ma_phong_kho,
            nk.ma_rule,
            nk.ma_nguoi_dung,
            nk.thoi_gian_phat,
            nk.gia_tri_canh_bao,
            nk.trang_thai_xu_ly,
            nk.thoi_gian_xu_ly,
            nk.ghi_chu_xu_ly,
            nk.canh_bao_mo
        FROM NhatKiCanhBao nk
        JOIN ThietBiIot tb ON tb.ma_thiet_bi = nk.ma_thiet_bi
        WHERE {" AND ".join(conditions)}
        ORDER BY nk.thoi_gian_phat DESC, nk.ma_nhat_ki_canh_bao DESC
        LIMIT :limit
    """
    from sqlalchemy import bindparam

    stmt = text(sql).bindparams(bindparam("room_ids", expanding=True))
    params["room_ids"] = sorted(allowed_rooms)
    rows = (await session.execute(stmt, params)).fetchall()
    return [dict(r._mapping) for r in rows]


@router.get("/{alert_id}")
async def get_alert(
    alert_id: int,
    user: dict = Depends(get_current_user),
    session: AsyncSession = Depends(get_session),
):
    row = (
        await session.execute(
            text(
                """
                SELECT
                    nk.ma_nhat_ki_canh_bao,
                    nk.ma_canh_bao,
                    nk.ma_thiet_bi,
                    tb.ten_thiet_bi,
                    tb.ma_phong_kho,
                    nk.ma_rule,
                    nk.ma_nguoi_dung,
                    nk.thoi_gian_phat,
                    nk.gia_tri_canh_bao,
                    nk.trang_thai_xu_ly,
                    nk.thoi_gian_xu_ly,
                    nk.ghi_chu_xu_ly,
                    nk.canh_bao_mo
                FROM NhatKiCanhBao nk
                JOIN ThietBiIot tb ON tb.ma_thiet_bi = nk.ma_thiet_bi
                WHERE nk.ma_nhat_ki_canh_bao = :alert_id
                LIMIT 1
                """
            ),
            {"alert_id": alert_id},
        )
    ).first()
    if row is None:
        raise HTTPException(404, "Không tìm thấy cảnh báo")

    allowed_rooms = await get_room_ids(session, user)
    if row.ma_phong_kho not in allowed_rooms:
        raise HTTPException(403, "Cảnh báo nằm ngoài phạm vi phòng kho được quản lý")
    return dict(row._mapping)


@router.patch("/{alert_id}")
async def update_alert(
    alert_id: int,
    payload: AlertUpdateRequest,
    user: dict = Depends(get_current_user),
    session: AsyncSession = Depends(get_session),
):
    row = (
        await session.execute(
            text(
                """
                SELECT
                    nk.ma_nhat_ki_canh_bao,
                    nk.ma_thiet_bi,
                    nk.trang_thai_xu_ly,
                    nk.ghi_chu_xu_ly,
                    tb.ma_phong_kho
                FROM NhatKiCanhBao nk
                JOIN ThietBiIot tb ON tb.ma_thiet_bi = nk.ma_thiet_bi
                WHERE nk.ma_nhat_ki_canh_bao = :alert_id
                LIMIT 1
                """
            ),
            {"alert_id": alert_id},
        )
    ).first()
    if row is None:
        raise HTTPException(404, "Không tìm thấy cảnh báo")

    allowed_rooms = await get_room_ids(session, user)
    if row.ma_phong_kho not in allowed_rooms:
        raise HTTPException(403, "Cảnh báo nằm ngoài phạm vi phòng kho được quản lý")

    current_status = str(row.trang_thai_xu_ly)
    next_status = payload.trang_thai_xu_ly
    if next_status != current_status and next_status not in ALLOWED_TRANSITIONS.get(current_status, set()):
        raise HTTPException(409, f"Không thể chuyển trạng thái cảnh báo từ {current_status} sang {next_status}")

    user_id = _extract_user_id(user)
    resolved_at = datetime.now(timezone.utc).replace(tzinfo=None) if next_status == "DA_XU_LY" else None
    note = payload.ghi_chu_xu_ly if payload.ghi_chu_xu_ly is not None else row.ghi_chu_xu_ly

    await session.execute(
        text(
            """
            UPDATE NhatKiCanhBao
            SET
                ma_nguoi_dung = COALESCE(:user_id, ma_nguoi_dung),
                trang_thai_xu_ly = :next_status,
                thoi_gian_xu_ly = COALESCE(:resolved_at, thoi_gian_xu_ly),
                ghi_chu_xu_ly = :note
            WHERE ma_nhat_ki_canh_bao = :alert_id
              AND ma_thiet_bi = :device_id
            """
        ),
        {
            "alert_id": alert_id,
            "device_id": int(row.ma_thiet_bi),
            "user_id": user_id,
            "next_status": next_status,
            "resolved_at": resolved_at,
            "note": note,
        },
    )
    await session.commit()

    await event_bus.publish(
        "alert.updated",
        {
            "alert_id": alert_id,
            "device_id": int(row.ma_thiet_bi),
            "from_status": current_status,
            "to_status": next_status,
            "handled_by": user_id,
        },
    )
    return {
        "ma_nhat_ki_canh_bao": alert_id,
        "ma_thiet_bi": int(row.ma_thiet_bi),
        "trang_thai_xu_ly": next_status,
    }