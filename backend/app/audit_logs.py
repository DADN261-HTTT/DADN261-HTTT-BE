"""Tra cứu nhật kí thao tác (nhiệm vụ 20, UC06, UC07).

Nhật kí chấm công: GET /api/attendance (nhiệm vụ 22). Nhật kí cảnh báo: GET /api/alerts (nhiệm vụ 18).
- Phạm vi theo phòng: chỉ thấy nhật kí của thiết bị thuộc phòng mình được xem (get_room_ids).
- Lọc theo phòng, thiết bị, người ngoài phạm vi trả 404 như các API khác.
- Lọc theo người (UC07): chỉ chính mình hoặc cấp dưới.
"""

from datetime import UTC, datetime
from typing import Any, Literal

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import Row, bindparam, text
from sqlalchemy.ext.asyncio import AsyncSession

from app.auth import get_current_user, get_room_ids
from app.database import get_session
from app.users import _get_subordinate_ids

router = APIRouter(prefix="/api/audit-logs", tags=["Audit Logs"])

ActorType = Literal["NGUOI_DUNG", "LICH_TRINH", "RULE"]
# BO_QUA: mốc lịch trình không cần gửi lệnh (V10)
OperationResult = Literal["THANH_CONG", "THAT_BAI", "HET_THOI_GIAN", "BO_QUA"]

OPERATION_SELECT = """
    SELECT tt.ma_nhat_ki_thao_tac, tt.thoi_gian_ghi,
           tt.ma_thiet_bi, tb.ten_thiet_bi, tb.ma_phong_kho, pk.ten_phong_kho,
           tt.ma_nguoi_dung, nd.ten_nguoi_dung, tt.ma_lich_trinh, lt.ten_lich_trinh, tt.ma_rule, r.ten_rule,
           tt.ma_thao_tac, pt.ten_phan_loai_thao_tac, tt.thong_so_goc, tt.thong_so_moi, tt.ket_qua_thao_tac,
           tt.ghi_chu
    FROM NhatKiThaoTac tt
    JOIN ThietBiIot tb ON tb.ma_thiet_bi = tt.ma_thiet_bi
    JOIN PhongKho pk ON pk.ma_phong_kho = tb.ma_phong_kho
    JOIN PhanLoaiThaoTac pt ON pt.ma_phan_loai_thao_tac = tt.ma_thao_tac
    LEFT JOIN NguoiDung nd ON nd.ma_nguoi_dung = tt.ma_nguoi_dung
    LEFT JOIN LichTrinhTuDong lt ON lt.ma_lich_trinh = tt.ma_lich_trinh
    LEFT JOIN RuleEngine r ON r.ma_rule = tt.ma_rule
"""

# Chỉ ghép các đoạn SQL cố định này, giá trị luôn đi qua tham số
ACTOR_CONDITIONS = {
    "NGUOI_DUNG": "tt.ma_nguoi_dung IS NOT NULL",
    "LICH_TRINH": "tt.ma_lich_trinh IS NOT NULL",
    "RULE": "tt.ma_rule IS NOT NULL",
}


def to_utc(value: datetime) -> datetime:
    """Thời gian lọc từ query string về UTC không kèm múi giờ (cách CSDL lưu)."""
    return value.astimezone(UTC).replace(tzinfo=None) if value.tzinfo else value


def iso(value: datetime | None) -> str | None:
    return value.replace(tzinfo=UTC).isoformat() if value else None


def operation_json(row: Row) -> dict[str, Any]:
    if row.ma_nguoi_dung is not None:
        actor, actor_name = "NGUOI_DUNG", row.ten_nguoi_dung
    elif row.ma_lich_trinh is not None:
        actor, actor_name = "LICH_TRINH", row.ten_lich_trinh
    else:
        actor, actor_name = "RULE", row.ten_rule
    return {
        "ma_nhat_ki_thao_tac": row.ma_nhat_ki_thao_tac,
        "thoi_gian_ghi": iso(row.thoi_gian_ghi),
        "ma_thiet_bi": row.ma_thiet_bi,
        "ten_thiet_bi": row.ten_thiet_bi,
        "ma_phong_kho": row.ma_phong_kho,
        "ten_phong_kho": row.ten_phong_kho,
        "tac_nhan": actor,
        "ten_tac_nhan": actor_name,
        "ma_nguoi_dung": row.ma_nguoi_dung,
        "ma_lich_trinh": row.ma_lich_trinh,
        "ma_rule": row.ma_rule,
        "ma_thao_tac": row.ma_thao_tac,
        "ten_thao_tac": row.ten_phan_loai_thao_tac,
        "thong_so_goc": row.thong_so_goc,
        "thong_so_moi": row.thong_so_moi,
        "ket_qua_thao_tac": row.ket_qua_thao_tac,
        "ghi_chu": row.ghi_chu,  # lý do của dòng BO_QUA
    }


