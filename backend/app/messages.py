"""Tin nhắn nội bộ: gửi, nhận, xác nhận và đính kèm cảnh báo (Nhiệm vụ 21).

Phạm vi (Nhiệm vụ 12):
- Chỉ nhắn được cho người cùng tổ chức (get_contact_ids). Người ngoài tổ chức trả 404,
  không cho biết tài khoản có tồn tại hay bị khóa.
- Cảnh báo đính kèm phải thuộc phòng trong phạm vi của cả người gửi lẫn người nhận,
  để người nhận mở được cảnh báo đó.
- Người dùng chưa có phạm vi (vừa tạo, chưa gán phòng) có danh sách liên hệ rỗng.
"""

from datetime import UTC, datetime
from typing import Literal

from fastapi import APIRouter, Depends, HTTPException, Query, status
from pydantic import BaseModel, Field, model_validator
from sqlalchemy import bindparam, text
from sqlalchemy.ext.asyncio import AsyncSession

from app.auth import OWNER, get_current_user, get_room_ids
from app.database import get_session
from app.event_bus import event_bus
from app.storage_rooms import to_json_row

router = APIRouter(prefix="/api", tags=["Messages"])

MESSAGE_COLUMNS = """
    tn.ma_tin_nhan, tn.ma_nguoi_gui, gui.ten_nguoi_dung AS ten_nguoi_gui,
    tn.ma_nguoi_nhan, nhan.ten_nguoi_dung AS ten_nguoi_nhan,
    tn.ma_nhat_ki_canh_bao, tn.ma_thiet_bi_canh_bao,
    tn.noi_dung_tin_nhan, tn.thoi_gian_gui, tn.thoi_gian_nhan,
    tn.tinh_trang_xac_nhan
"""
MESSAGE_JOINS = """
    FROM TinNhanNoiBo tn
    JOIN NguoiDung gui ON gui.ma_nguoi_dung = tn.ma_nguoi_gui
    JOIN NguoiDung nhan ON nhan.ma_nguoi_dung = tn.ma_nguoi_nhan
"""


class MessageCreate(BaseModel):
    ma_nguoi_nhan: int
    noi_dung_tin_nhan: str = Field(..., min_length=1, max_length=5000)
    ma_nhat_ki_canh_bao: int | None = None
    ma_thiet_bi_canh_bao: int | None = None

    @model_validator(mode="after")
    def validate_alert_pair(self):
        if (self.ma_nhat_ki_canh_bao is None) != (self.ma_thiet_bi_canh_bao is None):
            raise ValueError("ma_nhat_ki_canh_bao and ma_thiet_bi_canh_bao must be sent together")
        return self


async def get_contact_ids(session: AsyncSession, user: dict) -> list[int]:
    """Người cùng tổ chức: chủ doanh nghiệp của các nhà kho liên quan, quản lý và nhân viên
    của mọi phòng trong các nhà kho đó(Không gồm chính người gọi)"""
    if user["role"] == OWNER:
        owner_ids = [user["user_id"]]
    else:
        room_ids = await get_room_ids(session, user)
        if not room_ids:
            return []
        owner_sql = text("""
            SELECT DISTINCT nk.ma_chu_doanh_nghiep
            FROM PhongKho pk
            JOIN NhaKho nk ON nk.ma_nha_kho = pk.ma_nha_kho
            WHERE pk.ma_phong_kho IN :rooms
        """).bindparams(bindparam("rooms", expanding=True))
        owner_ids = list((await session.execute(owner_sql, {"rooms": room_ids})).scalars().all())

    member_sql = text("""
        SELECT ma_chu_doanh_nghiep AS uid FROM NhaKho WHERE ma_chu_doanh_nghiep IN :owners
        UNION
        SELECT pk.ma_nguoi_quan_ly
        FROM PhongKho pk
        JOIN NhaKho nk ON nk.ma_nha_kho = pk.ma_nha_kho
        WHERE nk.ma_chu_doanh_nghiep IN :owners AND pk.ma_nguoi_quan_ly IS NOT NULL
        UNION
        SELECT nv.ma_nhan_vien
        FROM NhanVienLamViec nv
        JOIN PhongKho pk ON pk.ma_phong_kho = nv.ma_phong_kho
        JOIN NhaKho nk ON nk.ma_nha_kho = pk.ma_nha_kho
        WHERE nk.ma_chu_doanh_nghiep IN :owners
    """).bindparams(bindparam("owners", expanding=True))
    member_ids = (await session.execute(member_sql, {"owners": owner_ids})).scalars().all()
    return sorted(set(member_ids) - {user["user_id"]})


