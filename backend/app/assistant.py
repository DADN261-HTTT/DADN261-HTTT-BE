"""Trợ lý AI (Nhiệm vụ 25): hỏi trạng thái, liệt kê cảnh báo, điều khiển có xác nhận."""

from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
import re
from typing import Any, Literal, Protocol
from uuid import uuid4
from zoneinfo import ZoneInfo

from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import BaseModel, Field
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

from app.auth import MANAGER, OWNER, get_current_user
from app.configuration import config
from app.database import get_session

router = APIRouter(prefix="/api/assistant", tags=["Assistant"])

DEFAULT_CONFIRM_TTL_SECONDS = 120
MAX_ALERT_LIMIT = 50


# ---------------------------------------------------------------------------
# In-memory confirmation store (phù hợp kiến trúc FastAPI 1 worker)
# ---------------------------------------------------------------------------
@dataclass
class PendingCommand:
    confirmation_id: str
    user_id: int
    device_id: int
    device_name: str | None
    room_name: str | None
    command: Literal["ON", "OFF"]
    expires_at: datetime


_pending_commands: dict[str, PendingCommand] = {}


def _get_tz() -> ZoneInfo:
    return ZoneInfo(getattr(config, "timezone", None) or "Asia/Ho_Chi_Minh")


def _confirm_ttl() -> int:
    return int(getattr(config, "assistant_confirm_ttl_seconds", DEFAULT_CONFIRM_TTL_SECONDS))


def _iso_local(dt_utc: datetime | None, tz: ZoneInfo) -> str | None:
    if dt_utc is None:
        return None
    if dt_utc.tzinfo is None:
        dt_utc = dt_utc.replace(tzinfo=UTC)
    return dt_utc.astimezone(tz).isoformat()


def _purge_expired() -> None:
    now = datetime.now(UTC)
    expired = [cid for cid, item in _pending_commands.items() if item.expires_at <= now]
    for cid in expired:
        _pending_commands.pop(cid, None)


def _build_scope_where(user: dict) -> tuple[str, dict[str, Any]]:
    params: dict[str, Any] = {"actor_id": user["user_id"]}
    if user["role"] == OWNER:
        return "nk.ma_chu_doanh_nghiep = :actor_id", params
    if user["role"] == MANAGER:
        return "pk.ma_nguoi_quan_ly = :actor_id", params
    # TODO: Đối chiếu lại với module auth/Task 12 xem nhân viên lọc theo phòng hay nhà kho.
    return (
        "EXISTS ("
        "SELECT 1 FROM NhanVienLamViec nv "
        "WHERE nv.ma_nhan_vien = :actor_id AND nv.ma_phong_kho = pk.ma_phong_kho"
        ")",
        params,
    )


