"""Tin nhắn nội bộ: gửi, nhận, xác nhận và đính kèm cảnh báo (Nhiệm vụ 21)."""

from datetime import UTC, datetime
from typing import Literal

from fastapi import APIRouter, Depends, HTTPException, Query, status
from pydantic import BaseModel, Field, model_validator
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

from app.auth import get_current_user
from app.database import get_session
from app.event_bus import event_bus

router = APIRouter(prefix="/api", tags=["Messages"])


def _to_json_row(row) -> dict:
    return {
        k: v.replace(tzinfo=UTC) if isinstance(v, datetime) else v
        for k, v in row.items()
    }


class MessageCreate(BaseModel):
    ma_nguoi_nhan: int
    noi_dung_tin_nhan: str = Field(..., min_length=1, max_length=5000)
    ma_nhat_ki_canh_bao: int | None = None
    ma_thiet_bi_canh_bao: int | None = None

    @model_validator(mode="after")
    def validate_alert_pair(self):
        has_alert = self.ma_nhat_ki_canh_bao is not None
        has_device = self.ma_thiet_bi_canh_bao is not None
        if has_alert != has_device:
            raise ValueError(
                "Phải truyền cả ma_nhat_ki_canh_bao và ma_thiet_bi_canh_bao khi đính kèm cảnh báo"
            )
        return self


@router.post("/messages", status_code=status.HTTP_201_CREATED)
async def send_message(
    body: MessageCreate,
    user: dict = Depends(get_current_user),
    session: AsyncSession = Depends(get_session),
):
    """Gửi tin nhắn nội bộ (có thể đính kèm cảnh báo) và phát sự kiện realtime cho người nhận."""
    sender_id = user["user_id"]
    if body.ma_nguoi_nhan == sender_id:
        raise HTTPException(400, "Không thể tự gửi tin nhắn cho chính mình")

    recipient = (
        await session.execute(
            text("SELECT ma_nguoi_dung, trang_thai_tai_khoan FROM NguoiDung WHERE ma_nguoi_dung = :id"),
            {"id": body.ma_nguoi_nhan},
        )
    ).first()
    if recipient is None:
        raise HTTPException(404, "Người nhận không tồn tại")
    if recipient.trang_thai_tai_khoan == "BI_KHOA":
        raise HTTPException(400, "Tài khoản người nhận đang bị khóa")

    if body.ma_nhat_ki_canh_bao is not None:
        alert_exists = (
            await session.execute(
                text("""
                    SELECT 1 FROM NhatKiCanhBao
                    WHERE ma_nhat_ki_canh_bao = :aid AND ma_thiet_bi = :did
                """),
                {"aid": body.ma_nhat_ki_canh_bao, "did": body.ma_thiet_bi_canh_bao},
            )
        ).first()
        if alert_exists is None:
            raise HTTPException(404, "Cảnh báo đính kèm không tồn tại")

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
    new_id = result.lastrowid

    row = (
        await session.execute(
            text("""
                SELECT tn.ma_tin_nhan, tn.ma_nguoi_gui, gui.ten_nguoi_dung AS ten_nguoi_gui,
                       tn.ma_nguoi_nhan, nhan.ten_nguoi_dung AS ten_nguoi_nhan,
                       tn.ma_nhat_ki_canh_bao, tn.ma_thiet_bi_canh_bao,
                       tn.noi_dung_tin_nhan, tn.thoi_gian_gui, tn.thoi_gian_nhan,
                       tn.tinh_trang_xac_nhan
                FROM TinNhanNoiBo tn
                JOIN NguoiDung gui ON gui.ma_nguoi_dung = tn.ma_nguoi_gui
                JOIN NguoiDung nhan ON nhan.ma_nguoi_dung = tn.ma_nguoi_nhan
                WHERE tn.ma_tin_nhan = :id
            """),
            {"id": new_id},
        )
    ).mappings().one()
    payload = _to_json_row(row)

    # Đẩy tin nhắn mới sang realtime.py (Nhiệm vụ 9)
    await event_bus.publish(
        "message.created",
        {
            **payload,
            "thoi_gian_gui": payload["thoi_gian_gui"].isoformat(),
            "thoi_gian_nhan": payload["thoi_gian_nhan"].isoformat() if payload["thoi_gian_nhan"] else None,
        },
    )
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
    """Danh sách tin nhắn đến (inbox), đã gửi (sent) hoặc tất cả (all)."""
    uid = user["user_id"]
    if box == "inbox":
        where = ["tn.ma_nguoi_nhan = :uid"]
    elif box == "sent":
        where = ["tn.ma_nguoi_gui = :uid"]
    else:
        where = ["(tn.ma_nguoi_nhan = :uid OR tn.ma_nguoi_gui = :uid)"]

    if only_unconfirmed:
        where.append("tn.tinh_trang_xac_nhan = 0")

    sql = text(f"""
        SELECT tn.ma_tin_nhan, tn.ma_nguoi_gui, gui.ten_nguoi_dung AS ten_nguoi_gui,
               tn.ma_nguoi_nhan, nhan.ten_nguoi_dung AS ten_nguoi_nhan,
               tn.ma_nhat_ki_canh_bao, tn.ma_thiet_bi_canh_bao,
               tn.noi_dung_tin_nhan, tn.thoi_gian_gui, tn.thoi_gian_nhan,
               tn.tinh_trang_xac_nhan
        FROM TinNhanNoiBo tn
        JOIN NguoiDung gui ON gui.ma_nguoi_dung = tn.ma_nguoi_gui
        JOIN NguoiDung nhan ON nhan.ma_nguoi_dung = tn.ma_nguoi_nhan
        WHERE {" AND ".join(where)}
        ORDER BY tn.thoi_gian_gui DESC, tn.ma_tin_nhan DESC
        LIMIT :limit OFFSET :offset
    """)
    rows = (await session.execute(sql, {"uid": uid, "limit": limit, "offset": offset})).mappings().all()
    return [_to_json_row(r) for r in rows]


