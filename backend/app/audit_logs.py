"""Tra cứu nhật ký thao tác & lịch sử cảnh báo kho lạnh (Mục 20)."""

from __future__ import annotations

from datetime import datetime
from typing import Literal

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import bindparam, text
from sqlalchemy.ext.asyncio import AsyncSession

from app.auth import get_current_user, get_room_ids
from app.database import get_session

router = APIRouter(prefix="/api/audit-logs", tags=["Audit Logs"])

OperationResult = Literal["THANH_CONG", "THAT_BAI", "HET_THOI_GIAN"]
ActorType = Literal["NGUOI_DUNG", "LICH_TRINH", "RULE"]
AlertStatus = Literal["CHUA_XU_LY", "DA_LEO_THANG", "DA_XU_LY"]


def _infer_actor_type(
    user_id: int | None,
    schedule_id: int | None,
    rule_id: int | None,
) -> str:
    if user_id is not None:
        return "NGUOI_DUNG"
    if schedule_id is not None:
        return "LICH_TRINH"
    if rule_id is not None:
        return "RULE"
    return "KHONG_XAC_DINH"


@router.get("/operations")
async def list_operation_logs(
    ma_phong_kho: int | None = Query(default=None),
    ma_thiet_bi: int | None = Query(default=None),
    ket_qua: OperationResult | None = Query(default=None),
    tac_nhan: ActorType | None = Query(default=None),
    from_time: datetime | None = Query(default=None),
    to_time: datetime | None = Query(default=None),
    limit: int = Query(default=50, ge=1, le=200),
    offset: int = Query(default=0, ge=0),
    user: dict = Depends(get_current_user),
    session: AsyncSession = Depends(get_session),
):
    allowed_rooms = await get_room_ids(session, user)
    if not allowed_rooms:
        return {"items": [], "total": 0, "limit": limit, "offset": offset}

    conditions = ["tb.ma_phong_kho IN :room_ids"]
    params: dict[str, object] = {"limit": limit, "offset": offset}

    if ma_phong_kho is not None:
        if ma_phong_kho not in allowed_rooms:
            raise HTTPException(403, "Phòng kho nằm ngoài phạm vi quản lý")
        conditions.append("tb.ma_phong_kho = :ma_phong_kho")
        params["ma_phong_kho"] = ma_phong_kho

    if ma_thiet_bi is not None:
        conditions.append("nk.ma_thiet_bi = :ma_thiet_bi")
        params["ma_thiet_bi"] = ma_thiet_bi

    if ket_qua is not None:
        conditions.append("nk.ket_qua_thao_tac = :ket_qua")
        params["ket_qua"] = ket_qua

    if tac_nhan == "NGUOI_DUNG":
        conditions.append("nk.ma_nguoi_dung IS NOT NULL")
    elif tac_nhan == "LICH_TRINH":
        conditions.append("nk.ma_lich_trinh IS NOT NULL")
    elif tac_nhan == "RULE":
        conditions.append("nk.ma_rule IS NOT NULL")

    if from_time is not None:
        conditions.append("nk.thoi_gian_ghi >= :from_time")
        params["from_time"] = from_time.replace(tzinfo=None)

    if to_time is not None:
        conditions.append("nk.thoi_gian_ghi <= :to_time")
        params["to_time"] = to_time.replace(tzinfo=None)

    where_clause = " AND ".join(conditions)

    count_sql = f"""
        SELECT COUNT(*) AS total
        FROM NhatKiThaoTac nk
        JOIN ThietBiIot tb ON tb.ma_thiet_bi = nk.ma_thiet_bi
        WHERE {where_clause}
    """
    total_row = (
        await session.execute(
            text(count_sql).bindparams(bindparam("room_ids", expanding=True)),
            {**params, "room_ids": sorted(allowed_rooms)},
        )
    ).first()
    total = int(total_row.total or 0) if total_row else 0

    data_sql = f"""
        SELECT
            nk.ma_nhat_ki_thao_tac,
            nk.ma_thiet_bi,
            tb.ten_thiet_bi,
            tb.ma_phong_kho,
            nk.ma_nguoi_dung,
            nk.ma_lich_trinh,
            nk.ma_rule,
            nk.thoi_gian_ghi,
            nk.thong_so_goc,
            nk.thong_so_moi,
            nk.ma_thao_tac,
            nk.ket_qua_thao_tac
        FROM NhatKiThaoTac nk
        JOIN ThietBiIot tb ON tb.ma_thiet_bi = nk.ma_thiet_bi
        WHERE {where_clause}
        ORDER BY nk.thoi_gian_ghi DESC, nk.ma_nhat_ki_thao_tac DESC
        LIMIT :limit OFFSET :offset
    """
    rows = (
        await session.execute(
            text(data_sql).bindparams(bindparam("room_ids", expanding=True)),
            {**params, "room_ids": sorted(allowed_rooms)},
        )
    ).fetchall()

    items = []
    for r in rows:
        item = dict(r._mapping)
        item["actor_type"] = _infer_actor_type(
            item.get("ma_nguoi_dung"),
            item.get("ma_lich_trinh"),
            item.get("ma_rule"),
        )
        items.append(item)

    return {"items": items, "total": total, "limit": limit, "offset": offset}


