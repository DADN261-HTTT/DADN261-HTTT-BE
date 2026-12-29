"""Quản lý và xử lý cảnh báo (nhiệm vụ 18, UC08, UC06); danh sách cũng là nhật kí cảnh báo (nhiệm vụ 20).
- Trạng thái chỉ đi tới; người xử lý chỉ ghi khi chuyển DA_XU_LY (trigger V2 tự đóng cảnh báo khi gán người).
- Leo thang tự động sau ALERT_ESCALATE_MINUTES phút chưa xử lý: device_monitor (UC08-A3).
"""

from datetime import UTC, datetime
from typing import Any, Literal

from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel, ConfigDict, Field, model_validator
from sqlalchemy import bindparam, text
from sqlalchemy.ext.asyncio import AsyncSession

from app.alert_service import ALERT_SELECT, alert_json, load_alerts, notify_alerts
from app.audit_logs import (
    OPERATION_SELECT,
    check_room_and_device,
    check_user_in_scope,
    operation_json,
    to_utc,
)
from app.auth import can_control_devices, get_current_user, get_room_ids
from app.database import get_session

router = APIRouter(prefix="/api/alerts", tags=["Alerts"])

AlertStatus = Literal["CHUA_XU_LY", "DA_LEO_THANG", "DA_XU_LY"]


class AlertAction(BaseModel):
    model_config = ConfigDict(extra="forbid")

    trang_thai_xu_ly: Literal["DA_LEO_THANG", "DA_XU_LY"]
    ghi_chu_xu_ly: str | None = Field(default=None, max_length=1000)

    @model_validator(mode="after")
    def require_note_when_resolving(self):
        if self.ghi_chu_xu_ly is not None:
            self.ghi_chu_xu_ly = self.ghi_chu_xu_ly.strip() or None
        if self.trang_thai_xu_ly == "DA_XU_LY" and not self.ghi_chu_xu_ly:
            raise ValueError("ghi_chu_xu_ly is required when resolving an alert")
        return self


async def _get_alert_in_scope(session: AsyncSession, user: dict, alert_id: int, lock: bool = False):
    row = (
        await session.execute(
            text(f"""
                SELECT nk.ma_nhat_ki_canh_bao, nk.ma_thiet_bi, nk.ma_rule, nk.ma_canh_bao, nk.thoi_gian_phat,
                       nk.thoi_gian_xu_ly, nk.trang_thai_xu_ly, tb.ma_phong_kho
                FROM NhatKiCanhBao nk JOIN ThietBiIot tb ON tb.ma_thiet_bi = nk.ma_thiet_bi
                WHERE nk.ma_nhat_ki_canh_bao = :id
                {"FOR UPDATE OF nk" if lock else ""}
            """),
            {"id": alert_id},
        )
    ).first()
    if row is None or row.ma_phong_kho not in await get_room_ids(session, user):
        raise HTTPException(404, "Alert not found")
    return row


@router.get("")
async def list_alerts(
    trang_thai: AlertStatus | None = Query(default=None),
    chi_dang_mo: bool = Query(default=False, description="Chỉ cảnh báo chưa xử lý xong"),
    ma_phong_kho: int | None = Query(default=None),
    ma_thiet_bi: int | None = Query(default=None),
    ma_canh_bao: int | None = Query(default=None, description="1-5, xem PhanLoaiCanhBao"),
    ma_nguoi_xu_ly: int | None = Query(default=None, description="Chính mình hoặc cấp dưới"),
    start: datetime | None = Query(default=None),
    end: datetime | None = Query(default=None),
    limit: int = Query(default=50, ge=1, le=200),
    offset: int = Query(default=0, ge=0),
    user: dict = Depends(get_current_user),
    session: AsyncSession = Depends(get_session),
):
    """Danh sách cảnh báo (nhật kí cảnh báo), mới nhất trước; lọc theo thời gian phát."""
    rooms = await get_room_ids(session, user)
    await check_room_and_device(session, rooms, ma_phong_kho, ma_thiet_bi)
    if ma_nguoi_xu_ly is not None:
        await check_user_in_scope(session, user, ma_nguoi_xu_ly)
    if start and end and start > end:
        raise HTTPException(400, "start must be before end")
    if not rooms:
        return {"items": [], "total": 0, "limit": limit, "offset": offset}

    where = ["tb.ma_phong_kho IN :rooms"]
    params: dict[str, Any] = {"rooms": rooms, "limit": limit, "offset": offset}
    filters = {
        "nk.trang_thai_xu_ly = :status": ("status", trang_thai),
        "tb.ma_phong_kho = :room_id": ("room_id", ma_phong_kho),
        "nk.ma_thiet_bi = :device_id": ("device_id", ma_thiet_bi),
        "nk.ma_canh_bao = :alert_type": ("alert_type", ma_canh_bao),
        "nk.ma_nguoi_dung = :handler_id": ("handler_id", ma_nguoi_xu_ly),
        "nk.thoi_gian_phat >= :start": ("start", start and to_utc(start)),
        "nk.thoi_gian_phat <= :end": ("end", end and to_utc(end)),
    }
    for condition, (name, value) in filters.items():
        if value is not None:
            where.append(condition)
            params[name] = value
    if chi_dang_mo:
        where.append("nk.trang_thai_xu_ly <> 'DA_XU_LY'")
    where_sql = " AND ".join(where)  # chỉ ghép các đoạn SQL cố định ở trên

    total = (
        await session.execute(
            text(f"""
                SELECT COUNT(*) FROM NhatKiCanhBao nk
                JOIN ThietBiIot tb ON tb.ma_thiet_bi = nk.ma_thiet_bi
                WHERE {where_sql}
            """).bindparams(bindparam("rooms", expanding=True)),
            params,
        )
    ).scalar()
    rows = (
        await session.execute(
            text(f"""
                {ALERT_SELECT}
                WHERE {where_sql}
                ORDER BY nk.thoi_gian_phat DESC, nk.ma_nhat_ki_canh_bao DESC
                LIMIT :limit OFFSET :offset
            """).bindparams(bindparam("rooms", expanding=True)),
            params,
        )
    ).all()
    return {"items": [alert_json(row) for row in rows], "total": total, "limit": limit, "offset": offset}


