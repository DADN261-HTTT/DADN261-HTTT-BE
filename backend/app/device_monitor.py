"""Tác vụ nền kiểm tra thiết bị mất tín hiệu (Nhiệm vụ 17.1)."""

from datetime import UTC, datetime, timedelta

from apscheduler.schedulers.asyncio import AsyncIOScheduler
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

from app.database import SessionLocal
from app.event_bus import event_bus
from app.alert_service import create_alert,DISCONNECT, escalate_overdue_alerts, notify_alerts
from app.configuration import config

DISCONNECT_RULE_CODE = "CANH_BAO_MAT_KET_NOI"
DEFAULT_TIMEOUT_SECONDS = 300
CHECK_INTERVAL_SECONDS = 60


async def get_timeout_seconds(session: AsyncSession) -> int:
    """Ngưỡng mất kết nối (giây) từ rule CANH_BAO_MAT_KET_NOI; dùng chung với device_status."""
    row = (
        await session.execute(
            text("SELECT gioi_han_tren FROM RuleEngine WHERE ma_xu_ly = :code LIMIT 1"),
            {"code": DISCONNECT_RULE_CODE},
        )
    ).first()
    if row and row.gioi_han_tren and row.gioi_han_tren > 0:
        return int(row.gioi_han_tren)
    return DEFAULT_TIMEOUT_SECONDS


async def check_disconnected_devices() -> None:
    """Chuyển thiết bị HOAT_DONG quá ngưỡng sang MAT_KET_NOI, tạo cảnh báo loại 3 và phát sự kiện."""
    now_utc = datetime.now(UTC).replace(tzinfo=None, microsecond=0)
    events_to_publish: list[dict] = []
    alerts_to_publish: list[dict] = []

    async with SessionLocal() as session, session.begin():
        timeout_seconds = await get_timeout_seconds(session)
        cutoff = now_utc - timedelta(seconds=timeout_seconds)

        # Chỉ xét thiết bị đang HOAT_DONG và đã từng gửi dữ liệu (IS NOT NULL)
        stale_devices = (
            (
                await session.execute(
                    text("""
                    SELECT tb.ma_thiet_bi, tb.ma_phong_kho, tb.ten_thiet_bi, tb.thoi_gian_hoat_dong_lan_cuoi
                    FROM ThietBiIot tb
                    WHERE tb.trang_thai_hoat_dong = 'HOAT_DONG'
                      AND tb.thoi_gian_hoat_dong_lan_cuoi IS NOT NULL
                      AND tb.thoi_gian_hoat_dong_lan_cuoi < :cutoff
                """),
                    {"cutoff": cutoff},
                )
            )
            .mappings()
            .all()
        )

        for dev in stale_devices:
            dev_id = dev["ma_thiet_bi"]

            await session.execute(
                text("""
                    UPDATE ThietBiIot
                    SET trang_thai_hoat_dong = 'MAT_KET_NOI'
                    WHERE ma_thiet_bi = :id AND trang_thai_hoat_dong = 'HOAT_DONG'
                """),
                {"id": dev_id},
            )

            # create_alert tự bỏ qua nếu thiết bị đã có cảnh báo mất kết nối đang mở
            alert = await create_alert(session, dev_id, DISCONNECT, now_utc)
            if alert:
                alerts_to_publish.append(alert)

            events_to_publish.append(
                {
                    "ma_thiet_bi": dev_id,
                    "ma_phong_kho": dev["ma_phong_kho"],
                    "ten_thiet_bi": dev["ten_thiet_bi"],
                    "trang_thai_hoat_dong": "MAT_KET_NOI",
                    "thoi_gian_cap_nhat": now_utc.replace(tzinfo=UTC).isoformat(),
                }
            )

    for payload in events_to_publish:
        await event_bus.publish("device.status_changed", payload)
    await notify_alerts(created=alerts_to_publish)

async def check_overdue_alerts() -> None:
    """UC08-A3: cảnh báo chưa xử lý quá ALERT_ESCALATE_MINUTES phút chuyển DA_LEO_THANG, phát alert.escalated."""
    if config.alert_escalate_minutes <= 0:
        return
    now_utc = datetime.now(UTC).replace(tzinfo=None, microsecond=0)
    async with SessionLocal() as session, session.begin():
        escalated = await escalate_overdue_alerts(session, now_utc, config.alert_escalate_minutes)
    await notify_alerts(escalated=escalated)

class DeviceMonitor:
    def __init__(self) -> None:
        self._scheduler = AsyncIOScheduler(timezone="UTC")

    def start(self) -> None:
        if not self._scheduler.running:
            self._scheduler.add_job(
                check_overdue_alerts,
                trigger="interval",
                seconds=CHECK_INTERVAL_SECONDS,
                id="check_overdue_alerts",
                replace_existing=True,
                max_instances=1,
            )

            self._scheduler.add_job(
                check_disconnected_devices,
                trigger="interval",
                seconds=CHECK_INTERVAL_SECONDS,
                id="check_disconnected_devices",
                replace_existing=True,
                max_instances=1,
            )
            self._scheduler.start()

    def stop(self) -> None:
        if self._scheduler.running:
            self._scheduler.shutdown(wait=False)


device_monitor = DeviceMonitor()
