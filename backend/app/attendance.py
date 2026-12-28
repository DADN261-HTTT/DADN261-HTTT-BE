"""Chấm công: nhận ca, giao ca, xem lịch sử ca (nhiệm vụ 22, UC12, UC07)."""

from datetime import UTC, datetime

from fastapi import APIRouter, Depends, HTTPException, Query, status
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import bindparam, text
from sqlalchemy.exc import IntegrityError, OperationalError
from sqlalchemy.ext.asyncio import AsyncSession

from app.auth import OWNER, get_current_user
from app.auth_security import verify_password
from app.database import get_session
from app.event_bus import event_bus
from app.users import _get_subordinate_ids

router = APIRouter(prefix="/api/attendance", tags=["Attendance"])


class PasswordConfirm(BaseModel):
    model_config = ConfigDict(extra="forbid")
    mat_khau: str = Field(min_length=1, max_length=100)


def _now() -> datetime:
    return datetime.now(UTC).replace(tzinfo=None)


def _iso(value: datetime | None) -> str | None:
    return value.replace(tzinfo=UTC).isoformat() if value else None


def _shift_json(row) -> dict:
    return {
        "ma_nhat_ki_cham_cong": row.ma_nhat_ki_cham_cong,
        "ma_nguoi_dung": row.ma_nguoi_dung,
        "ten_nguoi_dung": row.ten_nguoi_dung,
        "thoi_gian_nhan_ca": _iso(row.thoi_gian_nhan_ca),
        "thoi_gian_giao_ca": _iso(row.thoi_gian_giao_ca),
        "dang_mo": row.thoi_gian_giao_ca is None,
    }


async def _check_password(session: AsyncSession, user_id: int, raw_password: str) -> None:
    """xác thực lại mật khẩu khi nhận/giao ca. Trả 400 (không phải 401) để frontend không đăng xuất."""
    hashed = (
        await session.execute(
            text("SELECT mat_khau FROM NguoiDung WHERE ma_nguoi_dung = :id"), {"id": user_id}
        )
    ).scalar()
    if not hashed or not verify_password(raw_password, hashed):
        raise HTTPException(400, "Incorrect password")


async def _get_open_shift(session: AsyncSession, user_id: int):
    return (
        await session.execute(
            text("""
                SELECT cc.ma_nhat_ki_cham_cong, cc.ma_nguoi_dung, nd.ten_nguoi_dung,
                       cc.thoi_gian_nhan_ca, cc.thoi_gian_giao_ca
                FROM NhatKiChamCong cc JOIN NguoiDung nd ON nd.ma_nguoi_dung = cc.ma_nguoi_dung
                WHERE cc.ma_nguoi_dung = :id AND cc.thoi_gian_giao_ca IS NULL
                LIMIT 1
            """),
            {"id": user_id},
        )
    ).first()


@router.post("/check-in", status_code=status.HTTP_201_CREATED)
async def check_in(
    body: PasswordConfirm,
    user: dict = Depends(get_current_user),
    session: AsyncSession = Depends(get_session),
):
    """Nhận ca: nhân viên được phân công phòng hoặc quản lý đang phụ trách phòng (trigger V2)."""
    if user["role"] == OWNER:
        raise HTTPException(403, "Only assigned staff or room managers can check in")
    await _check_password(session, user["user_id"], body.mat_khau)
    
    if await _get_open_shift(session, user["user_id"]):
        raise HTTPException(409, "A shift is already open")
    try:
        await session.execute(
            text("INSERT INTO NhatKiChamCong (ma_nguoi_dung, thoi_gian_nhan_ca) VALUES (:id, :now)"),
            {"id": user["user_id"], "now": _now()},
        )
        await session.commit()
    except IntegrityError as exc:  # uq_mot_ca_mo: hai yêu cầu nhận ca cùng lúc (UC12-E3)
        await session.rollback()
        raise HTTPException(409, "A shift is already open") from exc
    except OperationalError as exc:  # trigger từ chối: chưa được phân công phòng nào
        await session.rollback()
        if exc.orig and exc.orig.args and exc.orig.args[0] == 1644:
            raise HTTPException(403, "Only assigned staff or room managers can check in") from exc
        raise
    shift = _shift_json(await _get_open_shift(session, user["user_id"]))
    await event_bus.publish("attendance.checked_in", shift)
    return shift


