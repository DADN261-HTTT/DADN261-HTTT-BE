"""Quản lý kết nối WebSocket và đẩy dữ liệu cảm biến mới theo thời gian thực."""

from functools import partial

from fastapi import APIRouter, HTTPException, WebSocket, WebSocketDisconnect
from sqlalchemy import text

from app.auth import get_room_ids, load_user, resolve_user_id
from app.database import SessionLocal
from app.event_bus import event_bus

router = APIRouter(prefix="/api", tags=["Realtime"])


class RealtimeManager:
    def __init__(self) -> None:
        self._rooms: dict[WebSocket, int] = {}
        self._room_devices: dict[int, set[int]] = {}

    async def connect(self, ws: WebSocket, room_id: int, device_ids: set[int]) -> None:
        await ws.accept()
        self._rooms[ws] = room_id
        self._room_devices[room_id] = device_ids

    def disconnect(self, ws: WebSocket) -> None:
        room_id = self._rooms.pop(ws, None)
        if room_id is not None and room_id not in self._rooms.values():
            self._room_devices.pop(room_id, None)

    async def send_to_room(self, room_id: int, event_name: str, data: dict) -> None:
        for ws, ws_room_id in list(self._rooms.items()):
            if ws_room_id != room_id:
                continue
            try:
                await ws.send_json({"event": event_name, "data": data})
            except Exception:
                self.disconnect(ws)

    async def on_telemetry(self, data: dict) -> None:
        """telemetry.created: gửi tới phòng đang chứa thiết bị."""
        for room_id, device_ids in list(self._room_devices.items()):
            if data["ma_thiet_bi"] in device_ids:
                await self.send_to_room(room_id, "telemetry.created", data)

    async def on_device_status_changed(self, data: dict) -> None:
        """thiết bị báo trạng thái mới cho phòng chứa"""
        await self.send_to_room(data["ma_phong_kho"], "device.status_changed", data)

    async def on_room_event(self, event_name: str, data: dict) -> None:
        """Sự kiện có ma_phong_kho (lệnh, giá trị điều khiển, cảnh báo): gửi tới phòng đó."""
        await self.send_to_room(data["ma_phong_kho"], event_name, data)

    async def on_device_changed(self, event_name: str, data: dict) -> None:
        """device.created/activated/updated/deactivated: cập nhật danh sách thiết bị của phòng.
        Sự kiện được gửi tới phòng cũ và phòng mới để frontend tải lại danh sách thiết bị.
        """
        device_id, room_id = data["ma_thiet_bi"], data["ma_phong_kho"]
        for device_ids in self._room_devices.values():
            device_ids.discard(device_id)
        if data["trang_thai_hoat_dong"] != "NGUNG_SU_DUNG" and room_id in self._room_devices:
            self._room_devices[room_id].add(device_id)

        for target_room_id in {room_id, data.get("ma_phong_kho_cu", room_id)}:
            await self.send_to_room(target_room_id, event_name, data)


realtime_manager = RealtimeManager()
event_bus.subscribe("telemetry.created", realtime_manager.on_telemetry)
event_bus.subscribe("device.status_changed", realtime_manager.on_device_status_changed)
for _event_name in (
    "device.command_executed",
    "device.state_changed",
    "alert.created",
    "alert.resolved",
    "alert.escalated",
):
    event_bus.subscribe(_event_name, partial(realtime_manager.on_room_event, _event_name))
for _event_name in ("device.created", "device.activated", "device.updated", "device.deactivated"):
    event_bus.subscribe(_event_name, partial(realtime_manager.on_device_changed, _event_name))


@router.websocket("/ws/storage-rooms/{room_id}")
async def ws_storage_room(ws: WebSocket, room_id: int, token: str | None = None, user_id: int | None = None):
    """Trình duyệt không gắn được header cho WebSocket nên JWT đi qua ?token=.
    ?user_id= chỉ dùng được khi AUTH_VIA_HEADER=true (phát triển)."""
    async with SessionLocal() as session:
        try:
            user = await load_user(session, resolve_user_id(token, user_id))
        except HTTPException:
            await ws.close(code=1008)  # 1008 = vi phạm chính sách: từ chối kết nối
            return
        if room_id not in await get_room_ids(session, user):
            await ws.close(code=1008)
            return
        result = await session.execute(
            text("""
                SELECT ma_thiet_bi FROM ThietBiIot
                WHERE ma_phong_kho = :room_id AND trang_thai_hoat_dong <> 'NGUNG_SU_DUNG'
            """),
            {"room_id": room_id},
        )
        device_ids = set(result.scalars().all())

    await realtime_manager.connect(ws, room_id, device_ids)
    try:
        while True:
            await ws.receive_text()  # giữ kết nối; phát hiện khi trình duyệt đóng
    except WebSocketDisconnect:
        pass
    finally:
        realtime_manager.disconnect(ws)
