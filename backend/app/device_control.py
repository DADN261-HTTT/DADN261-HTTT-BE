"""Dịch vụ & API điều khiển thiết bị kho lạnh (UC08 / UC09)."""

from __future__ import annotations

import asyncio
import logging
from datetime import datetime, timezone

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

from app.auth import get_current_user, get_room_ids
from app.database import get_session
from app.event_bus import event_bus
from app.iot_gateway import iot_gateway

logger = logging.getLogger("dadn.device_control")
router = APIRouter(prefix="/api/devices", tags=["Device Control"])

BLOCKED_STATUSES = {"MAT_KET_NOI", "NGUNG_SU_DUNG"}

RESULT_MAP = {
    "SENT": "THANH_CONG",
    "TIMEOUT": "HET_THOI_GIAN",
    "DENIED": "THAT_BAI",
    "BLOCKED": "THAT_BAI",
}


class DeviceCommandRequest(BaseModel):
    command: str = Field(..., min_length=1, max_length=64)
    value: str | int | float | bool | None = None
    timeout_seconds: float = Field(default=5.0, ge=0.5, le=30.0)


def _extract_user_id(user: dict) -> int | None:
    for key in ("user_id", "ma_nguoi_dung", "id", "sub"):
        val = user.get(key)
        if val is not None:
            try:
                return int(val)
            except (TypeError, ValueError):
                continue
    return None


async def _resolve_action_type_id(session: AsyncSession) -> int | None:
    row = (
        await session.execute(
            text(
                """
                SELECT ma_phan_loai_thao_tac
                FROM PhanLoaiThaoTac
                ORDER BY ma_phan_loai_thao_tac ASC
                LIMIT 1
                """
            )
        )
    ).first()
    return int(row.ma_phan_loai_thao_tac) if row else None


async def _write_audit_log(
    session: AsyncSession,
    *,
    user_id: int | None,
    device_id: int,
    command: str,
    value: object,
    outcome_key: str,
    detail: str,
) -> None:
    ket_qua = RESULT_MAP.get(outcome_key, "THAT_BAI")
    logger.info(
        "AUDIT device_control user=%s device=%s cmd=%s ket_qua=%s detail=%s",
        user_id,
        device_id,
        command,
        ket_qua,
        detail,
    )
    if user_id is None:
        logger.warning("Bỏ qua ghi NhatKiThaoTac: không xác định được ma_nguoi_dung")
        return

    try:
        action_type_id = await _resolve_action_type_id(session)
        if action_type_id is None:
            logger.warning("Bỏ qua ghi NhatKiThaoTac: PhanLoaiThaoTac chưa có bản ghi")
            return

        new_val = f"{command}={value}" if value is not None else command
        await session.execute(
            text(
                """
                INSERT INTO NhatKiThaoTac
                    (
                        ma_thiet_bi,
                        ma_nguoi_dung,
                        thoi_gian_ghi,
                        thong_so_goc,
                        thong_so_moi,
                        ma_thao_tac,
                        ket_qua_thao_tac
                    )
                VALUES
                    (
                        :device_id,
                        :user_id,
                        :recorded_at,
                        :old_val,
                        :new_val,
                        :action_type_id,
                        :result_status
                    )
                """
            ),
            {
                "device_id": device_id,
                "user_id": user_id,
                "recorded_at": datetime.now(timezone.utc).replace(tzinfo=None),
                "old_val": detail[:50] if detail else None,
                "new_val": new_val[:50],
                "action_type_id": action_type_id,
                "result_status": ket_qua,
            },
        )
        await session.commit()
    except Exception as exc:  # noqa: BLE001 - không làm hỏng response chính của API
        await session.rollback()
        logger.warning("Bỏ qua ghi DB NhatKiThaoTac: %s", exc, exc_info=True)


@router.post("/{device_id}/commands")
async def send_device_command(
    device_id: int,
    payload: DeviceCommandRequest,
    user: dict = Depends(get_current_user),
    session: AsyncSession = Depends(get_session),
):
    user_id = _extract_user_id(user)
    permissions = set(user.get("permissions", []))
    if "device:control" not in permissions:
        await _write_audit_log(
            session,
            user_id=user_id,
            device_id=device_id,
            command=payload.command,
            value=payload.value,
            outcome_key="DENIED",
            detail="NO_PERM",
        )
        raise HTTPException(403, "Không có quyền điều khiển thiết bị")

    row = (
        await session.execute(
            text(
                """
                SELECT ma_phong_kho, trang_thai_hoat_dong
                FROM ThietBiIot
                WHERE ma_thiet_bi = :id
                """
            ),
            {"id": device_id},
        )
    ).first()
    if row is None:
        raise HTTPException(404, "Không tìm thấy thiết bị")

    allowed_rooms = await get_room_ids(session, user)
    if row.ma_phong_kho not in allowed_rooms:
        await _write_audit_log(
            session,
            user_id=user_id,
            device_id=device_id,
            command=payload.command,
            value=payload.value,
            outcome_key="DENIED",
            detail="OUT_OF_SCOPE",
        )
        raise HTTPException(403, "Thiết bị nằm ngoài phạm vi phòng kho được quản lý")

    status_val = str(row.trang_thai_hoat_dong).upper()
    if status_val in BLOCKED_STATUSES:
        await _write_audit_log(
            session,
            user_id=user_id,
            device_id=device_id,
            command=payload.command,
            value=payload.value,
            outcome_key="BLOCKED",
            detail=status_val,
        )
        raise HTTPException(409, f"Thiết bị đang ở trạng thái {status_val}, không thể điều khiển")

    publish_fn = getattr(iot_gateway, "publish_command", None)
    try:
        if callable(publish_fn):
            await asyncio.wait_for(
                publish_fn(device_id=device_id, command=payload.command, value=payload.value),
                timeout=payload.timeout_seconds,
            )
        else:
            await asyncio.wait_for(
                event_bus.publish(
                    "device.command",
                    {
                        "device_id": device_id,
                        "command": payload.command,
                        "value": payload.value,
                        "requested_by": user_id,
                    },
                ),
                timeout=payload.timeout_seconds,
            )
    except TimeoutError as exc:
        await _write_audit_log(
            session,
            user_id=user_id,
            device_id=device_id,
            command=payload.command,
            value=payload.value,
            outcome_key="TIMEOUT",
            detail="TIMEOUT",
        )
        raise HTTPException(504, "Thiết bị không phản hồi trong thời gian chờ") from exc

    await _write_audit_log(
        session,
        user_id=user_id,
        device_id=device_id,
        command=payload.command,
        value=payload.value,
        outcome_key="SENT",
        detail="OK",
    )
    return {"status": "sent", "device_id": device_id, "command": payload.command}