async def check_room_and_device(
    session: AsyncSession, rooms: list[int], room_id: int | None, device_id: int | None
) -> None:
    """Phòng, thiết bị dùng để lọc phải nằm trong phạm vi; ngoài phạm vi trả 404."""
    if room_id is not None and room_id not in rooms:
        raise HTTPException(404, "Storage room not found")
    if device_id is not None:
        device_room = (
            await session.execute(
                text("SELECT ma_phong_kho FROM ThietBiIot WHERE ma_thiet_bi = :id"), {"id": device_id}
            )
        ).scalar()
        if device_room not in rooms:
            raise HTTPException(404, "Device not found")


async def check_user_in_scope(session: AsyncSession, user: dict, user_id: int) -> None:
    """UC07: chỉ lọc theo chính mình hoặc cấp dưới."""
    if user_id != user["user_id"] and user_id not in await _get_subordinate_ids(session, user):
        raise HTTPException(404, "User not found")


@router.get("/operations")
async def list_operations(
    ma_phong_kho: int | None = Query(default=None),
    ma_thiet_bi: int | None = Query(default=None),
    ma_nguoi_dung: int | None = Query(default=None, description="Người thực hiện: chính mình hoặc cấp dưới"),
    tac_nhan: ActorType | None = Query(default=None),
    ma_thao_tac: int | None = Query(default=None, description="1 Bật, 2 Tắt, 3 Đặt giá trị"),
    ket_qua: OperationResult | None = Query(default=None),
    start: datetime | None = Query(default=None),
    end: datetime | None = Query(default=None),
    limit: int = Query(default=50, ge=1, le=200),
    offset: int = Query(default=0, ge=0),
    user: dict = Depends(get_current_user),
    session: AsyncSession = Depends(get_session),
):
    """Nhật kí lệnh điều khiển (người dùng, lịch trình, rule), mới nhất trước.
    Dòng BO_QUA: mốc lịch trình không cần gửi lệnh, lý do trong ghi_chu."""
    rooms = await get_room_ids(session, user)
    await check_room_and_device(session, rooms, ma_phong_kho, ma_thiet_bi)
    if ma_nguoi_dung is not None:
        await check_user_in_scope(session, user, ma_nguoi_dung)
    if start and end and start > end:
        raise HTTPException(400, "start must be before end")
    if not rooms:
        return {"items": [], "total": 0, "limit": limit, "offset": offset}

    where = ["tb.ma_phong_kho IN :rooms"]
    params: dict[str, Any] = {"rooms": rooms, "limit": limit, "offset": offset}
    filters = {
        "tb.ma_phong_kho = :room_id": ("room_id", ma_phong_kho),
        "tt.ma_thiet_bi = :device_id": ("device_id", ma_thiet_bi),
        "tt.ma_nguoi_dung = :user_id": ("user_id", ma_nguoi_dung),
        "tt.ma_thao_tac = :action": ("action", ma_thao_tac),
        "tt.ket_qua_thao_tac = :result": ("result", ket_qua),
        "tt.thoi_gian_ghi >= :start": ("start", start and to_utc(start)),
        "tt.thoi_gian_ghi <= :end": ("end", end and to_utc(end)),
    }
    for condition, (name, value) in filters.items():
        if value is not None:
            where.append(condition)
            params[name] = value
    if tac_nhan:
        where.append(ACTOR_CONDITIONS[tac_nhan])
    where_sql = " AND ".join(where)

    total = (
        await session.execute(
            text(f"""
                SELECT COUNT(*) FROM NhatKiThaoTac tt
                JOIN ThietBiIot tb ON tb.ma_thiet_bi = tt.ma_thiet_bi
                WHERE {where_sql}
            """).bindparams(bindparam("rooms", expanding=True)),
            params,
        )
    ).scalar()
    rows = (
        await session.execute(
            text(f"""
                {OPERATION_SELECT}
                WHERE {where_sql}
                ORDER BY tt.thoi_gian_ghi DESC, tt.ma_nhat_ki_thao_tac DESC
                LIMIT :limit OFFSET :offset
            """).bindparams(bindparam("rooms", expanding=True)),
            params,
        )
    ).all()
    return {"items": [operation_json(row) for row in rows], "total": total, "limit": limit, "offset": offset}