# ---------------------------------------------------------------------------
# Read-only tools (TODO: chuyển sang gọi service của module devices/alerts
# khi hoàn thiện để giữ đúng nguyên tắc modular monolith)
# ---------------------------------------------------------------------------
async def tool_get_device_status(
    session: AsyncSession,
    user: dict,
    device_id: int | None = None,
    limit: int = 20,
) -> list[dict[str, Any]]:
    tz = _get_tz()
    scope_sql, params = _build_scope_where(user)
    clauses = [scope_sql]
    if device_id is not None:
        clauses.append("tb.ma_thiet_bi = :device_id")
        params["device_id"] = device_id
    params["row_limit"] = max(1, min(limit, 50))

    sql = f"""
        SELECT
            tb.ma_thiet_bi,
            tb.ten_thiet_bi,
            tb.trang_thai_hoat_dong,
            tb.dung_luong_pin,
            tb.thoi_gian_hoat_dong_lan_cuoi,
            pk.ma_phong_kho,
            pk.ten_phong_kho,
            nk.ten_nha_kho,
            pltb.ten_phan_loai,
            pltb.don_vi_do,
            (
                SELECT b.gia_tri_thong_so
                FROM BangGhiDuLieu b
                WHERE b.ma_thiet_bi = tb.ma_thiet_bi
                ORDER BY b.thoi_gian_ghi DESC, b.ma_ban_ghi DESC
                LIMIT 1
            ) AS gia_tri_moi_nhat
        FROM ThietBiIot tb
        JOIN PhongKho pk ON pk.ma_phong_kho = tb.ma_phong_kho
        JOIN NhaKho nk ON nk.ma_nha_kho = pk.ma_nha_kho
        JOIN PhanLoaiThietBi pltb ON pltb.ma_phan_loai_thiet_bi = tb.ma_phan_loai
        WHERE {" AND ".join(clauses)}
        ORDER BY nk.ma_nha_kho, pk.ma_phong_kho, tb.ma_thiet_bi
        LIMIT :row_limit
    """
    rows = (await session.execute(text(sql), params)).mappings().all()
    return [
        {
            "ma_thiet_bi": int(r["ma_thiet_bi"]),
            "ten_thiet_bi": r["ten_thiet_bi"],
            "loai": r["ten_phan_loai"],
            "don_vi_do": r["don_vi_do"],
            "trang_thai": r["trang_thai_hoat_dong"],
            "gia_tri_moi_nhat": (
                round(float(r["gia_tri_moi_nhat"]), 2)
                if r["gia_tri_moi_nhat"] is not None
                else None
            ),
            "pin": int(r["dung_luong_pin"]) if r["dung_luong_pin"] is not None else None,
            "nha_kho": r["ten_nha_kho"],
            "phong_kho": r["ten_phong_kho"],
            "lan_cuoi_hoat_dong": _iso_local(r["thoi_gian_hoat_dong_lan_cuoi"], tz),
        }
        for r in rows
    ]


async def tool_list_alerts(
    session: AsyncSession,
    user: dict,
    only_open: bool = True,
    limit: int = 20,
) -> list[dict[str, Any]]:
    tz = _get_tz()
    scope_sql, params = _build_scope_where(user)
    clauses = [scope_sql]
    if only_open:
        clauses.append("cb.trang_thai_xu_ly <> 'DA_XU_LY'")
    params["row_limit"] = max(1, min(limit, MAX_ALERT_LIMIT))

    sql = f"""
        SELECT
            cb.ma_nhat_ki_canh_bao,
            cb.ma_thiet_bi,
            tb.ten_thiet_bi,
            pk.ten_phong_kho,
            cb.ma_canh_bao,
            cb.gia_tri_canh_bao,
            cb.trang_thai_xu_ly,
            cb.thoi_gian_phat
        FROM NhatKiCanhBao cb
        JOIN ThietBiIot tb ON tb.ma_thiet_bi = cb.ma_thiet_bi
        JOIN PhongKho pk ON pk.ma_phong_kho = tb.ma_phong_kho
        JOIN NhaKho nk ON nk.ma_nha_kho = pk.ma_nha_kho
        WHERE {" AND ".join(clauses)}
        ORDER BY cb.thoi_gian_phat DESC
        LIMIT :row_limit
    """
    rows = (await session.execute(text(sql), params)).mappings().all()
    return [
        {
            "ma_nhat_ki_canh_bao": int(r["ma_nhat_ki_canh_bao"]),
            "ma_thiet_bi": int(r["ma_thiet_bi"]),
            "ten_thiet_bi": r["ten_thiet_bi"],
            "phong_kho": r["ten_phong_kho"],
            "ma_canh_bao": int(r["ma_canh_bao"]),
            "gia_tri_canh_bao": (
                round(float(r["gia_tri_canh_bao"]), 2)
                if r["gia_tri_canh_bao"] is not None
                else None
            ),
            "trang_thai_xu_ly": r["trang_thai_xu_ly"],
            "thoi_gian_phat": _iso_local(r["thoi_gian_phat"], tz),
        }
        for r in rows
    ]


