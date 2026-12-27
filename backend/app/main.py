"""Điểm khởi động backend.

Chạy ở thư mục backend/:  uvicorn app.main:app --reload
Tài liệu API:             http://127.0.0.1:8000/docs
"""

from contextlib import asynccontextmanager
from datetime import datetime, timezone

from fastapi import Depends, FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

from app.configuration import config
from app.database import get_session
from app.device_monitor import device_monitor
from app import (
    auth,
    devices,
    device_management,
    device_control,
    realtime,
    schedule_service,
    storage_rooms,
    warehouses,
    telemetry_health,
    alerts,
    audit_logs,
    attendance,
    messages,
    users
)
from app.configuration import config
from app.database import get_session
from app.event_bus import event_bus
from app.iot_gateway import iot_gateway
from app.scheduler import TelemetryScheduler
from app.telemetry_health import fetch_latest_heartbeats, register_telemetry_subscribers


async def on_device_stale(device_id: int, feed_key: str, last_seen: datetime | None) -> None:
    await event_bus.publish(
        "device.stale",
        {
            "device_id": device_id,
            "feed_key": feed_key,
            "last_seen": last_seen.isoformat() if last_seen else None,
            "detected_at": datetime.now(timezone.utc).isoformat(),
        },
    )


telemetry_scheduler = TelemetryScheduler(
    fetch_latest_heartbeats=fetch_latest_heartbeats,
    on_device_stale=on_device_stale,
    stale_after_seconds=120,
    check_interval_seconds=30,
)


@asynccontextmanager
async def lifespan(_: FastAPI):
    register_telemetry_subscribers()
    
    await iot_gateway.start()  # bắt đầu nghe Adafruit IO khi backend khởi động
    await telemetry_scheduler.start()
    await device_monitor.start()
    await schedule_service.reload_schedules(telemetry_scheduler)
    try:
        yield
    finally:
        await schedule_service.stop_schedule_loop()
        telemetry_scheduler.shutdown()
        await device_monitor.stop()
        await iot_gateway.stop()  # dừng gọn khi tắt backend


app = FastAPI(title="DADN261 – Backend kho lạnh IoT", lifespan=lifespan)

app.add_middleware(
    CORSMiddleware,
    allow_origins=config.cors_origins.split(","),
    allow_methods=["*"],
    allow_headers=["*"],
)

# Gắn các nhóm API
app.include_router(auth.router)
app.include_router(storage_rooms.router)
app.include_router(realtime.router)
app.include_router(devices.router)
app.include_router(warehouses.router)
app.include_router(users.router)
app.include_router(messages.router)
app.include_router(device_management.router)
app.include_router(device_control.router)
app.include_router(schedule_service.router)
app.include_router(telemetry_health.router)
app.include_router(alerts.router)
app.include_router(audit_logs.router)
app.include_router(attendance.router)


@app.get("/api/health", tags=["System"])
async def suc_khoe(session: AsyncSession = Depends(get_session)):
    """Kiểm tra backend còn chạy và kết nối được CSDL."""
    try:
        await session.execute(text("SELECT 1"))
    except Exception as error:
        print("Lỗi kết nối CSDL:", error)
        raise HTTPException(503, "Không kết nối được CSDL") from error
    return {"trang_thai": "ok"}