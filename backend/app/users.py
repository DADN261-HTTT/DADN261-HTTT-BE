import bcrypt
from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import BaseModel, Field
from sqlalchemy import bindparam, text
from sqlalchemy.ext.asyncio import AsyncSession

from app.auth import MANAGER, OPERATOR, OWNER, get_current_user, get_room_ids
from app.database import get_session

router = APIRouter(prefix="/api", tags=["Users & Roles"])


def hash_password(raw_password: str) -> str:
    return bcrypt.hashpw(raw_password.encode("utf-8"), bcrypt.gensalt()).decode("utf-8")


class UserCreate(BaseModel):
    ten_nguoi_dung: str = Field(..., min_length=1, max_length=100)
    thong_tin_dang_nhap: str = Field(..., min_length=3, max_length=50)
    mat_khau: str = Field(..., min_length=6, max_length=100)
    ma_vai_tro: int = Field(..., ge=MANAGER, le=OPERATOR)  # 2 = Quản lý kho, 3 = Nhân viên vận hành
    ds_ma_phong_kho: list[int] = Field(default_factory=list)  # UC02-A1: cấp phạm vi khi tạo (cho Nhân viên)


class UserUpdate(BaseModel):
    ten_nguoi_dung: str | None = Field(default=None, min_length=1, max_length=100)
    ma_vai_tro: int | None = Field(default=None, ge=MANAGER, le=OPERATOR)
    ds_ma_phong_kho: list[int] | None = None  # chỉ áp dụng cho Nhân viên vận hành


class PasswordReset(BaseModel):
    mat_khau_moi: str = Field(..., min_length=6, max_length=100)


async def _get_subordinate_ids(session: AsyncSession, user: dict) -> list[int]:
    """UC07: Danh sách mã người dùng cấp dưới trong phạm vi của người gọi."""
    if user["role"] == OWNER:
        # Quản lý phòng kho thuộc nhà kho của Chủ DN + Nhân viên làm việc trong các phòng đó
        sql = """
            SELECT DISTINCT uid FROM (
                SELECT pk.ma_nguoi_quan_ly AS uid
                FROM PhongKho pk
                JOIN NhaKho nk ON nk.ma_nha_kho = pk.ma_nha_kho
                WHERE nk.ma_chu_doanh_nghiep = :id
                UNION
                SELECT nv.ma_nhan_vien AS uid
                FROM NhanVienLamViec nv
                JOIN PhongKho pk ON pk.ma_phong_kho = nv.ma_phong_kho
                JOIN NhaKho nk ON nk.ma_nha_kho = pk.ma_nha_kho
                WHERE nk.ma_chu_doanh_nghiep = :id
            ) sub
        """
    elif user["role"] == MANAGER:
        # Nhân viên làm việc tại các phòng kho do Quản lý này phụ trách
        sql = """
            SELECT DISTINCT nv.ma_nhan_vien
            FROM NhanVienLamViec nv
            JOIN PhongKho pk ON pk.ma_phong_kho = nv.ma_phong_kho
            WHERE pk.ma_nguoi_quan_ly = :id
        """
    else:
        return []

    rows = await session.execute(text(sql), {"id": user["user_id"]})
    return sorted(rows.scalars().all())


async def _validate_rooms_in_scope(session: AsyncSession, user: dict, room_ids: list[int]) -> None:
    if not room_ids:
        return
    allowed = set(await get_room_ids(session, user))
    invalid = set(room_ids) - allowed
    if invalid:
        raise HTTPException(400, f"Phòng kho không hợp lệ hoặc ngoài phạm vi: {sorted(invalid)}")


@router.get("/roles")
async def list_roles(
    _: dict = Depends(get_current_user),
    session: AsyncSession = Depends(get_session),
):
    """Danh sách vai trò trong hệ thống."""
    rows = (
        await session.execute(
            text("SELECT ma_vai_tro, ten_vai_tro, thong_tin_mo_ta FROM VaiTro ORDER BY ma_vai_tro")
        )
    ).mappings().all()
    return [dict(r) for r in rows]


@router.get("/users")
async def list_subordinates(
    user: dict = Depends(get_current_user),
    session: AsyncSession = Depends(get_session),
):
    """UC07: Danh sách nhân viên cấp dưới thuộc phạm vi quản lý."""
    if user["role"] == OPERATOR:
        raise HTTPException(403, "Nhân viên vận hành không có quyền xem danh sách nhân sự")

    sub_ids = await _get_subordinate_ids(session, user)
    if not sub_ids:
        return []

    sql = text("""
        SELECT nd.ma_nguoi_dung, nd.ten_nguoi_dung, nd.thong_tin_dang_nhap,
               nd.trang_thai_tai_khoan, nd.ma_vai_tro, vt.ten_vai_tro
        FROM NguoiDung nd
        JOIN VaiTro vt ON vt.ma_vai_tro = nd.ma_vai_tro
        WHERE nd.ma_nguoi_dung IN :ids
        ORDER BY nd.ma_vai_tro, nd.ma_nguoi_dung
    """).bindparams(bindparam("ids", expanding=True))
    rows = (await session.execute(sql, {"ids": sub_ids})).mappings().all()
    return [dict(r) for r in rows]


