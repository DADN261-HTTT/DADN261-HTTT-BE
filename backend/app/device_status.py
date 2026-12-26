"""Cập nhật trạng thái hoạt động của thiết bị, dùng chung cho dữ liệu đo và feed trang-thai (Nhiệm vụ 14.3)."""

from datetime import UTC, datetime, timedelta
from typing import Any

from sqlalchemy import bindparam, text
from sqlalchemy.ext.asyncio import AsyncSession

from app.database import SessionLocal
from app.device_monitor import get_timeout_seconds
from app.event_bus import event_bus


async def mark_devices_alive(
    session: AsyncSession, device_ids: list[int], seen_at: datetime
) -> list[dict[str, Any]]:
    """Kiểm tra trạng thái hoạt động của thiết bị theo bản ghi tại thời điểm seen_at (UTC, không kèm múi giờ).
    cập nhật thoi_gian_hoat_dong_lan_cuoi
    Chỉ khi seen_at mới hơn thời điểm hiện tại (không phải bản ghi bù) mới đưa thiết bị MAT_KET_NOI về HOAT_DONG và đóng cảnh báo Mất kết nối
    Trả về dữ liệu sự kiện device.status_changed; người gọi phát sau khi giao dịch đã commit.
    """
    if not device_ids:
        return []
    rows = (
        (
            await session.execute(
                text("""
                SELECT ma_thiet_bi, ma_phong_kho, ten_thiet_bi, trang_thai_hoat_dong
                FROM ThietBiIot
                WHERE ma_thiet_bi IN :ids AND trang_thai_hoat_dong <> 'NGUNG_SU_DUNG'
            """).bindparams(bindparam("ids", expanding=True)),
                {"ids": device_ids},
            )
        )
        .mappings()
        .all()
    )
    active_ids = [row["ma_thiet_bi"] for row in rows]
    if not active_ids:
        return []

    await session.execute(
        text("""
            UPDATE ThietBiIot
            SET thoi_gian_hoat_dong_lan_cuoi = GREATEST(COALESCE(thoi_gian_hoat_dong_lan_cuoi, :t), :t)
            WHERE ma_thiet_bi IN :ids
        """).bindparams(bindparam("ids", expanding=True)),
        {"t": seen_at, "ids": active_ids},
    )

    now_utc = datetime.now(UTC).replace(tzinfo=None, microsecond=0)
    if seen_at < now_utc - timedelta(seconds=await get_timeout_seconds(session)):
        return []  # điểm cũ: chỉ cập nhật dữ liệu bù và thời gian gửi cũ, không cập nhật trạng thái

    revived = [row for row in rows if row["trang_thai_hoat_dong"] == "MAT_KET_NOI"]
    if not revived:
        return []
    revived_ids = [row["ma_thiet_bi"] for row in revived]
    await session.execute(
        text("UPDATE ThietBiIot SET trang_thai_hoat_dong = 'HOAT_DONG' WHERE ma_thiet_bi IN :ids").bindparams(
            bindparam("ids", expanding=True)
        ),
        {"ids": revived_ids},
    )
    # Hệ thống tự đóng cảnh báo mất kết nối (không có rule, không có người xử lý), hợp lệ từ migration V6
    await session.execute(
        text("""
            UPDATE NhatKiCanhBao
            SET trang_thai_xu_ly = 'DA_XU_LY',
                thoi_gian_xu_ly = GREATEST(:now, thoi_gian_phat),
                ghi_chu_xu_ly = 'Thiết bị đã gửi dữ liệu trở lại'
            WHERE ma_thiet_bi IN :ids
              AND ma_canh_bao = 3
              AND ma_rule IS NULL
              AND trang_thai_xu_ly <> 'DA_XU_LY'
        """).bindparams(bindparam("ids", expanding=True)),
        {"now": now_utc, "ids": revived_ids},
    )
    return [
        {
            "ma_thiet_bi": row["ma_thiet_bi"],
            "ma_phong_kho": row["ma_phong_kho"],
            "ten_thiet_bi": row["ten_thiet_bi"],
            "trang_thai_hoat_dong": "HOAT_DONG",
            "thoi_gian_cap_nhat": now_utc.replace(tzinfo=UTC).isoformat(),
        }
        for row in revived
    ]


async def save_board_status(raw_value: Any, seen_at: datetime) -> int:
    """Ghi nhận feed trang-thai dạng "MAC|pin|RSSI|thời gian chạy" cho từng board (đại diện cho nhiều thiết bị - tại thời điểm hiện tại)
    Cập nhật dung_luong_pin và thời gian hoạt động của mọi thiết bị cùng MAC (cảm biến lẫn thiết bị điều khiển trên cùng bo mạch).
    Trả về số thiết bị được cập nhật. Tin sai định dạng ném ValueError.
    """
    parts = str(raw_value).split("|")
    if len(parts) < 2:
        raise ValueError(f"expected MAC|pin|RSSI|uptime, got {raw_value!r}")
    mac = parts[0].strip().upper().replace("-", ":")
    battery = int(float(parts[1]))
    if not 0 <= battery <= 100:
        raise ValueError(f"battery out of range: {battery}")

    async with SessionLocal() as session, session.begin():
        device_ids = list(
            (
                await session.execute(
                    text("""
                        SELECT ma_thiet_bi FROM ThietBiIot
                        WHERE dia_chi_mac = :mac AND trang_thai_hoat_dong <> 'NGUNG_SU_DUNG'
                    """),
                    {"mac": mac},
                )
            )
            .scalars()
            .all()
        )
        if device_ids:
            await session.execute(
                text("UPDATE ThietBiIot SET dung_luong_pin = :battery WHERE ma_thiet_bi IN :ids").bindparams(
                    bindparam("ids", expanding=True)
                ),
                {"battery": battery, "ids": device_ids},
            )
        status_events = await mark_devices_alive(session, device_ids, seen_at)

    for payload in status_events:
        await event_bus.publish("device.status_changed", payload)
    return len(device_ids)