@router.post("/check-out")
async def check_out(
    body: PasswordConfirm,
    user: dict = Depends(get_current_user),
    session: AsyncSession = Depends(get_session),
):
    """Giao ca đang mở của người gọi."""
    await _check_password(session, user["user_id"], body.mat_khau)
    shift = await _get_open_shift(session, user["user_id"])
    if shift is None:
        raise HTTPException(409, "No open shift")
    await session.execute(
        text("UPDATE NhatKiChamCong SET thoi_gian_giao_ca = :now WHERE ma_nhat_ki_cham_cong = :shift_id"),
        {"now": _now(), "shift_id": shift.ma_nhat_ki_cham_cong},
    )
    await session.commit()
    closed = (
        await session.execute(
            text("""
                SELECT cc.ma_nhat_ki_cham_cong, cc.ma_nguoi_dung, nd.ten_nguoi_dung,
                       cc.thoi_gian_nhan_ca, cc.thoi_gian_giao_ca
                FROM NhatKiChamCong cc JOIN NguoiDung nd ON nd.ma_nguoi_dung = cc.ma_nguoi_dung
                WHERE cc.ma_nhat_ki_cham_cong = :shift_id
            """),
            {"shift_id": shift.ma_nhat_ki_cham_cong},
        )
    ).one()
    result = _shift_json(closed)
    await event_bus.publish("attendance.checked_out", result)
    return result


@router.get("")
async def list_shifts(
    ma_nguoi_dung: int | None = Query(default=None),
    chi_ca_mo: bool = Query(default=False),
    start: datetime | None = Query(default=None),
    end: datetime | None = Query(default=None),
    limit: int = Query(default=50, ge=1, le=200),
    offset: int = Query(default=0, ge=0),
    user: dict = Depends(get_current_user),
    session: AsyncSession = Depends(get_session),
):
    """Lịch sử ca của chính mình và của cấp dưới (UC07). Người ngoài phạm vi trả 404."""
    allowed = [user["user_id"], *await _get_subordinate_ids(session, user)]
    if ma_nguoi_dung is not None:
        if ma_nguoi_dung not in allowed:
            raise HTTPException(404, "User not found")
        allowed = [ma_nguoi_dung]
    if start and end and start > end:
        raise HTTPException(400, "start must be before end")

    where = ["cc.ma_nguoi_dung IN :ids"]
    params: dict = {"ids": allowed, "limit": limit, "offset": offset}
    if chi_ca_mo:
        where.append("cc.thoi_gian_giao_ca IS NULL")
    if start:
        where.append("cc.thoi_gian_nhan_ca >= :start")
        params["start"] = start.astimezone(UTC).replace(tzinfo=None) if start.tzinfo else start
    if end:
        where.append("cc.thoi_gian_nhan_ca <= :end")
        params["end"] = end.astimezone(UTC).replace(tzinfo=None) if end.tzinfo else end
    where_sql = " AND ".join(where)  # chỉ ghép các đoạn SQL cố định ở trên

    total = (
        await session.execute(
            text(f"SELECT COUNT(*) FROM NhatKiChamCong cc WHERE {where_sql}").bindparams(
                bindparam("ids", expanding=True)
            ),
            params,
        )
    ).scalar()
    rows = (
        await session.execute(
            text(f"""
                SELECT cc.ma_nhat_ki_cham_cong, cc.ma_nguoi_dung, nd.ten_nguoi_dung,
                       cc.thoi_gian_nhan_ca, cc.thoi_gian_giao_ca
                FROM NhatKiChamCong cc JOIN NguoiDung nd ON nd.ma_nguoi_dung = cc.ma_nguoi_dung
                WHERE {where_sql}
                ORDER BY cc.thoi_gian_nhan_ca DESC, cc.ma_nhat_ki_cham_cong DESC
                LIMIT :limit OFFSET :offset
            """).bindparams(bindparam("ids", expanding=True)),
            params,
        )
    ).all()
    return {"items": [_shift_json(row) for row in rows], "total": total, "limit": limit, "offset": offset}