async def _get_message(session: AsyncSession, message_id: int, user_id: int) -> dict:
    """Một tin nhắn mà người gọi là người gửi hoặc người nhận; không có thì 404."""
    row = (
        (
            await session.execute(
                text(f"""
                SELECT {MESSAGE_COLUMNS}
                {MESSAGE_JOINS}
                WHERE tn.ma_tin_nhan = :id
                  AND (tn.ma_nguoi_gui = :uid OR tn.ma_nguoi_nhan = :uid)
            """),
                {"id": message_id, "uid": user_id},
            )
        )
        .mappings()
        .first()
    )
    if row is None:
        raise HTTPException(404, "Message not found")
    return to_json_row(row)


async def _publish_message_event(event: str, message: dict) -> None:
    """Phát sự kiện tin nhắn qua EventBus, thời gian đổi sang chuỗi ISO giống REST.

    message.created báo cho người nhận, message.confirmed báo cho người gửi.
    Chưa có kênh WebSocket theo người dùng nên hiện chưa bộ nhận nào nghe hai sự kiện này.
    """
    data = {k: v.isoformat() if isinstance(v, datetime) else v for k, v in message.items()}
    await event_bus.publish(event, data)


@router.get("/messages/contacts")
async def list_contacts(
    user: dict = Depends(get_current_user),
    session: AsyncSession = Depends(get_session),
):
    """Danh sách liên lạc người dùng được nhắn tin (cùng tổ chức và ngang hàng), kèm vai trò và trạng thái tài khoản."""
    contact_ids = await get_contact_ids(session, user)
    if not contact_ids:
        return []
    sql = text("""
        SELECT nd.ma_nguoi_dung, nd.ten_nguoi_dung, nd.ma_vai_tro, vt.ten_vai_tro, nd.trang_thai_tai_khoan
        FROM NguoiDung nd
        JOIN VaiTro vt ON vt.ma_vai_tro = nd.ma_vai_tro
        WHERE nd.ma_nguoi_dung IN :ids
        ORDER BY nd.ma_vai_tro, nd.ten_nguoi_dung
    """).bindparams(bindparam("ids", expanding=True))
    rows = (await session.execute(sql, {"ids": contact_ids})).mappings().all()
    return [dict(row) for row in rows]


@router.post("/messages", status_code=status.HTTP_201_CREATED)
async def send_message(
    body: MessageCreate,
    user: dict = Depends(get_current_user),
    session: AsyncSession = Depends(get_session),
):
    """Gửi tin nhắn nội bộ (có thể đính kèm cảnh báo) và phát sự kiện cho người nhận."""
    sender_id = user["user_id"]
    if body.ma_nguoi_nhan == sender_id:
        raise HTTPException(400, "Cannot send a message to yourself")

    if body.ma_nguoi_nhan not in await get_contact_ids(session, user):
        raise HTTPException(404, "Recipient not found")

    recipient = (
        await session.execute(
            text("SELECT ma_vai_tro, trang_thai_tai_khoan FROM NguoiDung WHERE ma_nguoi_dung = :id"),
            {"id": body.ma_nguoi_nhan},
        )
    ).first()
    if recipient.trang_thai_tai_khoan == "BI_KHOA":
        raise HTTPException(400, "Recipient account is locked")

    if body.ma_nhat_ki_canh_bao is not None:
        alert_room = (
            await session.execute(
                text("""
                    SELECT tb.ma_phong_kho
                    FROM NhatKiCanhBao cb
                    JOIN ThietBiIot tb ON tb.ma_thiet_bi = cb.ma_thiet_bi
                    WHERE cb.ma_nhat_ki_canh_bao = :aid AND cb.ma_thiet_bi = :did
                """),
                {"aid": body.ma_nhat_ki_canh_bao, "did": body.ma_thiet_bi_canh_bao},
            )
        ).scalar_one_or_none()
        if alert_room is None or alert_room not in await get_room_ids(session, user):
            raise HTTPException(404, "Attached alert not found")
        recipient_user = {"user_id": body.ma_nguoi_nhan, "role": recipient.ma_vai_tro}
        if alert_room not in await get_room_ids(session, recipient_user):
            raise HTTPException(400, "Recipient cannot access the attached alert")

    now_utc = datetime.now(UTC).replace(tzinfo=None, microsecond=0)
    result = await session.execute(
        text("""
            INSERT INTO TinNhanNoiBo (
                ma_nguoi_gui, ma_nguoi_nhan,
                ma_nhat_ki_canh_bao, ma_thiet_bi_canh_bao,
                noi_dung_tin_nhan, thoi_gian_gui
            )
            VALUES (:gui, :nhan, :aid, :did, :noi_dung, :now)
        """),
        {
            "gui": sender_id,
            "nhan": body.ma_nguoi_nhan,
            "aid": body.ma_nhat_ki_canh_bao,
            "did": body.ma_thiet_bi_canh_bao,
            "noi_dung": body.noi_dung_tin_nhan.strip(),
            "now": now_utc,
        },
    )
    await session.commit()
    payload = await _get_message(session, result.lastrowid, sender_id)

    await _publish_message_event("message.created", payload)
    return payload


