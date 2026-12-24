from collections import defaultdict
from datetime import UTC, datetime, timedelta

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import bindparam, text
from sqlalchemy.ext.asyncio import AsyncSession

from app.auth import get_current_user, get_room_ids
from app.database import get_session

from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import BaseModel, Field
from app.auth import MANAGER, OWNER, get_current_user, get_room_ids

router = APIRouter(prefix="/api", tags=["Storage rooms"])
DASHBOARD_HOURS = 24
VALUE_RULE_CODES = ["CANH_BAO_NGOAI_KHOANG", "BAT_KHI_VUOT_NGUONG_TREN"]


def to_json_row(row) -> dict:
    """Convert a result row to a dict; DATETIME values (stored as UTC) get an explicit UTC timezone."""
    return {
        key: value.replace(tzinfo=UTC) if isinstance(value, datetime) else value for key, value in row.items()
    }


@router.get("/storage-rooms")
async def list_storage_rooms(
    user: dict = Depends(get_current_user),
    session: AsyncSession = Depends(get_session),
):
    """Storage rooms the user can access, with a short summary for the list screen."""
    room_ids = await get_room_ids(session, user)
    if not room_ids:
        return []

    sql = text("""
        SELECT pk.ma_phong_kho, pk.ten_phong_kho, nk.ma_nha_kho, nk.ten_nha_kho,
               COUNT(tb.ma_thiet_bi) AS so_luong_thiet_bi,
               COUNT(CASE WHEN tb.trang_thai_hoat_dong = 'HOAT_DONG' THEN 1 END) AS so_luong_thiet_bi_dang_hoat_dong
        FROM PhongKho pk
        JOIN NhaKho nk ON nk.ma_nha_kho = pk.ma_nha_kho
        LEFT JOIN ThietBiIot tb
               ON tb.ma_phong_kho = pk.ma_phong_kho
              AND tb.trang_thai_hoat_dong <> 'NGUNG_SU_DUNG'
        WHERE pk.ma_phong_kho IN :room_ids
        GROUP BY pk.ma_phong_kho, pk.ten_phong_kho, nk.ma_nha_kho, nk.ten_nha_kho
        ORDER BY pk.ma_phong_kho
    """).bindparams(bindparam("room_ids", expanding=True))
    rows = (await session.execute(sql, {"room_ids": room_ids})).mappings().all()
    return [to_json_row(row) for row in rows]


@router.get("/storage-rooms/{room_id}/readings")
async def get_room_readings(
    room_id: int,
    user: dict = Depends(get_current_user),
    session: AsyncSession = Depends(get_session),
):
    """Dashboard phòng: thông tin phòng; mỗi cảm biến kèm ngưỡng và toàn bộ bản ghi thô
    trong 24 giờ gần nhất (cũ trước, mới sau). Trạng thái thiết bị lấy ở /storage-rooms/{room_id}/devices."""
    if room_id not in await get_room_ids(session, user):
        raise HTTPException(404, "Storage room not found")

    end = datetime.now(UTC).replace(tzinfo=None, microsecond=0)
    start = end - timedelta(hours=DASHBOARD_HOURS)

    room_sql = text("""
        SELECT pk.ma_phong_kho, pk.ten_phong_kho, pk.vi_tri_phong_kho, pk.thong_tin_phong_kho,
               nk.ma_nha_kho, nk.ten_nha_kho
        FROM PhongKho pk
        JOIN NhaKho nk ON nk.ma_nha_kho = pk.ma_nha_kho
        WHERE pk.ma_phong_kho = :room_id
    """)
    room = (await session.execute(room_sql, {"room_id": room_id})).mappings().one()

    sensor_sql = text("""
        SELECT tb.ma_thiet_bi, tb.ten_thiet_bi, pl.ten_phan_loai, pl.don_vi_do
        FROM ThietBiIot tb
        JOIN PhanLoaiThietBi pl ON pl.ma_phan_loai_thiet_bi = tb.ma_phan_loai
        WHERE tb.ma_phong_kho = :room_id
          AND tb.trang_thai_hoat_dong <> 'NGUNG_SU_DUNG'
          AND pl.don_vi_do IS NOT NULL
        ORDER BY tb.ma_phan_loai, tb.ma_thiet_bi
    """)
    sensor_rows = (await session.execute(sensor_sql, {"room_id": room_id})).mappings()
    sensors = [to_json_row(row) for row in sensor_rows]
    sensor_ids = [sensor["ma_thiet_bi"] for sensor in sensors]

    thresholds: dict[int, list] = defaultdict(list)
    readings: dict[int, list] = defaultdict(list)

    if sensor_ids:
        rule_sql = text("""
            SELECT tl.ma_thiet_bi, r.ma_rule, r.ten_rule, r.gioi_han_tren, r.gioi_han_duoi
            FROM ThietLapRule tl
            JOIN RuleEngine r ON r.ma_rule = tl.ma_rule
            WHERE tl.ma_thiet_bi IN :sensor_ids AND r.ma_xu_ly IN :rule_codes
            ORDER BY tl.ma_thiet_bi, r.ma_rule
        """).bindparams(bindparam("sensor_ids", expanding=True), bindparam("rule_codes", expanding=True))
        rule_rows = await session.execute(
            rule_sql, {"sensor_ids": sensor_ids, "rule_codes": VALUE_RULE_CODES}
        )
        for row in rule_rows.mappings():
            item = dict(row)
            thresholds[item.pop("ma_thiet_bi")].append(item)
        
        reading_sql = text("""
            SELECT ma_thiet_bi, thoi_gian_ghi, gia_tri_thong_so
            FROM BangGhiDuLieu
            WHERE ma_thiet_bi IN :sensor_ids AND thoi_gian_ghi >= :start AND thoi_gian_ghi <= :end
            ORDER BY ma_thiet_bi, thoi_gian_ghi
        """).bindparams(bindparam("sensor_ids", expanding=True))
        params = {"sensor_ids": sensor_ids, "start": start, "end": end}
        for row in (await session.execute(reading_sql, params)).mappings():
            item = to_json_row(row)
            readings[item.pop("ma_thiet_bi")].append(item)

    for sensor in sensors:
        sensor["nguong"] = thresholds[sensor["ma_thiet_bi"]]
        sensor["ban_ghi"] = readings[sensor["ma_thiet_bi"]]

    return {
        **to_json_row(room),
        "start": start.replace(tzinfo=UTC),
        "end": end.replace(tzinfo=UTC),
        "thiet_bi": sensors,
    }


