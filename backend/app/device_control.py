"""API điều khiển thiết bị (nhiệm vụ 10, UC09)."""

from typing import Literal

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, ConfigDict
from sqlalchemy.ext.asyncio import AsyncSession

from app.auth import get_current_user,can_control_devices
from app.command_service import CommandError, execute_command
from app.database import get_session
from app.devices import get_device

router = APIRouter(prefix="/api/devices", tags=["Device Control"])


class CommandRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    gia_tri: Literal[0, 1]  # 1 = bật, 0 = tắt


@router.post("/{device_id}/commands")
async def send_device_command(
    device_id: int,
    body: CommandRequest,
    user: dict = Depends(get_current_user),
    session: AsyncSession = Depends(get_session),
):
    """Mọi vai trò điều khiển được thiết bị trong phạm vi của mình; ngoài phạm vi trả 404."""
    await get_device(session, user, device_id)

    if not await can_control_devices(session, user):
        raise HTTPException(403, "Check in before controlling devices")
    
    try:
        result = await execute_command(session, device_id, body.gia_tri, user_id=user["user_id"])
    except CommandError as exc:
        raise HTTPException(exc.status_code, exc.detail) from exc
    return {"ma_thiet_bi": device_id, "gia_tri": body.gia_tri, "ket_qua": result}