@router.get("/users/{target_id}")
async def get_user_detail(
    target_id: int,
    user: dict = Depends(get_current_user),
    session: AsyncSession = Depends(get_session),
):
    """Chi tiết một nhân viên cấp dưới kèm phạm vi phòng kho."""
    if target_id != user["user_id"] and target_id not in await _get_subordinate_ids(session, user):
        raise HTTPException(404, "Không tìm thấy người dùng")

    row = (
        await session.execute(
            text("""
                SELECT nd.ma_nguoi_dung, nd.ten_nguoi_dung, nd.thong_tin_dang_nhap,
                       nd.trang_thai_tai_khoan, nd.ma_vai_tro, vt.ten_vai_tro
                FROM NguoiDung nd
                JOIN VaiTro vt ON vt.ma_vai_tro = nd.ma_vai_tro
                WHERE nd.ma_nguoi_dung = :id
            """),
            {"id": target_id},
        )
    ).mappings().first()
    if row is None:
        raise HTTPException(404, "Không tìm thấy người dùng")

    room_ids = await get_room_ids(session, {"user_id": target_id, "role": row["ma_vai_tro"]})
    return {**dict(row), "ds_ma_phong_kho": room_ids}


@router.post("/users", status_code=status.HTTP_201_CREATED)
async def create_user(
    body: UserCreate,
    user: dict = Depends(get_current_user),
    session: AsyncSession = Depends(get_session),
):
    """Tạo tài khoản mới và cấp phạm vi phòng kho (UC02-A1)."""
    if user["role"] != OWNER:
        raise HTTPException(403, "Chỉ chủ doanh nghiệp mới có quyền tạo tài khoản")

    exists = (
        await session.execute(
            text("SELECT 1 FROM NguoiDung WHERE thong_tin_dang_nhap = :login"),
            {"login": body.thong_tin_dang_nhap.strip()},
        )
    ).first()
    if exists:
        raise HTTPException(409, "Thông tin đăng nhập đã tồn tại")

    if body.ds_ma_phong_kho:
        if body.ma_vai_tro != OPERATOR:
            raise HTTPException(
                400,
                "Chỉ gán ds_ma_phong_kho khi tạo Nhân viên vận hành; Quản lý kho được gán trực tiếp ở phòng kho",
            )
        await _validate_rooms_in_scope(session, user, body.ds_ma_phong_kho)

    result = await session.execute(
        text("""
            INSERT INTO NguoiDung (ten_nguoi_dung, thong_tin_dang_nhap, mat_khau, ma_vai_tro)
            VALUES (:ten, :login, :pw, :role)
        """),
        {
            "ten": body.ten_nguoi_dung.strip(),
            "login": body.thong_tin_dang_nhap.strip(),
            "pw": hash_password(body.mat_khau),
            "role": body.ma_vai_tro,
        },
    )
    new_id = result.lastrowid

    for room_id in set(body.ds_ma_phong_kho):
        await session.execute(
            text("INSERT INTO NhanVienLamViec (ma_nhan_vien, ma_phong_kho) VALUES (:uid, :rid)"),
            {"uid": new_id, "rid": room_id},
        )

    await session.commit()

    return {
        "ma_nguoi_dung": new_id,
        "ten_nguoi_dung": body.ten_nguoi_dung.strip(),
        "thong_tin_dang_nhap": body.thong_tin_dang_nhap.strip(),
        "trang_thai_tai_khoan": "HOAT_DONG",
        "ma_vai_tro": body.ma_vai_tro,
        "ds_ma_phong_kho": sorted(set(body.ds_ma_phong_kho)),
    }