async def create_command_proposal(
    session: AsyncSession,
    user: dict,
    device_id: int,
    command: Literal["ON", "OFF"],
) -> PendingCommand:
    """Chỉ kiểm tra phạm vi và tạo đề xuất chờ xác nhận; chưa gửi lệnh."""
    _purge_expired()
    devices = await tool_get_device_status(session, user, device_id=device_id, limit=1)
    if not devices:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Không tìm thấy thiết bị {device_id} trong phạm vi truy cập của bạn.",
        )
    dev = devices[0]
    pending = PendingCommand(
        confirmation_id=str(uuid4()),
        user_id=user["user_id"],
        device_id=device_id,
        device_name=dev["ten_thiet_bi"],
        room_name=dev["phong_kho"],
        command=command,
        expires_at=datetime.now(UTC) + timedelta(seconds=_confirm_ttl()),
    )
    _pending_commands[pending.confirmation_id] = pending
    return pending


async def _execute_via_command_service(
    session: AsyncSession,
    user: dict,
    pending: PendingCommand,
) -> dict[str, Any]:
    """Điểm nối duy nhất sang device_control.send_device_command (Nhiệm vụ 10 - UC09).

    Dùng import động để backend không lỗi khởi động khi nhánh chứa device_control.py
    chưa merge vào main, nhưng vẫn giữ nguyên nguyên tắc fail-closed (không publish MQTT trực tiếp).
    """
    try:
        from app.device_control import DeviceCommandRequest, send_device_command
    except ImportError as exc:
        raise HTTPException(
            status_code=status.HTTP_501_NOT_IMPLEMENTED,
            detail=(
                "Module app.device_control (Nhiệm vụ 10) chưa có trên nhánh hiện tại. "
                "Lệnh chưa được gửi để đảm bảo không bỏ qua kiểm tra quyền, phạm vi và nhật ký."
            ),
        ) from exc

    command_name = "TURN_ON" if pending.command == "ON" else "TURN_OFF"
    return await send_device_command(
        device_id=pending.device_id,
        payload=DeviceCommandRequest(command=command_name),
        user=user,
        session=session,
    )

# ---------------------------------------------------------------------------
# LLM provider interface (dễ cắm SDK sau khi nhóm chốt mục 17)
# ---------------------------------------------------------------------------
class ChatRequest(BaseModel):
    message: str = Field(..., min_length=1, max_length=2000)


class PendingActionOut(BaseModel):
    confirmation_id: str
    ma_thiet_bi: int
    ten_thiet_bi: str | None = None
    phong_kho: str | None = None
    lenh: Literal["ON", "OFF"]
    het_han_luc: str


class ChatResponse(BaseModel):
    reply: str
    provider: str
    tool_used: str | None = None
    data: list[dict[str, Any]] | None = None
    pending_action: PendingActionOut | None = None


class ConfirmRequest(BaseModel):
    confirmation_id: str = Field(..., min_length=1)
    confirm: bool = Field(..., description="true để thực thi qua command-service, false để hủy")


class ConfirmResponse(BaseModel):
    status: Literal["CANCELLED", "EXECUTED"]
    message: str
    result: dict[str, Any] | None = None


class AssistantProvider(Protocol):
    name: str

    async def handle(
        self,
        message: str,
        session: AsyncSession,
        user: dict,
    ) -> ChatResponse: ...


