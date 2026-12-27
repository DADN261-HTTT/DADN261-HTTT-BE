"""Theo dõi heartbeat thiết bị, cập nhật trạng thái mất tín hiệu & sự kiện device.stale."""

from __future__ import annotations

import logging
from datetime import datetime, timezone

from fastapi import APIRouter, Depends
from sqlalchemy import bindparam, text
from sqlalchemy.ext.asyncio import AsyncSession

from app.auth import get_current_user
from app.database import SessionLocal, get_session
from app.event_bus import event_bus

logger = logging.getLogger("dadn.telemetry_health")
router = APIRouter(prefix="/api/telemetry", tags=["Telemetry Health"])

_subscriber_registered = False
_last_alert_at: dict[int, datetime] = {}
ALERT_COOLDOWN_SECONDS = 300


async def fetch_latest_heartbeats() -> list[tuple[int, str, datetime | None]]:
    """Lấy (ma_thiet_bi, feed_key, last_seen) từ MySQL theo schema ThietBiIot."""
    sql = text(
        """
        SELECT
            tb.ma_thiet_bi,
            COALESCE(NULLIF(tb.feed_key, ''), tb.ten_thiet_bi, CAST(tb.ma_thiet_bi AS CHAR)) AS feed_key,
            COALESCE(MAX(bg.thoi_gian_ghi), tb.thoi_gian_hoat_dong_lan_cuoi) AS last_seen
        FROM ThietBiIot tb
        LEFT JOIN BangGhiDuLieu bg ON bg.ma_thiet_bi = tb.ma_thiet_bi
        WHERE tb.trang_thai_hoat_dong <> 'NGUNG_SU_DUNG'
        GROUP BY
            tb.ma_thiet_bi,
            tb.feed_key,
            tb.ten_thiet_bi,
            tb.thoi_gian_hoat_dong_lan_cuoi
        """
    )
    try:
        async with SessionLocal() as session:
            result = await session.execute(sql)
            return [
                (int(row.ma_thiet_bi), str(row.feed_key), row.last_seen)
                for row in result.fetchall()
            ]
    except Exception as exc:  # noqa: BLE001 - không làm sập vòng lặp scheduler
        logger.warning("Không đọc được heartbeat từ MySQL (bỏ qua nhịp này): %s", exc)
        return []


async def mark_devices_offline(device_ids: list[int]) -> int:
    """Đánh dấu MAT_KET_NOI cho các thiết bị đang HOAT_DONG nhưng đã quá hạn heartbeat."""
    unique_ids = sorted({int(x) for x in device_ids})
    if not unique_ids:
        return 0
    stmt = text(
        """
        UPDATE ThietBiIot
        SET trang_thai_hoat_dong = 'MAT_KET_NOI'
        WHERE ma_thiet_bi IN :device_ids
          AND trang_thai_hoat_dong = 'HOAT_DONG'
        """
    ).bindparams(bindparam("device_ids", expanding=True))
    async with SessionLocal() as session:
        res = await session.execute(stmt, {"device_ids": unique_ids})
        await session.commit()
        return int(res.rowcount or 0)


async def recover_active_devices(stale_after_seconds: int = 120) -> int:
    """Khôi phục MAT_KET_NOI -> HOAT_DONG nếu thiết bị có dữ liệu mới trong ngưỡng."""
    stmt = text(
        """
        UPDATE ThietBiIot tb
        SET tb.trang_thai_hoat_dong = 'HOAT_DONG'
        WHERE tb.trang_thai_hoat_dong = 'MAT_KET_NOI'
          AND COALESCE(
              (SELECT MAX(bg.thoi_gian_ghi) FROM BangGhiDuLieu bg WHERE bg.ma_thiet_bi = tb.ma_thiet_bi),
              tb.thoi_gian_hoat_dong_lan_cuoi
          ) >= DATE_SUB(UTC_TIMESTAMP(3), INTERVAL :sec SECOND)
        """
    )
    async with SessionLocal() as session:
        res = await session.execute(stmt, {"sec": int(stale_after_seconds)})
        await session.commit()
        return int(res.rowcount or 0)


def should_emit_stale_alert(device_id: int, now_utc: datetime | None = None) -> bool:
    now = now_utc or datetime.now(timezone.utc)
    prev = _last_alert_at.get(device_id)
    if prev is not None and (now - prev).total_seconds() < ALERT_COOLDOWN_SECONDS:
        return False
    _last_alert_at[device_id] = now
    return True


async def _handle_device_stale(payload: dict) -> None:
    device_id = payload.get("device_id")
    logger.warning(
        "[ALERT device.stale] device_id=%s feed=%s last_seen=%s detected_at=%s",
        device_id,
        payload.get("feed_key"),
        payload.get("last_seen"),
        payload.get("detected_at"),
    )
    if device_id is None:
        return
    try:
        dev_id = int(device_id)
        if should_emit_stale_alert(dev_id):
            await mark_devices_offline([dev_id])
    except Exception as exc:  # noqa: BLE001 - không làm sập subscriber
        logger.warning("Không cập nhật được trạng thái MAT_KET_NOI cho device=%s: %s", device_id, exc)


def register_telemetry_subscribers() -> None:
    global _subscriber_registered
    if _subscriber_registered:
        return
    event_bus.subscribe("device.stale", _handle_device_stale)
    _subscriber_registered = True


@router.get("/stale")
async def list_stale_devices(
    _user: dict = Depends(get_current_user),
    session: AsyncSession = Depends(get_session),
):
    rows = (
        await session.execute(
            text(
                """
                SELECT
                    tb.ma_thiet_bi,
                    tb.ten_thiet_bi,
                    tb.feed_key,
                    tb.ma_phong_kho,
                    tb.trang_thai_hoat_dong,
                    COALESCE(MAX(bg.thoi_gian_ghi), tb.thoi_gian_hoat_dong_lan_cuoi) AS last_seen
                FROM ThietBiIot tb
                LEFT JOIN BangGhiDuLieu bg ON bg.ma_thiet_bi = tb.ma_thiet_bi
                WHERE tb.trang_thai_hoat_dong = 'MAT_KET_NOI'
                GROUP BY
                    tb.ma_thiet_bi,
                    tb.ten_thiet_bi,
                    tb.feed_key,
                    tb.ma_phong_kho,
                    tb.trang_thai_hoat_dong,
                    tb.thoi_gian_hoat_dong_lan_cuoi
                ORDER BY tb.ma_thiet_bi
                """
            )
        )
    ).fetchall()
    return [dict(r._mapping) for r in rows]