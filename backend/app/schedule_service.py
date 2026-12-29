"""Dịch vụ & API lịch trình tự động kho lạnh (UC03)."""

from __future__ import annotations

import asyncio
import logging
from datetime import UTC, datetime
from typing import Any

from apscheduler.schedulers.asyncio import AsyncIOScheduler
from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy import bindparam, text
from sqlalchemy.ext.asyncio import AsyncSession

from app.auth import get_current_user
from app.database import SessionLocal, get_session
from app.event_bus import event_bus
from app.iot_gateway import iot_gateway

logger = logging.getLogger("dadn.schedule_service")
router = APIRouter(prefix="/api/schedules", tags=["Schedules"])

_scheduler: AsyncIOScheduler | None = None
_JOB_ID = "uc03_schedule_tick"


class ScheduleCreateRequest(BaseModel):
    ten_lich_trinh: str = Field(..., min_length=1, max_length=100)
    thong_tin_mo_ta: str | None = Field(default=None, max_length=255)
    thoi_gian_bat_dau: datetime
    thoi_gian_ket_thuc: datetime
    ma_xu_ly: str = Field(..., min_length=1, max_length=50)
    device_ids: list[int] = Field(..., min_length=1)


def _to_intervals(start_dt: datetime, end_dt: datetime) -> list[tuple[int, int]]:
    """Quy đổi khung giờ sang các đoạn [start_min, end_min) trong ngày (0..1440)."""
    s = start_dt.hour * 60 + start_dt.minute
    e = end_dt.hour * 60 + end_dt.minute
    if s == e:
        return [(0, 1440)]
    if e > s:
        return [(s, e)]
    # Vượt qua nửa đêm (VD: 22:00 -> 06:00)
    return [(s, 1440), (0, e)]


def _intervals_overlap(a: list[tuple[int, int]], b: list[tuple[int, int]]) -> bool:
    return any(s1 < e2 and s2 < e1 for s1, e1 in a for s2, e2 in b)


def _is_active_now(start_dt: datetime, end_dt: datetime, now_local: datetime) -> bool:
    now_min = now_local.hour * 60 + now_local.minute
    return any(s <= now_min < e for s, e in _to_intervals(start_dt, end_dt))


async def _resolve_action_type_id(session: AsyncSession) -> int | None:
    row = (
        await session.execute(
            text(
                "SELECT ma_phan_loai_thao_tac FROM PhanLoaiThaoTac ORDER BY ma_phan_loai_thao_tac ASC LIMIT 1"
            )
        )
    ).first()
    return int(row.ma_phan_loai_thao_tac) if row else None


async def _write_schedule_audit_log(
    session: AsyncSession,
    *,
    schedule_id: int,
    device_id: int,
    command: str,
    outcome: str,
    detail: str,
) -> None:
    action_type_id = await _resolve_action_type_id(session)
    if action_type_id is None:
        return
    # Thỏa NhatKiThaoTac_chk_tac_nhan: chỉ set ma_lich_trinh, để NULL người dùng & rule
    await session.execute(
        text(
            """
            INSERT INTO NhatKiThaoTac
                (
                    ma_thiet_bi,
                    ma_nguoi_dung,
                    ma_lich_trinh,
                    ma_rule,
                    thoi_gian_ghi,
                    thong_so_goc,
                    thong_so_moi,
                    ma_thao_tac,
                    ket_qua_thao_tac
                )
            VALUES
                (
                    :device_id,
                    NULL,
                    :schedule_id,
                    NULL,
                    :recorded_at,
                    :old_val,
                    :new_val,
                    :action_type_id,
                    :result_status
                )
            """
        ),
        {
            "device_id": device_id,
            "schedule_id": schedule_id,
            "recorded_at": datetime.now(UTC).replace(tzinfo=None),
            "old_val": detail[:50],
            "new_val": command[:50],
            "action_type_id": action_type_id,
            "result_status": outcome,
        },
    )