@router.get("/messages/{message_id}")
async def get_message(
    message_id: int,
    user: dict = Depends(get_current_user),
    session: AsyncSession = Depends(get_session),
):
    """Chi tiết một tin nhắn (chỉ người gửi hoặc người nhận được xem)."""
    row = (
        await session.execute(
            text("""
                SELECT tn.ma_tin_nhan, tn.ma_nguoi_gui, gui.ten_nguoi_dung AS ten_nguoi_gui,
                       tn.ma_nguoi_nhan, nhan.ten_nguoi_dung AS ten_nguoi_nhan,
                       tn.ma_nhat_ki_canh_bao, tn.ma_thiet_bi_canh_bao,
                       tn.noi_dung_tin_nhan, tn.thoi_gian_gui, tn.thoi_gian_nhan,
                       tn.tinh_trang_xac_nhan
                FROM TinNhanNoiBo tn
                JOIN NguoiDung gui ON gui.ma_nguoi_dung = tn.ma_nguoi_gui
                JOIN NguoiDung nhan ON nhan.ma_nguoi_dung = tn.ma_nguoi_nhan
                WHERE tn.ma_tin_nhan = :id
                  AND (tn.ma_nguoi_gui = :uid OR tn.ma_nguoi_nhan = :uid)
            """),
            {"id": message_id, "uid": user["user_id"]},
        )
    ).mappings().first()
    if row is None:
        raise HTTPException(404, "Không tìm thấy tin nhắn")
    return _to_json_row(row)


@router.patch("/messages/{message_id}/receive")
async def mark_received(
    message_id: int,
    user: dict = Depends(get_current_user),
    session: AsyncSession = Depends(get_session),
):
    """Đánh dấu đã nhận tin nhắn (cập nhật thoi_gian_nhan nếu chưa có)."""
    row = (
        await session.execute(
            text("""
                SELECT ma_tin_nhan, thoi_gian_nhan
                FROM TinNhanNoiBo
                WHERE ma_tin_nhan = :id AND ma_nguoi_nhan = :uid
            """),
            {"id": message_id, "uid": user["user_id"]},
        )
    ).first()
    if row is None:
        raise HTTPException(404, "Không tìm thấy tin nhắn")

    if row.thoi_gian_nhan is None:
        now_utc = datetime.now(UTC).replace(tzinfo=None, microsecond=0)
        await session.execute(
            text("UPDATE TinNhanNoiBo SET thoi_gian_nhan = :now WHERE ma_tin_nhan = :id"),
            {"now": now_utc, "id": message_id},
        )
        await session.commit()

    return await get_message(message_id, user, session)


@router.patch("/messages/{message_id}/confirm")
async def confirm_message(
    message_id: int,
    user: dict = Depends(get_current_user),
    session: AsyncSession = Depends(get_session),
):
    """Xác nhận đã đọc/xử lý tin nhắn (trigger V2 tự điền thoi_gian_nhan nếu đang NULL)."""
    row = (
        await session.execute(
            text("""
                SELECT ma_tin_nhan, tinh_trang_xac_nhan
                FROM TinNhanNoiBo
                WHERE ma_tin_nhan = :id AND ma_nguoi_nhan = :uid
            """),
            {"id": message_id, "uid": user["user_id"]},
        )
    ).first()
    if row is None:
        raise HTTPException(404, "Không tìm thấy tin nhắn")

    if not row.tinh_trang_xac_nhan:
        await session.execute(
            text("UPDATE TinNhanNoiBo SET tinh_trang_xac_nhan = 1 WHERE ma_tin_nhan = :id"),
            {"id": message_id},
        )
        await session.commit()

    return await get_message(message_id, user, session)