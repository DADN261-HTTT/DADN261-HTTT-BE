"""Chấm công / nhận ca & giao ca kho lạnh (Mục 22)."""

from __future__ import annotations

import logging
from datetime import datetime, timezone

from fastapi import APIRouter, Depends, HTTPException, Query
from pymysql.err import OperationalError as PyMySQLOperationalError
from sqlalchemy import text
from sqlalchemy.exc import IntegrityError, OperationalError
from sqlalchemy.ext.asyncio import AsyncSession

from app.auth import get_current_user
from app.database import get_session
from app.event_bus import event_bus

logger = logging.getLogger("dadn.attendance")
router = APIRouter(prefix="/api/attendance", tags=["Attendance"])


def _extract_user_id(user: object) -> int:
    if isinstance(user, dict):
        candidates = (user.get(k) for k in ("user_id", "ma_nguoi_dung", "id", "sub"))
    else:
        candidates = (
            getattr(user, k, None) for k in ("user_id", "ma_nguoi_dung", "id", "sub")
        )
    for val in candidates:
        if val is not None:
            try:
                return int(val)
            except (TypeError, ValueError):
                continue
    raise HTTPException(401, "Không xác định được mã người dùng trong token")


def _is_privileged(user: object) -> bool:
    if isinstance(user, dict):
        role = user.get("role")
        perms = set(user.get("permissions") or [])
    else:
        role = getattr(user, "role", None)
        perms = set(getattr(user, "permissions", None) or [])

    if "attendance.manage" in perms or "admin" in perms:
        return True
    if isinstance(role, int):
        return role == 1
    return str(role or "").upper() in {"ADMIN", "QUAN_LY", "CHU_KHO", "MANAGER"}


@router.post("/check-in", status_code=201)
async def check_in(
    user: dict = Depends(get_current_user),
    session: AsyncSession = Depends(get_session),
):
    """Nhận ca mới; chặn 409 nếu đang có ca mở, 403 nếu trigger từ chối phân công."""
    user_id = _extract_user_id(user)

    open_row = (
        await session.execute(
            text(
                """
                SELECT ma_nhat_ki_cham_cong, thoi_gian_nhan_ca
                FROM NhatKiChamCong
                WHERE ma_nguoi_dung = :user_id
                  AND thoi_gian_giao_ca IS NULL
                ORDER BY ma_nhat_ki_cham_cong DESC
                LIMIT 1
                """
            ),
            {"user_id": user_id},
        )
    ).first()
    if open_row is not None:
        raise HTTPException(
            409,
            f"Đang có ca mở (#{open_row.ma_nhat_ki_cham_cong}), cần giao ca trước khi nhận ca mới",
        )

    now_naive = datetime.now(timezone.utc).replace(tzinfo=None)
    try:
        await session.execute(
            text(
                """
                INSERT INTO NhatKiChamCong (ma_nguoi_dung, thoi_gian_nhan_ca, thoi_gian_giao_ca)
                VALUES (:user_id, :check_in_at, NULL)
                """
            ),
            {"user_id": user_id, "check_in_at": now_naive},
        )
        created_row = (
            await session.execute(
                text(
                    """
                    SELECT ma_nhat_ki_cham_cong, thoi_gian_nhan_ca, ca_dang_mo
                    FROM NhatKiChamCong
                    WHERE ma_nguoi_dung = :user_id
                      AND thoi_gian_giao_ca IS NULL
                    ORDER BY ma_nhat_ki_cham_cong DESC
                    LIMIT 1
                    """
                ),
                {"user_id": user_id},
            )
        ).first()
        await session.commit()
    except IntegrityError as exc:
        await session.rollback()
        msg = str(exc.orig or exc)
        if "uq_mot_ca_mo" in msg or "Duplicate entry" in msg:
            raise HTTPException(409, "Đang có ca mở, cần giao ca trước khi nhận ca mới") from exc
        raise HTTPException(400, f"Không thể tạo ca chấm công: {msg}") from exc
    except OperationalError as exc:
        await session.rollback()
        orig = exc.orig
        code = orig.args[0] if isinstance(orig, PyMySQLOperationalError) and orig.args else None
        msg = str(orig or exc)
        if code == 1644 or "phân công" in msg or "phụ trách phòng" in msg:
            raise HTTPException(403, msg) from exc
        logger.exception("Lỗi MySQL khi check-in cho user_id=%s", user_id)
        raise HTTPException(500, "Lỗi cơ sở dữ liệu khi chấm công") from exc

    if created_row is None:
        raise HTTPException(500, "Không đọc lại được bản ghi chấm công vừa tạo")

    shift_id = int(created_row.ma_nhat_ki_cham_cong)
    try:
        await event_bus.publish(
            "attendance.check_in",
            {"shift_id": shift_id, "user_id": user_id, "check_in_at": now_naive.isoformat()},
        )
    except Exception as exc:  # noqa: BLE001 - không làm hỏng giao dịch chấm công đã commit
        logger.warning("Publish attendance.check_in thất bại: %s", exc)

    return {
        "ma_nhat_ki_cham_cong": shift_id,
        "ma_nguoi_dung": user_id,
        "thoi_gian_nhan_ca": created_row.thoi_gian_nhan_ca.isoformat(),
        "ca_dang_mo": created_row.ca_dang_mo,
    }