async def _check_overlap(
    session: AsyncSession,
    device_ids: list[int],
    start_dt: datetime,
    end_dt: datetime,
    exclude_schedule_id: int | None = None,
) -> list[int]:
    unique_ids = sorted({int(x) for x in device_ids})
    if not unique_ids:
        return []

    sql = """
        SELECT DISTINCT tl.ma_thiet_bi, lt.ma_lich_trinh, lt.thoi_gian_bat_dau, lt.thoi_gian_ket_thuc
        FROM ThietLapLich tl
        JOIN LichTrinhTuDong lt ON lt.ma_lich_trinh = tl.ma_lich_trinh
        WHERE tl.ma_thiet_bi IN :device_ids
    """
    params: dict[str, Any] = {"device_ids": unique_ids}
    if exclude_schedule_id is not None:
        sql += " AND lt.ma_lich_trinh <> :exclude_id"
        params["exclude_id"] = exclude_schedule_id

    stmt = text(sql).bindparams(bindparam("device_ids", expanding=True))
    rows = (await session.execute(stmt, params)).fetchall()

    new_iv = _to_intervals(start_dt, end_dt)
    conflicted: list[int] = []
    for r in rows:
        old_iv = _to_intervals(r.thoi_gian_bat_dau, r.thoi_gian_ket_thuc)
        if _intervals_overlap(new_iv, old_iv):
            conflicted.append(int(r.ma_thiet_bi))
    return sorted(set(conflicted))


@router.get("")
async def list_schedules(
    _user: dict = Depends(get_current_user),
    session: AsyncSession = Depends(get_session),
):
    rows = (
        await session.execute(
            text(
                """
                SELECT
                    lt.ma_lich_trinh,
                    lt.ten_lich_trinh,
                    lt.thong_tin_mo_ta,
                    lt.thoi_gian_bat_dau,
                    lt.thoi_gian_ket_thuc,
                    lt.ma_xu_ly,
                    GROUP_CONCAT(tl.ma_thiet_bi ORDER BY tl.ma_thiet_bi) AS device_ids
                FROM LichTrinhTuDong lt
                LEFT JOIN ThietLapLich tl ON tl.ma_lich_trinh = lt.ma_lich_trinh
                GROUP BY lt.ma_lich_trinh
                ORDER BY lt.ma_lich_trinh
                """
            )
        )
    ).fetchall()
    return [
        {
            "ma_lich_trinh": r.ma_lich_trinh,
            "ten_lich_trinh": r.ten_lich_trinh,
            "thong_tin_mo_ta": r.thong_tin_mo_ta,
            "thoi_gian_bat_dau": r.thoi_gian_bat_dau,
            "thoi_gian_ket_thuc": r.thoi_gian_ket_thuc,
            "ma_xu_ly": r.ma_xu_ly,
            "device_ids": [int(x) for x in str(r.device_ids).split(",")] if r.device_ids else [],
        }
        for r in rows
    ]


@router.post("", status_code=201)
async def create_schedule(
    payload: ScheduleCreateRequest,
    _user: dict = Depends(get_current_user),
    session: AsyncSession = Depends(get_session),
):
    conflicts = await _check_overlap(
        session,
        payload.device_ids,
        payload.thoi_gian_bat_dau,
        payload.thoi_gian_ket_thuc,
    )
    if conflicts:
        raise HTTPException(409, f"Trùng khung giờ lịch trên thiết bị: {conflicts}")

    res = await session.execute(
        text(
            """
            INSERT INTO LichTrinhTuDong
                (ten_lich_trinh, thong_tin_mo_ta, thoi_gian_bat_dau, thoi_gian_ket_thuc, ma_xu_ly)
            VALUES
                (:ten, :mo_ta, :bat_dau, :ket_thuc, :xu_ly)
            """
        ),
        {
            "ten": payload.ten_lich_trinh,
            "mo_ta": payload.thong_tin_mo_ta,
            "bat_dau": payload.thoi_gian_bat_dau.replace(tzinfo=None),
            "ket_thuc": payload.thoi_gian_ket_thuc.replace(tzinfo=None),
            "xu_ly": payload.ma_xu_ly,
        },
    )
    schedule_id = int(res.lastrowid)

    for dev_id in sorted(set(payload.device_ids)):
        await session.execute(
            text("INSERT INTO ThietLapLich (ma_thiet_bi, ma_lich_trinh) VALUES (:dev_id, :sched_id)"),
            {"dev_id": dev_id, "sched_id": schedule_id},
        )
    await session.commit()
    await reload_schedules()
    return {"ma_lich_trinh": schedule_id, "status": "created"}