class MockKeywordProvider:
    """Provider giả lập để kiểm thử luồng tool + xác nhận trước khi chốt LLM (mục 17)."""

    name = "mock"

    async def handle(
        self,
        message: str,
        session: AsyncSession,
        user: dict,
    ) -> ChatResponse:
        tz = _get_tz()
        text_lower = message.lower()

        if any(k in text_lower for k in ("cảnh báo", "canh bao", "alert")):
            only_open = "tất cả" not in text_lower and "all" not in text_lower
            alerts = await tool_list_alerts(session, user, only_open=only_open)
            label = "đang mở" if only_open else "gần đây"
            return ChatResponse(
                reply=f"Tìm thấy {len(alerts)} cảnh báo {label} trong phạm vi của bạn.",
                provider=self.name,
                tool_used="list_alerts",
                data=alerts,
            )

        is_on = any(k in text_lower for k in ("bật", "bat ", "turn on"))
        is_off = any(k in text_lower for k in ("tắt", "tat ", "turn off"))
        if is_on != is_off:
            id_match = re.search(r"(?:thiết\s*bị|thiet\s*bi|device|id)\s*#?\s*(\d+)", text_lower)
            if not id_match:
                return ChatResponse(
                    reply="Vui lòng nêu rõ mã thiết bị (ví dụ: 'bật thiết bị 3' hoặc 'tắt thiết bị 6').",
                    provider=self.name,
                )
            device_id = int(id_match.group(1))
            cmd: Literal["ON", "OFF"] = "ON" if is_on else "OFF"
            pending = await create_command_proposal(session, user, device_id=device_id, command=cmd)
            action_text = "BẬT" if cmd == "ON" else "TẮT"
            return ChatResponse(
                reply=(
                    f"Đề xuất {action_text} thiết bị #{pending.device_id} "
                    f"({pending.device_name or 'không tên'} - {pending.room_name or ''}). "
                    f"Vui lòng gọi POST /api/assistant/confirm trước {_iso_local(pending.expires_at, tz)} để xác nhận."
                ),
                provider=self.name,
                tool_used="propose_device_command",
                pending_action=PendingActionOut(
                    confirmation_id=pending.confirmation_id,
                    ma_thiet_bi=pending.device_id,
                    ten_thiet_bi=pending.device_name,
                    phong_kho=pending.room_name,
                    lenh=pending.command,
                    het_han_luc=_iso_local(pending.expires_at, tz) or "",
                ),
            )

        devices = await tool_get_device_status(session, user)
        return ChatResponse(
            reply=f"Hiện có {len(devices)} thiết bị trong phạm vi truy cập của bạn.",
            provider=self.name,
            tool_used="get_device_status",
            data=devices,
        )


def _get_provider() -> AssistantProvider:
    # TODO: Khi chốt dịch vụ LLM (mục 17), đọc config.llm_provider để trả về adapter tương ứng.
    selected = (getattr(config, "llm_provider", "mock") or "mock").lower()
    if selected == "mock":
        return MockKeywordProvider()
    raise HTTPException(
        status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
        detail=f"LLM provider '{selected}' chưa được cấu hình. Dùng 'mock' để kiểm thử luồng nội bộ.",
    )


@router.post("/chat", response_model=ChatResponse)
async def assistant_chat(
    body: ChatRequest,
    user: dict = Depends(get_current_user),
    session: AsyncSession = Depends(get_session),
) -> ChatResponse:
    """Gửi câu hỏi tới trợ lý AI (truy vấn đọc trực tiếp; điều khiển chỉ tạo đề xuất chờ xác nhận)."""
    provider = _get_provider()
    return await provider.handle(body.message, session, user)


@router.post("/confirm", response_model=ConfirmResponse)
async def assistant_confirm(
    body: ConfirmRequest,
    user: dict = Depends(get_current_user),
    session: AsyncSession = Depends(get_session),
) -> ConfirmResponse:
    """Xác nhận hoặc hủy lệnh điều khiển đã được trợ lý AI đề xuất."""
    _purge_expired()
    pending = _pending_commands.get(body.confirmation_id)
    if pending is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Yêu cầu xác nhận không tồn tại hoặc đã hết hạn.",
        )
    if pending.user_id != user["user_id"]:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Bạn không có quyền xác nhận yêu cầu của người dùng khác.",
        )

    _pending_commands.pop(body.confirmation_id, None)
    if not body.confirm:
        return ConfirmResponse(
            status="CANCELLED",
            message=f"Đã hủy đề xuất {pending.command} cho thiết bị #{pending.device_id}.",
        )

    result = await _execute_via_command_service(session, user, pending)
    return ConfirmResponse(
        status="EXECUTED",
        message=f"Đã gửi lệnh {pending.command} cho thiết bị #{pending.device_id} qua command-service.",
        result=result,
    )