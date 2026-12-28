"""Người dùng hiện tại, đăng nhập JWT và phạm vi phòng kho."""

from fastapi import APIRouter, Depends, Header, HTTPException
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from pydantic import BaseModel, Field
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

from app.auth_security import create_access_token, decode_access_token, verify_password
from app.configuration import config
from app.database import get_session

router = APIRouter(prefix="/api", tags=["User"])
bearer_scheme = HTTPBearer(auto_error=False)

OWNER, MANAGER, OPERATOR = 1, 2, 3

_OPERATOR_PERMISSIONS = ["room:read", "device:control", "message:send"]
_MANAGER_PERMISSIONS = [*_OPERATOR_PERMISSIONS, "alert:manage", "rule:manage", "schedule:manage"]
_OWNER_PERMISSIONS = [*_MANAGER_PERMISSIONS, "user:manage", "warehouse:manage", "device:manage"]
ROLE_PERMISSIONS: dict[int, list[str]] = {
    OWNER: _OWNER_PERMISSIONS,
    MANAGER: _MANAGER_PERMISSIONS,
    OPERATOR: _OPERATOR_PERMISSIONS,
}


class LoginRequest(BaseModel):
    thong_tin_dang_nhap: str = Field(min_length=1, max_length=50)
    mat_khau: str = Field(min_length=1, max_length=100)


class LoginResponse(BaseModel):
    access_token: str
    token_type: str = "bearer"
    expires_in: int
    user_id: int
    role_id: int
    permissions: list[str]


def _unauthorized(detail: str) -> HTTPException:
    return HTTPException(401, detail, headers={"WWW-Authenticate": "Bearer"})


@router.post("/auth/login", response_model=LoginResponse, tags=["Auth"])
async def login(payload: LoginRequest, session: AsyncSession = Depends(get_session)):
    result = await session.execute(
        text(
            """
            SELECT ma_nguoi_dung, ma_vai_tro, trang_thai_tai_khoan, mat_khau
            FROM NguoiDung
            WHERE thong_tin_dang_nhap = :login_info
            """
        ),
        {"login_info": payload.thong_tin_dang_nhap},
    )
    row = result.first()

    if row is None or not row.mat_khau or not verify_password(payload.mat_khau, row.mat_khau):
        raise _unauthorized("Invalid login or password")

    if row.trang_thai_tai_khoan == "BI_KHOA":
        raise HTTPException(403, "Account is locked")

    return LoginResponse(
        access_token=create_access_token(row.ma_nguoi_dung, row.ma_vai_tro),
        expires_in=config.jwt_expire_minutes * 60,
        user_id=row.ma_nguoi_dung,
        role_id=row.ma_vai_tro,
        permissions=ROLE_PERMISSIONS.get(row.ma_vai_tro, []),
    )


def resolve_user_id(token: str | None, dev_user_id: int | None) -> int:
    """Đọc mã người dùng từ access token JWT; chỉ sử dụng X-User-Id / ?user_id= khi AUTH_VIA_HEADER=true trong quá trình thử FE."""
    if token:
        user_id = decode_access_token(token)
        if user_id is None:
            raise _unauthorized("Invalid or expired token")
        return user_id
    if config.auth_via_header and dev_user_id is not None:
        return dev_user_id
    raise _unauthorized("Not authenticated")


async def load_user(session: AsyncSession, user_id: int) -> dict:
    """Đọc trạng thái tài khoản và vai trò người dùng từ CSDL"""
    result = await session.execute(
        text("SElECT ma_vai_tro, trang_thai_tai_khoan FROM NguoiDung WHERE ma_nguoi_dung = :id"),
        {"id": user_id},
    )
    row = result.first()
    if row is None:
        raise _unauthorized("User not found")
    if row.trang_thai_tai_khoan == "BI_KHOA":
        raise HTTPException(403, "Account is locked")
    return {
        "user_id": user_id,
        "role": row.ma_vai_tro,
        "permissions": ROLE_PERMISSIONS.get(row.ma_vai_tro, []),
    }


async def get_current_user(
    credentials: HTTPAuthorizationCredentials | None = Depends(bearer_scheme),
    dev_user_id: int | None = Header(default=None, alias="X-User-Id"),
    session: AsyncSession = Depends(get_session),
) -> dict:
    token = credentials.credentials if credentials else None
    return await load_user(session, resolve_user_id(token, dev_user_id))


async def has_open_shift(session: AsyncSession, user_id: int) -> bool:
    """Kiểm tra người dùng đã chấm công và đang trong ca"""
    result = await session.execute(
        text("SELECT 1 FROM NhatKiChamCong WHERE ma_nguoi_dung = :id AND thoi_gian_giao_ca IS NULL LIMIT 1"),
        {"id": user_id},
    )
    return result.first() is not None


async def can_control_devices(session: AsyncSession, user: dict) -> bool:
    """Người dùng chỉ điều khiển được khi đang trong ca"""
    return  user["role"] == OWNER or await has_open_shift(session, user["user_id"])


async def get_room_ids(session: AsyncSession, user: dict) -> list[int]:
    """Các phòng kho người dùng được xem, tùy theo vai trò."""
    if user["role"] == OWNER:
        sql = """SELECT pk.ma_phong_kho FROM PhongKho pk
                 JOIN NhaKho nk ON nk.ma_nha_kho = pk.ma_nha_kho
                 WHERE nk.ma_chu_doanh_nghiep = :id"""
    elif user["role"] == MANAGER:
        sql = "SELECT ma_phong_kho FROM PhongKho WHERE ma_nguoi_quan_ly = :id"
    else:
        sql = "SELECT ma_phong_kho FROM NhanVienLamViec WHERE ma_nhan_vien = :id"
    result = await session.execute(text(sql), {"id": user["user_id"]})
    return sorted(result.scalars().all())


@router.get("/users/me", tags=["User"])
async def get_me(
    user: dict = Depends(get_current_user),
    session: AsyncSession = Depends(get_session),
):
    result = await session.execute(
        text("SELECT ten_nguoi_dung, thong_tin_dang_nhap FROM NguoiDung WHERE ma_nguoi_dung = :id"),
        {"id": user["user_id"]},
    )
    row = result.first()
    return {
        "ma_nguoi_dung": user["user_id"],
        "ten_nguoi_dung": row.ten_nguoi_dung,
        "thong_tin_dang_nhap": row.thong_tin_dang_nhap,
        "ma_vai_tro": user["role"],
        "ds_quyen": user["permissions"],
        "ds_ma_phong_kho": await get_room_ids(session, user),
        "duoc_dieu_khien": await can_control_devices(session, user),
    }