async def execute_due_schedules(now_local: datetime | None = None) -> int:
    """Quét và phát lệnh cho các lịch đang nằm trong khung giờ hiệu lực."""
    ref_time = now_local or datetime.now()
    executed = 0

    async with SessionLocal() as session:
        rows = (
            await session.execute(
                text(
                    """
                    SELECT
                        lt.ma_lich_trinh,
                        lt.ma_xu_ly,
                        lt.thoi_gian_bat_dau,
                        lt.thoi_gian_ket_thuc,
                        tl.ma_thiet_bi,
                        tb.trang_thai_hoat_dong
                    FROM LichTrinhTuDong lt
                    JOIN ThietLapLich tl ON tl.ma_lich_trinh = lt.ma_lich_trinh
                    JOIN ThietBiIot tb ON tb.ma_thiet_bi = tl.ma_thiet_bi
                    """
                )
            )
        ).fetchall()

        for r in rows:
            if not _is_active_now(r.thoi_gian_bat_dau, r.thoi_gian_ket_thuc, ref_time):
                continue

            cmd = "TURN_OFF" if str(r.ma_xu_ly).startswith("TAT_") else "TURN_ON"
            status_val = str(r.trang_thai_hoat_dong).upper()
            if status_val in {"MAT_KET_NOI", "NGUNG_SU_DUNG"}:
                await _write_schedule_audit_log(
                    session,
                    schedule_id=int(r.ma_lich_trinh),
                    device_id=int(r.ma_thiet_bi),
                    command=cmd,
                    outcome="THAT_BAI",
                    detail=status_val,
                )
                continue

            publish_fn = getattr(iot_gateway, "publish_command", None)
            try:
                if callable(publish_fn):
                    await asyncio.wait_for(
                        publish_fn(device_id=int(r.ma_thiet_bi), command=cmd, value=None),
                        timeout=5.0,
                    )
                else:
                    await event_bus.publish(
                        "schedule.command",
                        {
                            "schedule_id": int(r.ma_lich_trinh),
                            "device_id": int(r.ma_thiet_bi),
                            "command": cmd,
                        },
                    )
                await _write_schedule_audit_log(
                    session,
                    schedule_id=int(r.ma_lich_trinh),
                    device_id=int(r.ma_thiet_bi),
                    command=cmd,
                    outcome="THANH_CONG",
                    detail="SCHEDULE_OK",
                )
                executed += 1
            except TimeoutError:
                await _write_schedule_audit_log(
                    session,
                    schedule_id=int(r.ma_lich_trinh),
                    device_id=int(r.ma_thiet_bi),
                    command=cmd,
                    outcome="HET_THOI_GIAN",
                    detail="TIMEOUT",
                )

        await session.commit()

    return executed


_schedule_task: asyncio.Task[None] | None = None


def _resolve_apscheduler(scheduler: Any) -> AsyncIOScheduler | None:
    if scheduler is None:
        return None
    if hasattr(scheduler, "get_job") and hasattr(scheduler, "add_job"):
        return scheduler
    for attr in ("scheduler", "_scheduler", "aps_scheduler"):
        inner = getattr(scheduler, attr, None)
        if inner is not None and hasattr(inner, "get_job") and hasattr(inner, "add_job"):
            return inner
    return None


async def _schedule_loop() -> None:
    while True:
        await asyncio.sleep(60)
        try:
            await execute_due_schedules()
        except Exception as exc:  # noqa: BLE001 - tránh làm chết vòng lặp nền
            logger.warning("Lỗi khi thực thi lịch trình tự động: %s", exc)


async def reload_schedules(scheduler: Any | None = None) -> None:
    """Đăng ký hoặc làm mới job quét lịch (tương thích APScheduler & TelemetryScheduler)."""
    global _scheduler, _schedule_task
    if scheduler is not None:
        _scheduler = scheduler

    aps = _resolve_apscheduler(_scheduler)
    if aps is not None:
        if aps.get_job(_JOB_ID):
            aps.reschedule_job(_JOB_ID, trigger="interval", minutes=1)
        else:
            aps.add_job(
                execute_due_schedules,
                trigger="interval",
                minutes=1,
                id=_JOB_ID,
                replace_existing=True,
            )
        logger.info("Đã đồng bộ lịch trình tự động với APScheduler (job=%s)", _JOB_ID)
        return

    if _schedule_task is None or _schedule_task.done():
        _schedule_task = asyncio.create_task(_schedule_loop(), name="uc03_schedule_loop")
        logger.info("TelemetryScheduler không phơi APScheduler; đã bật vòng lặp nền uc03_schedule_loop")


async def stop_schedule_loop() -> None:
    """Hủy vòng lặp nền dự phòng nếu đang chạy."""
    global _schedule_task
    task = _schedule_task
    _schedule_task = None
    if task is not None and not task.done():
        task.cancel()
        try:
            await task
        except asyncio.CancelledError:
            pass
        logger.info("Đã dừng vòng lặp nền uc03_schedule_loop")
