"""Quản lý thiết bị (đăng ký, cập nhật, ngừng sử dụng, dùng lại thiết bị)
- Chỉ chủ doanh nghiệp được thao tác
- Thiết bị ngoài phạm vi trả 404, trong phạm vi nhưng vai trò khác chủ doanh nghiệp trả về 403.
- feed_key duy nhất và không đổi sau khi đăng ký (lịch sử bản ghi gắn với feed).
  dia_chi_mac bắt buộc: một bo mạch có thể là nhiều thiết bị logic (UC01-E1).
- Thay thiết bị hỏng = cập nhật dia_chi_mac trên cùng thiết bị, giữ nguyên lịch sử (UC01-A1).
- Mỗi thay đổi phát một sự kiện device.* qua EventBus
"""

import re
from datetime import UTC, datetime

from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import BaseModel, ConfigDict, Field, field_validator
from sqlalchemy import text
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.auth import OWNER, get_current_user, get_room_ids
from app.database import get_session
from app.devices import get_device
from app.event_bus import event_bus
from app.iot_gateway import FeedError, FeedLimitError, iot_gateway

router = APIRouter(prefix="/api", tags=["Device Management"])

MAC_PATTERN = re.compile(r"^([0-9A-F]{2}:){5}[0-9A-F]{2}$")
FEED_KEY_PATTERN = r"^[a-z0-9]+(-[a-z0-9]+)*$"


def normalize_mac(value: str | None) -> str | None:
    """Chuẩn hóa địa chỉ MAC về dạng AA:BB:CC:DD:EE:FF"""
    if value is None:
        return None
    mac = value.strip().upper().replace("-", ":")
    if not MAC_PATTERN.match(mac):
        raise ValueError("dia_chi_mac must look like AA:BB:CC:DD:EE:FF")
    return mac


def initial_status() -> str:
    """Trạng thái khi đăng ký hoặc dùng lại thiết bị, cảm biến chờ gói dữ liệu đầu tiên mới chuyển HOAT_DONG
    Thiết bị điều khiển chưa có nguồn báo sống nên tạm để HOAT_DONG.
    """
    return "MAT_KET_NOI"


class DeviceCreate(BaseModel):
    ten_thiet_bi: str = Field(..., min_length=1, max_length=100)
    ma_phan_loai: int
    ma_phong_kho: int
    feed_key: str = Field(..., min_length=1, max_length=100, pattern=FEED_KEY_PATTERN)
    dia_chi_mac: str = Field(..., min_length=1, max_length=17)
    vi_tri_trong_phong: str | None = Field(default=None, max_length=100)

    @field_validator("feed_key", mode="before")
    @classmethod
    def lower_feed_key(cls, value):
        return value.strip().lower() if isinstance(value, str) else value

    @field_validator("dia_chi_mac")
    @classmethod
    def check_mac(cls, value):
        return normalize_mac(value)


class DeviceUpdate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    ten_thiet_bi: str | None = Field(default=None, min_length=1, max_length=100)
    ma_phong_kho: int | None = None
    dia_chi_mac: str | None = None
    vi_tri_trong_phong: str | None = Field(default=None, max_length=100)

    @field_validator("dia_chi_mac")
    @classmethod
    def check_mac(cls, value):
        return normalize_mac(value)


def _require_owner(user: dict) -> None:
    if user["role"] != OWNER:
        raise HTTPException(403, "Only business owners can manage devices")


async def _publish_device_event(event: str, device: dict, **extra) -> None:
    """Dữ liệu tối thiểu cho 14.1 và 14.2; không gửi cả thiết bị để tránh lộ thông tin thừa."""
    await event_bus.publish(
        event,
        {
            "ma_thiet_bi": device["ma_thiet_bi"],
            "feed_key": device["feed_key"],
            "ma_phong_kho": device["ma_phong_kho"],
            "la_cam_bien": device["don_vi_do"] is not None,
            "trang_thai_hoat_dong": device["trang_thai_hoat_dong"],
            **extra,
        },
    )


@router.get("/device-types")
async def list_device_types(
    _: dict = Depends(get_current_user),
    session: AsyncSession = Depends(get_session),
):
    """Các loại thiết bị để chọn khi đăng ký; don_vi_do null là thiết bị điều khiển."""
    rows = (
        (
            await session.execute(
                text("""
                SELECT ma_phan_loai_thiet_bi, ten_phan_loai, don_vi_do
                FROM PhanLoaiThietBi
                ORDER BY ma_phan_loai_thiet_bi
            """)
            )
        )
        .mappings()
        .all()
    )
    return [{**row, "la_cam_bien": row["don_vi_do"] is not None} for row in rows]