@router.get("/messages")
async def list_messages(
    box: Literal["inbox", "sent", "all"] = Query(default="inbox"),
    only_unconfirmed: bool = Query(default=False),
    limit: int = Query(default=50, ge=1, le=200),
    offset: int = Query(default=0, ge=0),
    user: dict = Depends(get_current_user),
    session: AsyncSession = Depends(get_session),
):
    """Danh sách tin nhắn đến (inbox), đã gửi (sent) hoặc tất cả (all), mới nhất trước."""
    if box == "inbox":
        where = ["tn.ma_nguoi_nhan = :uid"]
    elif box == "sent":
        where = ["tn.ma_nguoi_gui = :uid"]
    else:
        where = ["(tn.ma_nguoi_nhan = :uid OR tn.ma_nguoi_gui = :uid)"]
    if only_unconfirmed:
        where.append("tn.tinh_trang_xac_nhan = 0")

    sql = text(f"""
        SELECT {MESSAGE_COLUMNS}
        {MESSAGE_JOINS}
        WHERE {" AND ".join(where)}
        ORDER BY tn.thoi_gian_gui DESC, tn.ma_tin_nhan DESC
        LIMIT :limit OFFSET :offset
    """)
    params = {"uid": user["user_id"], "limit": limit, "offset": offset}
    rows = (await session.execute(sql, params)).mappings().all()
    return [to_json_row(row) for row in rows]


@router.get("/messages/{message_id}")
async def get_message(
    message_id: int,
    user: dict = Depends(get_current_user),
    session: AsyncSession = Depends(get_session),
):
    """Chi tiết một tin nhắn"""
    return await _get_message(session, message_id, user["user_id"])


async def _get_received_message(session: AsyncSession, message_id: int, user_id: int):
    """Tin nhắn mà người gọi là người nhận; không có thì 404."""
    row = (
        await session.execute(
            text("""
                SELECT ma_tin_nhan, thoi_gian_nhan, tinh_trang_xac_nhan
                FROM TinNhanNoiBo
                WHERE ma_tin_nhan = :id AND ma_nguoi_nhan = :uid
            """),
            {"id": message_id, "uid": user_id},
        )
    ).first()
    if row is None:
        raise HTTPException(404, "Message not found")
    return row


@router.patch("/messages/{message_id}/receive")
async def mark_received(
    message_id: int,
    user: dict = Depends(get_current_user),
    session: AsyncSession = Depends(get_session),
):
    """Đánh dấu đã nhận tin nhắn (điền thoi_gian_nhan nếu chưa có)."""
    row = await _get_received_message(session, message_id, user["user_id"])
    if row.thoi_gian_nhan is None:
        now_utc = datetime.now(UTC).replace(tzinfo=None, microsecond=0)
        await session.execute(
            text("UPDATE TinNhanNoiBo SET thoi_gian_nhan = :now WHERE ma_tin_nhan = :id"),
            {"now": now_utc, "id": message_id},
        )
        await session.commit()
    return await _get_message(session, message_id, user["user_id"])


@router.patch("/messages/{message_id}/confirm")
async def confirm_message(
    message_id: int,
    user: dict = Depends(get_current_user),
    session: AsyncSession = Depends(get_session),
):
    """Xác nhận đã đọc/xử lý tin nhắn (trigger V2 tự điền thoi_gian_nhan nếu đang NULL)."""
    row = await _get_received_message(session, message_id, user["user_id"])
    newly_confirmed = not row.tinh_trang_xac_nhan
    if newly_confirmed:
        await session.execute(
            text("UPDATE TinNhanNoiBo SET tinh_trang_xac_nhan = 1 WHERE ma_tin_nhan = :id"),
            {"id": message_id},
        )
        await session.commit()
    message = await _get_message(session, message_id, user["user_id"])
    if newly_confirmed:
        await _publish_message_event("message.confirmed", message)
    return message