@router.get("/alerts")
async def list_alert_history(
    ma_phong_kho: int | None = Query(default=None),
    ma_thiet_bi: int | None = Query(default=None),
    trang_thai: AlertStatus | None = Query(default=None),
    from_time: datetime | None = Query(default=None),
    to_time: datetime | None = Query(default=None),
    limit: int = Query(default=50, ge=1, le=200),
    offset: int = Query(default=0, ge=0),
    user: dict = Depends(get_current_user),
    session: AsyncSession = Depends(get_session),
):
    allowed_rooms = await get_room_ids(session, user)
    if not allowed_rooms:
        return {"items": [], "total": 0, "limit": limit, "offset": offset}

    conditions = ["tb.ma_phong_kho IN :room_ids"]
    params: dict[str, object] = {"limit": limit, "offset": offset}

    if ma_phong_kho is not None:
        if ma_phong_kho not in allowed_rooms:
            raise HTTPException(403, "Phòng kho nằm ngoài phạm vi quản lý")
        conditions.append("tb.ma_phong_kho = :ma_phong_kho")
        params["ma_phong_kho"] = ma_phong_kho

    if ma_thiet_bi is not None:
        conditions.append("nk.ma_thiet_bi = :ma_thiet_bi")
        params["ma_thiet_bi"] = ma_thiet_bi

    if trang_thai is not None:
        conditions.append("nk.trang_thai_xu_ly = :trang_thai")
        params["trang_thai"] = trang_thai

    if from_time is not None:
        conditions.append("nk.thoi_gian_phat >= :from_time")
        params["from_time"] = from_time.replace(tzinfo=None)

    if to_time is not None:
        conditions.append("nk.thoi_gian_phat <= :to_time")
        params["to_time"] = to_time.replace(tzinfo=None)

    where_clause = " AND ".join(conditions)

    count_sql = f"""
        SELECT COUNT(*) AS total
        FROM NhatKiCanhBao nk
        JOIN ThietBiIot tb ON tb.ma_thiet_bi = nk.ma_thiet_bi
        WHERE {where_clause}
    """
    total_row = (
        await session.execute(
            text(count_sql).bindparams(bindparam("room_ids", expanding=True)),
            {**params, "room_ids": sorted(allowed_rooms)},
        )
    ).first()
    total = int(total_row.total or 0) if total_row else 0

    data_sql = f"""
        SELECT
            nk.ma_nhat_ki_canh_bao,
            nk.ma_canh_bao,
            nk.ma_thiet_bi,
            tb.ten_thiet_bi,
            tb.ma_phong_kho,
            nk.ma_nguoi_dung,
            nk.ma_rule,
            nk.thoi_gian_phat,
            nk.gia_tri_canh_bao,
            nk.trang_thai_xu_ly,
            nk.thoi_gian_xu_ly,
            nk.ghi_chu_xu_ly,
            nk.canh_bao_mo
        FROM NhatKiCanhBao nk
        JOIN ThietBiIot tb ON tb.ma_thiet_bi = nk.ma_thiet_bi
        WHERE {where_clause}
        ORDER BY nk.thoi_gian_phat DESC, nk.ma_nhat_ki_canh_bao DESC
        LIMIT :limit OFFSET :offset
    """
    rows = (
        await session.execute(
            text(data_sql).bindparams(bindparam("room_ids", expanding=True)),
            {**params, "room_ids": sorted(allowed_rooms)},
        )
    ).fetchall()

    return {
        "items": [dict(r._mapping) for r in rows],
        "total": total,
        "limit": limit,
        "offset": offset,
    }
