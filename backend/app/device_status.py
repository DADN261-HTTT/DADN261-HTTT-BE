"""Cập nhật trạng thái thiết bị, dùng chung cho dữ liệu đo, feed trang-thai (14.3) và feed phan-hoi (10)."""

from datetime import UTC, datetime, timedelta
from typing import Any

from sqlalchemy import bindparam, text
from sqlalchemy.ext.asyncio import AsyncSession

from app.alert_service import DISCONNECT, NO_RESPONSE, close_system_alerts
from app.database import SessionLocal
from app.device_monitor import get_timeout_seconds
from app.event_bus import event_bus

Event = tuple[str, dict[str, Any]]  # (tên sự kiện, dữ liệu) để phát sau khi commit


async def publish_events(events: list[Event]) -> None:
    for name, payload in events:
        await event_bus.publish(name, payload)


async def mark_devices_alive(session: AsyncSession, device_ids: list[int], seen_at: datetime) -> list[Event]:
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
    resolved = await close_system_alerts(
        session, revived_ids, DISCONNECT, "Thiết bị đã gửi dữ liệu trở lại", now_utc
    )
    events: list[Event] = [
        (
            "device.status_changed",
            {
                "ma_thiet_bi": row["ma_thiet_bi"],
                "ma_phong_kho": row["ma_phong_kho"],
                "ten_thiet_bi": row["ten_thiet_bi"],
                "trang_thai_hoat_dong": "HOAT_DONG",
                "thoi_gian_cap_nhat": now_utc.replace(tzinfo=UTC).isoformat(),
            },
        )
        for row in revived
    ]
    return events + [("alert.resolved", payload) for payload in resolved]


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
        old_battery = dict(
            (
                await session.execute(
                    text("""
                        SELECT ma_thiet_bi, dung_luong_pin FROM ThietBiIot
                        WHERE dia_chi_mac = :mac AND trang_thai_hoat_dong <> 'NGUNG_SU_DUNG'
                    """),
                    {"mac": mac},
                )
            ).all()
        )
        device_ids = list(old_battery)
        if device_ids:
            await session.execute(
                text("UPDATE ThietBiIot SET dung_luong_pin = :battery WHERE ma_thiet_bi IN :ids").bindparams(
                    bindparam("ids", expanding=True)
                ),
                {"battery": battery, "ids": device_ids},
            )
        events = await mark_devices_alive(session, device_ids, seen_at)

    await publish_events(events)
    # Pin đổi: rule pin yếu (nhiệm vụ 11) so pin cũ với pin mới để chỉ cảnh báo khi vừa xuống dưới ngưỡng
    for device_id, old in old_battery.items():
        if old != battery:
            await event_bus.publish(
                "device.battery_changed",
                {
                    "ma_thiet_bi": device_id,
                    "pin_cu": old,
                    "pin_moi": battery,
                    "thoi_gian_cap_nhat": seen_at.replace(tzinfo=UTC).isoformat(),
                },
            )
    return len(device_ids)


def control_number(value: float | None) -> int | float | None:
    """1.0 -> 1 cho gọn JSON; giá trị không nguyên (sau này: quạt 0-100) giữ nguyên."""
    if value is None:
        return None
    return int(value) if float(value).is_integer() else value


async def save_control_value(feed_key: str, value: str, seen_at: datetime) -> bool:
    """Ghi giá trị điều khiển đã được bo mạch xác nhận (tin phan-hoi THANH_CONG, nhiệm vụ 10)
    thành một dòng BangGhiDuLieu của thiết bị điều khiển, chỉ khi khác giá trị mới nhất.
    Tin phan-hoi cũng là tín hiệu còn sống và đóng cảnh báo "Không phản hồi lệnh" đang mở.
    Trả False nếu feed không thuộc thiết bị điều khiển nào đang dùng hoặc giá trị không phải số."""
    try:
        number = float(value)
    except ValueError:
        print(f"Bỏ qua giá trị điều khiển không phải số: {feed_key}={value!r}")
        return False
    now_utc = datetime.now(UTC).replace(tzinfo=None, microsecond=0)
    async with SessionLocal() as session, session.begin():
        row = (
            await session.execute(
                text("""
                    SELECT tb.ma_thiet_bi, tb.ma_phong_kho,
                           (SELECT bg.gia_tri_thong_so FROM BangGhiDuLieu bg
                            WHERE bg.ma_thiet_bi = tb.ma_thiet_bi
                            ORDER BY bg.thoi_gian_ghi DESC LIMIT 1) AS gia_tri_hien_tai
                    FROM ThietBiIot tb
                    JOIN PhanLoaiThietBi pl ON pl.ma_phan_loai_thiet_bi = tb.ma_phan_loai
                    WHERE tb.feed_key = :feed_key AND pl.don_vi_do IS NULL
                      AND tb.trang_thai_hoat_dong <> 'NGUNG_SU_DUNG'
                """),
                {"feed_key": feed_key},
            )
        ).first()
        if row is None:
            return False
        events: list[Event] = []
        if row.gia_tri_hien_tai != number:
            # Hai phản hồi trong cùng một giây: UNIQUE(ma_thiet_bi, thoi_gian_ghi) (V4) -> giữ giá trị sau
            await session.execute(
                text("""
                    INSERT INTO BangGhiDuLieu (ma_thiet_bi, thoi_gian_ghi, gia_tri_thong_so)
                    VALUES (:id, :seen_at, :value) AS moi
                    ON DUPLICATE KEY UPDATE gia_tri_thong_so = moi.gia_tri_thong_so
                """),
                {"id": row.ma_thiet_bi, "seen_at": seen_at, "value": number},
            )
            events.append(
                (
                    "device.state_changed",
                    {
                        "ma_thiet_bi": row.ma_thiet_bi,
                        "ma_phong_kho": row.ma_phong_kho,
                        "gia_tri_dieu_khien": control_number(number),
                        "thoi_gian_cap_nhat": seen_at.replace(tzinfo=UTC).isoformat(),
                    },
                )
            )
        events += await mark_devices_alive(session, [row.ma_thiet_bi], seen_at)
        resolved = await close_system_alerts(
            session, [row.ma_thiet_bi], NO_RESPONSE, "Thiết bị đã phản hồi lệnh", now_utc
        )
        events += [("alert.resolved", payload) for payload in resolved]

    await publish_events(events)
    return True