@router.put("/users/{target_id}")
async def update_user(
    target_id: int,
    body: UserUpdate,
    user: dict = Depends(get_current_user),
    session: AsyncSession = Depends(get_session),
):
    """Cập nhật tên, vai trò hoặc phân công phòng kho của nhân viên cấp dưới."""
    if user["role"] != OWNER:
        raise HTTPException(403, "Chỉ chủ doanh nghiệp mới có quyền sửa tài khoản")

    if target_id not in await _get_subordinate_ids(session, user):
        raise HTTPException(404, "Không tìm thấy người dùng trong phạm vi quản lý")

    current = (
        await session.execute(
            text("SELECT ma_vai_tro FROM NguoiDung WHERE ma_nguoi_dung = :id"),
            {"id": target_id},
        )
    ).first()

    updates = body.model_dump(exclude_unset=True)
    new_rooms = updates.pop("ds_ma_phong_kho", None)
    target_role = updates.get("ma_vai_tro", current.ma_vai_tro)

    # Kiểm tra trước trigger đổi vai trò ở V2
    if "ma_vai_tro" in updates and updates["ma_vai_tro"] != current.ma_vai_tro:
        if current.ma_vai_tro == MANAGER:
            in_use = (
                await session.execute(
                    text("SELECT 1 FROM PhongKho WHERE ma_nguoi_quan_ly = :id LIMIT 1"),
                    {"id": target_id},
                )
            ).first()
            if in_use:
                raise HTTPException(409, "Người dùng đang phụ trách phòng kho, không thể đổi vai trò")
        elif current.ma_vai_tro == OPERATOR:
            in_use = (
                await session.execute(
                    text("SELECT 1 FROM NhanVienLamViec WHERE ma_nhan_vien = :id LIMIT 1"),
                    {"id": target_id},
                )
            ).first()
            if in_use:
                raise HTTPException(409, "Người dùng đang được phân công tại phòng kho, không thể đổi vai trò")

    if updates:
        set_clauses = ", ".join(f"{col} = :{col}" for col in updates)
        params = {k: v.strip() if isinstance(v, str) else v for k, v in updates.items()}
        params["id"] = target_id
        await session.execute(text(f"UPDATE NguoiDung SET {set_clauses} WHERE ma_nguoi_dung = :id"), params)

    if new_rooms is not None:
        if target_role != OPERATOR:
            raise HTTPException(400, "Chỉ Nhân viên vận hành mới được phân công vào NhanVienLamViec")
        await _validate_rooms_in_scope(session, user, new_rooms)
        await session.execute(
            text("DELETE FROM NhanVienLamViec WHERE ma_nhan_vien = :id"),
            {"id": target_id},
        )
        for room_id in set(new_rooms):
            await session.execute(
                text("INSERT INTO NhanVienLamViec (ma_nhan_vien, ma_phong_kho) VALUES (:uid, :rid)"),
                {"uid": target_id, "rid": room_id},
            )

    await session.commit()
    return await get_user_detail(target_id, user, session)


@router.delete("/users/{target_id}")
async def lock_user(
    target_id: int,
    user: dict = Depends(get_current_user),
    session: AsyncSession = Depends(get_session),
):
    """UC02-A4: 'Xóa' tài khoản bằng cách khóa (trang_thai_tai_khoan = BI_KHOA)."""
    if user["role"] != OWNER:
        raise HTTPException(403, "Chỉ chủ doanh nghiệp mới có quyền khóa tài khoản")
    if target_id == user["user_id"]:
        raise HTTPException(400, "Không thể tự khóa tài khoản của chính mình")
    if target_id not in await _get_subordinate_ids(session, user):
        raise HTTPException(404, "Không tìm thấy người dùng trong phạm vi quản lý")

    await session.execute(
        text("UPDATE NguoiDung SET trang_thai_tai_khoan = 'BI_KHOA' WHERE ma_nguoi_dung = :id"),
        {"id": target_id},
    )
    await session.commit()
    return {"ma_nguoi_dung": target_id, "trang_thai_tai_khoan": "BI_KHOA"}


@router.patch("/users/{target_id}/unlock")
async def unlock_user(
    target_id: int,
    user: dict = Depends(get_current_user),
    session: AsyncSession = Depends(get_session),
):
    """Mở khóa tài khoản đã bị khóa."""
    if user["role"] != OWNER:
        raise HTTPException(403, "Chỉ chủ doanh nghiệp mới có quyền mở khóa tài khoản")
    if target_id not in await _get_subordinate_ids(session, user):
        raise HTTPException(404, "Không tìm thấy người dùng trong phạm vi quản lý")

    await session.execute(
        text("UPDATE NguoiDung SET trang_thai_tai_khoan = 'HOAT_DONG' WHERE ma_nguoi_dung = :id"),
        {"id": target_id},
    )
    await session.commit()
    return {"ma_nguoi_dung": target_id, "trang_thai_tai_khoan": "HOAT_DONG"}


@router.post("/users/{target_id}/reset-password")
async def reset_password(
    target_id: int,
    body: PasswordReset,
    user: dict = Depends(get_current_user),
    session: AsyncSession = Depends(get_session),
):
    """UC11-A2: Đặt lại mật khẩu cho nhân viên cấp dưới (hoặc chính mình)."""
    is_self = target_id == user["user_id"]
    if not is_self:
        if user["role"] != OWNER or target_id not in await _get_subordinate_ids(session, user):
            raise HTTPException(403, "Bạn không có quyền đặt lại mật khẩu cho tài khoản này")

    await session.execute(
        text("UPDATE NguoiDung SET mat_khau = :pw WHERE ma_nguoi_dung = :id"),
        {"pw": hash_password(body.mat_khau_moi), "id": target_id},
    )
    await session.commit()
    return {"ma_nguoi_dung": target_id, "thong_bao": "Đã đặt lại mật khẩu thành công"}