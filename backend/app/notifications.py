"""Thông báo trong ứng dụng theo người dùng (nhiệm vụ 18, UC08-A3; dùng chung cho tin nhắn, nhiệm vụ 21).

WebSocket phòng (realtime.py) chỉ tới người đang mở trang của phòng. Kênh này gắn với người dùng:
frontend mở một lần sau khi đăng nhập, nên quản lý, chủ doanh nghiệp nhận cảnh báo dù đang ở trang nào.
- alert.created / alert.escalated / alert.resolved: mọi người đang có quyền xem phòng của cảnh báo
  (chủ doanh nghiệp của nhà kho, quản lý phòng, nhân viên được phân công), tính lại từ CSDL ở mỗi sự kiện
  để đổi phân công hay khóa tài khoản có hiệu lực ngay.
- message.created: người nhận; message.confirmed: người gửi.
"""

from collections import defaultdict
from functools import partial

from fastapi import APIRouter, HTTPException, WebSocket, WebSocketDisconnect
from sqlalchemy import text

from app.auth import load_user, resolve_user_id
from app.database import SessionLocal
from app.event_bus import event_bus

router = APIRouter(prefix="/api", tags=["Realtime"])

# Những người xem được một phòng, cùng quy tắc với auth.get_room_ids; bỏ tài khoản bị khóa
ROOM_AUDIENCE_SQL = """
    SELECT nguoi.ma FROM (
        SELECT nk.ma_chu_doanh_nghiep AS ma
        FROM PhongKho pk JOIN NhaKho nk ON nk.ma_nha_kho = pk.ma_nha_kho
        WHERE pk.ma_phong_kho = :room_id
        UNION SELECT ma_nguoi_quan_ly FROM PhongKho WHERE ma_phong_kho = :room_id
        UNION SELECT ma_nhan_vien FROM NhanVienLamViec WHERE ma_phong_kho = :room_id
    ) nguoi
    JOIN NguoiDung nd ON nd.ma_nguoi_dung = nguoi.ma
    WHERE nd.trang_thai_tai_khoan <> 'BI_KHOA'
"""


class NotificationManager:
    def __init__(self) -> None:
        self._users: dict[int, set[WebSocket]] = defaultdict(set)  # một người có thể mở nhiều tab

    async def connect(self, ws: WebSocket, user_id: int) -> None:
        await ws.accept()
        self._users[user_id].add(ws)

    def disconnect(self, ws: WebSocket, user_id: int) -> None:
        sockets = self._users.get(user_id)
        if sockets is not None:
            sockets.discard(ws)
            if not sockets:
                del self._users[user_id]

    async def send_to_users(self, user_ids: set[int], event_name: str, data: dict) -> None:
        for user_id in user_ids:
            for ws in list(self._users.get(user_id, ())):
                try:
                    await ws.send_json({"event": event_name, "data": data})
                except Exception:  # noqa: BLE001 - trình duyệt đã đóng: bỏ kết nối, không làm hỏng EventBus
                    self.disconnect(ws, user_id)

    async def on_alert(self, event_name: str, data: dict) -> None:
        if not self._users:  # không ai mở kênh thì khỏi truy vấn CSDL
            return
        async with SessionLocal() as session:
            audience = set(
                (await session.execute(text(ROOM_AUDIENCE_SQL), {"room_id": data["ma_phong_kho"]}))
                .scalars()
                .all()
            )
        await self.send_to_users(audience & set(self._users), event_name, data)

    async def on_message(self, event_name: str, target_field: str, data: dict) -> None:
        await self.send_to_users({data[target_field]}, event_name, data)


notification_manager = NotificationManager()
for _event_name in ("alert.created", "alert.escalated", "alert.resolved"):
    event_bus.subscribe(_event_name, partial(notification_manager.on_alert, _event_name))
event_bus.subscribe(
    "message.created", partial(notification_manager.on_message, "message.created", "ma_nguoi_nhan")
)
event_bus.subscribe(
    "message.confirmed", partial(notification_manager.on_message, "message.confirmed", "ma_nguoi_gui")
)


@router.websocket("/ws/notifications")
async def ws_notifications(ws: WebSocket, token: str | None = None, user_id: int | None = None):
    """Kênh thông báo của người đang đăng nhập: ?token=<JWT> (?user_id= chỉ khi AUTH_VIA_HEADER=true)."""
    async with SessionLocal() as session:
        try:
            user = await load_user(session, resolve_user_id(token, user_id))
        except HTTPException:
            await ws.close(code=1008)  # 1008 = vi phạm chính sách: từ chối kết nối
            return

    await notification_manager.connect(ws, user["user_id"])
    try:
        while True:
            await ws.receive_text()  # giữ kết nối; phát hiện khi trình duyệt đóng
    except WebSocketDisconnect:
        pass
    finally:
        notification_manager.disconnect(ws, user["user_id"])