class StorageRoomCreate(BaseModel):
    ma_nha_kho: int
    ma_nguoi_quan_ly: int
    ten_phong_kho: str = Field(..., min_length=1, max_length=100)
    vi_tri_phong_kho: str | None = Field(default=None, max_length=255)
    thong_tin_phong_kho: str | None = Field(default=None, max_length=255)  # gồm loại thực phẩm


class StorageRoomUpdate(BaseModel):
    ma_nguoi_quan_ly: int | None = None
    ten_phong_kho: str | None = Field(default=None, min_length=1, max_length=100)
    vi_tri_phong_kho: str | None = Field(default=None, max_length=255)
    thong_tin_phong_kho: str | None = Field(default=None, max_length=255)


async def _validate_manager(session: AsyncSession, manager_id: int) -> None:
    row = (
        await session.execute(
            text("SELECT ma_vai_tro, trang_thai_tai_khoan FROM NguoiDung WHERE ma_nguoi_dung = :id"),
            {"id": manager_id},
        )
    ).first()
    if row is None:
        raise HTTPException(400, "Người quản lý không tồn tại")
    if row.ma_vai_tro != MANAGER:
        raise HTTPException(400, "Người phụ trách phòng kho phải có vai trò Quản lý kho")
    if row.trang_thai_tai_khoan == "BI_KHOA":
        raise HTTPException(400, "Tài khoản người quản lý đang bị khóa")


@router.get("/storage-rooms/{room_id}")
async def get_storage_room(
    room_id: int,
    user: dict = Depends(get_current_user),
    session: AsyncSession = Depends(get_session),
):
    """Chi tiết một phòng kho."""
    if room_id not in await get_room_ids(session, user):
        raise HTTPException(404, "Không tìm thấy phòng kho")

    row = (
        await session.execute(
            text("""
                SELECT pk.ma_phong_kho, pk.ma_nha_kho, nk.ten_nha_kho,
                       pk.ma_nguoi_quan_ly, nd.ten_nguoi_dung AS ten_nguoi_quan_ly,
                       pk.ten_phong_kho, pk.vi_tri_phong_kho, pk.thong_tin_phong_kho
                FROM PhongKho pk
                JOIN NhaKho nk ON nk.ma_nha_kho = pk.ma_nha_kho
                JOIN NguoiDung nd ON nd.ma_nguoi_dung = pk.ma_nguoi_quan_ly
                WHERE pk.ma_phong_kho = :id
            """),
            {"id": room_id},
        )
    ).mappings().one()
    return dict(row)