@router.get("/{alert_id}")
async def get_alert(
    alert_id: int, user: dict = Depends(get_current_user), session: AsyncSession = Depends(get_session)
):
    """Chi tiết cảnh báo kèm lệnh liên quan (UC08-A2):
    - cảnh báo theo rule: lệnh do các rule gắn với thiết bị phát cảnh báo gửi tới thiết bị cùng phòng,
      từ lúc phát (trừ 1 phút, rule có thể gửi lệnh trước khi ghi cảnh báo) đến lúc xử lý;
    - cảnh báo không phản hồi (loại 4): lệnh hết thời gian chờ đã gây ra cảnh báo."""
    row = await _get_alert_in_scope(session, user, alert_id)
    if row.ma_rule is not None:
        condition = """tt.ma_rule IN (SELECT ma_rule FROM ThietLapRule WHERE ma_thiet_bi = :device_id)
                       AND tb.ma_phong_kho = :room_id
                       AND tt.thoi_gian_ghi >= :from_time - INTERVAL 1 MINUTE
                       AND (:to_time IS NULL OR tt.thoi_gian_ghi <= :to_time)"""
        order_limit = "ORDER BY tt.thoi_gian_ghi DESC, tt.ma_nhat_ki_thao_tac DESC LIMIT 20"
    elif row.ma_canh_bao == 4:
        condition = """tt.ma_thiet_bi = :device_id AND tt.ket_qua_thao_tac = 'HET_THOI_GIAN'
                       AND tt.thoi_gian_ghi <= :from_time"""
        order_limit = "ORDER BY tt.thoi_gian_ghi DESC, tt.ma_nhat_ki_thao_tac DESC LIMIT 1"
    else:
        condition = None
    commands = []
    if condition:
        commands = (
            await session.execute(
                text(f"{OPERATION_SELECT} WHERE {condition} {order_limit}"),
                {
                    "room_id": row.ma_phong_kho,
                    "device_id": row.ma_thiet_bi,
                    "from_time": row.thoi_gian_phat,
                    "to_time": row.thoi_gian_xu_ly,
                },
            )
        ).all()
    alert = (await load_alerts(session, [alert_id]))[0]
    return {**alert, "lenh_lien_quan": [operation_json(command) for command in commands]}


@router.patch("/{alert_id}")
async def update_alert(
    alert_id: int,
    body: AlertAction,
    user: dict = Depends(get_current_user),
    session: AsyncSession = Depends(get_session),
):
    """Leo thang hoặc xử lý cảnh báo; phát alert.escalated / alert.resolved."""
    row = await _get_alert_in_scope(session, user, alert_id, lock=True)
    if body.trang_thai_xu_ly == "DA_XU_LY" and "alert:manage" not in user["permissions"]:
        raise HTTPException(403, "Only managers or owners can resolve alerts")
    if not await can_control_devices(session, user):
        raise HTTPException(403, "Check in before handling alerts")
    if row.trang_thai_xu_ly == "DA_XU_LY":
        raise HTTPException(409, "Alert is already resolved")
    if body.trang_thai_xu_ly == "DA_LEO_THANG" and row.trang_thai_xu_ly == "DA_LEO_THANG":
        raise HTTPException(409, "Alert is already escalated")

    if body.trang_thai_xu_ly == "DA_LEO_THANG":
        sql = """UPDATE NhatKiCanhBao
                 SET trang_thai_xu_ly = 'DA_LEO_THANG', ghi_chu_xu_ly = COALESCE(:note, ghi_chu_xu_ly)
                 WHERE ma_nhat_ki_canh_bao = :id AND trang_thai_xu_ly = 'CHUA_XU_LY'"""
    else:
        sql = """UPDATE NhatKiCanhBao
                 SET ma_nguoi_dung = :user_id, trang_thai_xu_ly = 'DA_XU_LY',
                     thoi_gian_xu_ly = GREATEST(:now, thoi_gian_phat), ghi_chu_xu_ly = :note
                 WHERE ma_nhat_ki_canh_bao = :id AND trang_thai_xu_ly <> 'DA_XU_LY'"""
    await session.execute(
        text(sql),
        {
            "id": alert_id,
            "user_id": user["user_id"],
            "now": datetime.now(UTC).replace(tzinfo=None),
            "note": body.ghi_chu_xu_ly,
        },
    )
    await session.commit()

    alert = {**(await load_alerts(session, [alert_id]))[0], "tu_dong": False}
    if body.trang_thai_xu_ly == "DA_LEO_THANG":
        await notify_alerts(escalated=[alert])
    else:
        await notify_alerts(resolved=[alert])
    return alert