@router.post("/check-out")
async def check_out(
    user: dict = Depends(get_current_user),
    session: AsyncSession = Depends(get_session),
):
    """Giao ca (đóng ca đang mở gần nhất của người dùng hiện tại)."""
    user_id = _extract_user_id(user)

    open_row = (
        await session.execute(
            text(
                """
                SELECT ma_nhat_ki_cham_cong, thoi_gian_nhan_ca
                FROM NhatKiChamCong
                WHERE ma_nguoi_dung = :user_id
                  AND thoi_gian_giao_ca IS NULL
                ORDER BY ma_nhat_ki_cham_cong DESC
                LIMIT 1
                """
            ),
            {"user_id": user_id},
        )
    ).first()
    if open_row is None:
        raise HTTPException(409, "Không có ca làm việc nào đang mở để giao ca")

    shift_id = int(open_row.ma_nhat_ki_cham_cong)
    now_naive = datetime.now(timezone.utc).replace(tzinfo=None)

    try:
        await session.execute(
            text(
                """
                UPDATE NhatKiChamCong
                SET thoi_gian_giao_ca = :check_out_at
                WHERE ma_nhat_ki_cham_cong = :shift_id
                  AND ma_nguoi_dung = :user_id
                  AND thoi_gian_giao_ca IS NULL
                """
            ),
            {"shift_id": shift_id, "user_id": user_id, "check_out_at": now_naive},
        )
        await session.commit()
    except OperationalError as exc:
        await session.rollback()
        orig = exc.orig
        code = orig.args[0] if isinstance(orig, PyMySQLOperationalError) and orig.args else None
        msg = str(orig or exc)
        if code == 1644:
            raise HTTPException(403, msg) from exc
        logger.exception("Lỗi MySQL khi check-out cho shift_id=%s", shift_id)
        raise HTTPException(500, "Lỗi cơ sở dữ liệu khi giao ca") from exc

    duration_minutes = round(
        max(0.0, (now_naive - open_row.thoi_gian_nhan_ca).total_seconds() / 60.0),
        2,
    )
    try:
        await event_bus.publish(
            "attendance.check_out",
            {
                "shift_id": shift_id,
                "user_id": user_id,
                "check_out_at": now_naive.isoformat(),
                "duration_minutes": duration_minutes,
            },
        )
    except Exception as exc:  # noqa: BLE001
        logger.warning("Publish attendance.check_out thất bại: %s", exc)

    return {
        "ma_nhat_ki_cham_cong": shift_id,
        "ma_nguoi_dung": user_id,
        "thoi_gian_nhan_ca": open_row.thoi_gian_nhan_ca.isoformat(),
        "thoi_gian_giao_ca": now_naive.isoformat(),
        "duration_minutes": duration_minutes,
        "ca_dang_mo": None,
    }


@router.get("")
async def list_attendance(
    ma_nguoi_dung: int | None = Query(default=None),
    chi_ca_mo: bool = Query(default=False),
    from_time: datetime | None = Query(default=None),
    to_time: datetime | None = Query(default=None),
    limit: int = Query(default=50, ge=1, le=200),
    offset: int = Query(default=0, ge=0),
    user: dict = Depends(get_current_user),
    session: AsyncSession = Depends(get_session),
):
    current_user_id = _extract_user_id(user)
    target_user_id = ma_nguoi_dung

    if target_user_id is not None and target_user_id != current_user_id and not _is_privileged(user):
        raise HTTPException(403, "Không có quyền xem chấm công của người dùng khác")
    if target_user_id is None and not _is_privileged(user):
        target_user_id = current_user_id

    conditions: list[str] = []
    params: dict[str, object] = {"limit": limit, "offset": offset}

    if target_user_id is not None:
        conditions.append("ma_nguoi_dung = :user_id")
        params["user_id"] = target_user_id
    if chi_ca_mo:
        conditions.append("thoi_gian_giao_ca IS NULL")
    if from_time is not None:
        conditions.append("thoi_gian_nhan_ca >= :from_time")
        params["from_time"] = from_time.replace(tzinfo=None)
    if to_time is not None:
        conditions.append("thoi_gian_nhan_ca <= :to_time")
        params["to_time"] = to_time.replace(tzinfo=None)

    where_sql = f"WHERE {' AND '.join(conditions)}" if conditions else ""

    total_row = (
        await session.execute(
            text(f"SELECT COUNT(*) AS total FROM NhatKiChamCong {where_sql}"),
            params,
        )
    ).first()
    total = int(total_row.total or 0) if total_row else 0

    rows = (
        await session.execute(
            text(
                f"""
                SELECT
                    ma_nhat_ki_cham_cong,
                    ma_nguoi_dung,
                    thoi_gian_nhan_ca,
                    thoi_gian_giao_ca,
                    ca_dang_mo
                FROM NhatKiChamCong
                {where_sql}
                ORDER BY ma_nhat_ki_cham_cong DESC
                LIMIT :limit OFFSET :offset
                """
            ),
            params,
        )
    ).fetchall()

    return {
        "items": [dict(r._mapping) for r in rows],
        "total": total,
        "limit": limit,
        "offset": offset,
    }