@router.post("/devices", status_code=status.HTTP_201_CREATED)
async def register_device(
    body: DeviceCreate,
    user: dict = Depends(get_current_user),
    session: AsyncSession = Depends(get_session),
):
    """Đăng ký thiết bị mới vào một phòng kho (UC01 bước 5-9)."""
    _require_owner(user)
    if body.ma_phong_kho not in await get_room_ids(session, user):
        raise HTTPException(404, "Storage room not found")

    device_type = (
        await session.execute(
            text("SELECT don_vi_do FROM PhanLoaiThietBi WHERE ma_phan_loai_thiet_bi = :id"),
            {"id": body.ma_phan_loai},
        )
    ).first()
    if device_type is None:
        raise HTTPException(400, "Device type not found")

    taken = (
        await session.execute(
            text("SELECT 1 FROM ThietBiIot WHERE feed_key = :feed_key"),
            {"feed_key": body.feed_key},
        )
    ).first()
    if taken:
        raise HTTPException(409, "Feed key already exists")

    try:
        await iot_gateway.ensure_feed(body.feed_key)
    except FeedLimitError as exc:
        raise HTTPException(409, f"Adafruit IO feed limit reached: {exc}") from None
    except FeedError as exc:
        raise HTTPException(502, f"Cannot create feed on Adafruit IO: {exc}") from None

    try:
        result = await session.execute(
            text("""
                INSERT INTO ThietBiIot (
                    ma_phan_loai, ten_thiet_bi, dia_chi_mac, feed_key,
                    trang_thai_hoat_dong, vi_tri_trong_phong, ma_phong_kho
                )
                VALUES (:type_id, :name, :mac, :feed_key, :status, :location, :room_id)
            """),
            {
                "type_id": body.ma_phan_loai,
                "name": body.ten_thiet_bi.strip(),
                "mac": body.dia_chi_mac,
                "feed_key": body.feed_key,
                "status": initial_status(),
                "location": body.vi_tri_trong_phong.strip() if body.vi_tri_trong_phong else None,
                "room_id": body.ma_phong_kho,
            },
        )
        await session.commit()
    except IntegrityError:
        # Hai yêu cầu cùng feed_key gửi gần như đồng thời: UNIQUE ở CSDL chặn yêu cầu sau
        await session.rollback()
        raise HTTPException(409, "Feed key already exists") from None

    device = await get_device(session, user, result.lastrowid)
    await _publish_device_event("device.created", device)
    return device


@router.put("/devices/{device_id}")
async def update_device(
    device_id: int,
    body: DeviceUpdate,
    user: dict = Depends(get_current_user),
    session: AsyncSession = Depends(get_session),
):
    """Sửa tên, vị trí, chuyển phòng hoặc thay bo mạch (đổi MAC, giữ lịch sử - UC01-A1)."""
    device = await get_device(session, user, device_id)
    _require_owner(user)

    updates = body.model_dump(exclude_unset=True, exclude_none=True)
    if not updates:
        raise HTTPException(400, "No fields to update")

    old_room_id = device["ma_phong_kho"]
    new_room_id = updates.get("ma_phong_kho", old_room_id)
    if new_room_id != old_room_id and new_room_id not in await get_room_ids(session, user):
        raise HTTPException(404, "Storage room not found")

    if updates.get("dia_chi_mac", device["dia_chi_mac"]) != device["dia_chi_mac"]:
        updates["dung_luong_pin"] = None

    params = {k: v.strip() if isinstance(v, str) else v for k, v in updates.items()}
    set_clauses = ", ".join(f"{column} = :{column}" for column in params)
    params["id"] = device_id
    await session.execute(text(f"UPDATE ThietBiIot SET {set_clauses} WHERE ma_thiet_bi = :id"), params)
    await session.commit()

    updated = await get_device(session, user, device_id)
    await _publish_device_event("device.updated", updated, ma_phong_kho_cu=old_room_id)
    return updated


@router.delete("/devices/{device_id}/deactivate")
async def deactivate_device(
    device_id: int, user: dict = Depends(get_current_user), session: AsyncSession = Depends(get_session)
):
    """Ngừng sử dụng thiết bị: không xóa, giữ lịch sử, đặt NGUNG_SU_DUNG.
    Đóng luôn cảnh báo mất kết nối (không có rule) đang mở của thiết bị
    """
    device = await get_device(session, user, device_id)
    _require_owner(user)
    if device["trang_thai_hoat_dong"] == "NGUNG_SU_DUNG":
        return device
    now_utc = datetime.now(UTC).replace(tzinfo=None, microsecond=0)
    await session.execute(
        text("UPDATE ThietBiIot SET trang_thai_hoat_dong = 'NGUNG_SU_DUNG' WHERE ma_thiet_bi=:id"),
        {"id": device_id},
    )
    await session.execute(
        text("""
        UPDATE NhatKiCanhBao
        SET ma_nguoi_dung = :user_id, trang_thai_xu_ly ='DA_XU_LY',
            thoi_gian_xu_ly= GREATEST(:now, thoi_gian_phat),
            ghi_chu_xu_ly='Thiết bị ngừng sử dụng'
        WHERE ma_thiet_bi =:id AND ma_rule IS NULL AND trang_thai_xu_ly <> 'DA_XU_LY'
        """),
        {"user_id": user["user_id"], "now": now_utc, "id": device_id},
    )
    await session.commit()

    updated = await get_device(session, user, device_id)
    await _publish_device_event("device.deactivated", updated)
    return updated


@router.patch("/devices/{device_id}/activate")
async def activate_device(
    device_id: int, user: dict = Depends(get_current_user), session: AsyncSession = Depends(get_session)
):
    """Khởi động lại thiết bị đã ngừng sử dụng"""
    device = await get_device(session, user, device_id)
    _require_owner(user)
    if device["trang_thai_hoat_dong"] != "NGUNG_SU_DUNG":
        return device
    if device["dia_chi_mac"] is None:  # thiết bị đăng ký trước khi MAC bắt buộc
        raise HTTPException(409, "Set dia_chi_mac before activating this device")
    await session.execute(
        text(" UPDATE ThietBiIot SET trang_thai_hoat_dong = :status WHERE ma_thiet_bi=:id"),
        {"status": initial_status(), "id": device_id},
    )
    await session.commit()
    updated = await get_device(session, user, device_id)
    await _publish_device_event("device.activated", updated)
    return updated