@router.post("/storage-rooms", status_code=status.HTTP_201_CREATED)
async def create_storage_room(
    body: StorageRoomCreate,
    user: dict = Depends(get_current_user),
    session: AsyncSession = Depends(get_session),
):
    """Chỉ Chủ doanh nghiệp được tạo phòng kho trong nhà kho mình sở hữu."""
    if user["role"] != OWNER:
        raise HTTPException(403, "Chỉ chủ doanh nghiệp mới có quyền tạo phòng kho")

    wh = (
        await session.execute(
            text("SELECT ma_nha_kho FROM NhaKho WHERE ma_nha_kho = :wid AND ma_chu_doanh_nghiep = :uid"),
            {"wid": body.ma_nha_kho, "uid": user["user_id"]},
        )
    ).first()
    if wh is None:
        raise HTTPException(404, "Không tìm thấy nhà kho")

    await _validate_manager(session, body.ma_nguoi_quan_ly)

    result = await session.execute(
        text("""
            INSERT INTO PhongKho (ma_nguoi_quan_ly, ma_nha_kho, ten_phong_kho, vi_tri_phong_kho, thong_tin_phong_kho)
            VALUES (:mgr, :wid, :ten, :vi_tri, :thong_tin)
        """),
        {
            "mgr": body.ma_nguoi_quan_ly,
            "wid": body.ma_nha_kho,
            "ten": body.ten_phong_kho.strip(),
            "vi_tri": body.vi_tri_phong_kho.strip() if body.vi_tri_phong_kho else None,
            "thong_tin": body.thong_tin_phong_kho.strip() if body.thong_tin_phong_kho else None,
        },
    )
    await session.commit()
    new_id = result.lastrowid

    row = (
        await session.execute(
            text("""
                SELECT ma_phong_kho, ma_nha_kho, ma_nguoi_quan_ly,
                       ten_phong_kho, vi_tri_phong_kho, thong_tin_phong_kho
                FROM PhongKho
                WHERE ma_phong_kho = :id
            """),
            {"id": new_id},
        )
    ).mappings().one()
    return dict(row)


@router.put("/storage-rooms/{room_id}")
async def update_storage_room(
    room_id: int,
    body: StorageRoomUpdate,
    user: dict = Depends(get_current_user),
    session: AsyncSession = Depends(get_session),
):
    """Chủ doanh nghiệp sửa được mọi trường; Quản lý kho chỉ sửa thông tin phòng mình phụ trách."""
    if user["role"] not in (OWNER, MANAGER):
        raise HTTPException(403, "Bạn không có quyền cập nhật phòng kho")

    if room_id not in await get_room_ids(session, user):
        raise HTTPException(404, "Không tìm thấy phòng kho")

    updates = body.model_dump(exclude_unset=True)
    if not updates:
        raise HTTPException(400, "Không có trường nào để cập nhật")

    if "ma_nguoi_quan_ly" in updates:
        if user["role"] != OWNER:
            raise HTTPException(403, "Chỉ chủ doanh nghiệp mới được đổi người quản lý phòng kho")
        await _validate_manager(session, updates["ma_nguoi_quan_ly"])

    set_clauses = ", ".join(f"{col} = :{col}" for col in updates)
    params = {k: v.strip() if isinstance(v, str) else v for k, v in updates.items()}
    params["id"] = room_id

    await session.execute(text(f"UPDATE PhongKho SET {set_clauses} WHERE ma_phong_kho = :id"), params)
    await session.commit()

    row = (
        await session.execute(
            text("""
                SELECT ma_phong_kho, ma_nha_kho, ma_nguoi_quan_ly,
                       ten_phong_kho, vi_tri_phong_kho, thong_tin_phong_kho
                FROM PhongKho
                WHERE ma_phong_kho = :id
            """),
            {"id": room_id},
        )
    ).mappings().one()
    return dict(row)


@router.delete("/storage-rooms/{room_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_storage_room(
    room_id: int,
    user: dict = Depends(get_current_user),
    session: AsyncSession = Depends(get_session),
):
    """Chặn xóa phòng kho nếu vẫn còn thiết bị (UC01-E2) hoặc nhân viên được phân công."""
    if user["role"] != OWNER:
        raise HTTPException(403, "Chỉ chủ doanh nghiệp mới có quyền xóa phòng kho")

    if room_id not in await get_room_ids(session, user):
        raise HTTPException(404, "Không tìm thấy phòng kho")

    device_count = (
        await session.execute(
            text("SELECT COUNT(*) FROM ThietBiIot WHERE ma_phong_kho = :id"),
            {"id": room_id},
        )
    ).scalar_one()
    if device_count > 0:
        raise HTTPException(409, "Không thể xóa phòng kho vì vẫn còn thiết bị được gán")

    staff_count = (
        await session.execute(
            text("SELECT COUNT(*) FROM NhanVienLamViec WHERE ma_phong_kho = :id"),
            {"id": room_id},
        )
    ).scalar_one()
    if staff_count > 0:
        raise HTTPException(409, "Không thể xóa phòng kho vì vẫn còn nhân viên được phân công")

    await session.execute(text("DELETE FROM PhongKho WHERE ma_phong_kho = :id"), {"id": room_id})
    await session.commit()