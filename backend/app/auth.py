"""Người dùng hiện tại, đăng nhập JWT và phạm vi phòng kho."""

from fastapi import APIRouter, Depends, Header, HTTPException
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
import jwt
from pydantic import BaseModel
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

from app.auth_security import create_access_token, decode_access_token, verify_password
from app.configuration import config
from app.database import get_session

router = APIRouter(prefix="/api", tags=["User"])
bearer_scheme = HTTPBearer(auto_error=False)

OWNER, MANAGER, OPERATOR = 1, 2, 3

ROLE_PERMISSIONS: dict[int, list[str]] = {
    OWNER: ["warehouse:read", "room:read", "device:control", "alert:manage", "user:manage"],
    MANAGER: ["warehouse:read", "room:read", "device:control", "alert:manage"],
    OPERATOR: ["warehouse:read", "room:read", "device:control"],
}


class LoginRequest(BaseModel):
    thong_tin_dang_nhap: str
    mat_khau: str


class LoginResponse(BaseModel):
    access_token: str
    token_type: str = "bearer"
    role: int
    permissions: list[str]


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
    if row is None:
        raise HTTPException(401, "Sai thông tin đăng nhập hoặc mật khẩu")

    if row.trang_thai_tai_khoan == "BI_KHOA":
        raise HTTPException(403, "Tài khoản đã bị khóa")

    if not row.mat_khau or not verify_password(payload.mat_khau, row.mat_khau):
        raise HTTPException(401, "Sai thông tin đăng nhập hoặc mật khẩu")

    permissions = ROLE_PERMISSIONS.get(row.ma_vai_tro, [])
    token = create_access_token(
        subject=row.ma_nguoi_dung,
        secret_key=config.jwt_secret_key,
        role=row.ma_vai_tro,
        permissions=permissions,
        expires_minutes=config.jwt_expire_minutes,
        algorithm=config.jwt_algorithm,
    )
    return LoginResponse(
        access_token=token,
        role=row.ma_vai_tro,
        permissions=permissions,
    )


async def get_current_user(
    credentials: HTTPAuthorizationCredentials | None = Depends(bearer_scheme),
    legacy_user_id: int | None = Header(default=None, alias="X-User-Id"),
    session: AsyncSession = Depends(get_session),
) -> dict:
    user_id: int | None = None
    permissions: list[str] = []

    if credentials is not None:
        try:
            payload = decode_access_token(
                credentials.credentials,
                config.jwt_secret_key,
                algorithm=config.jwt_algorithm,
            )
            user_id = int(payload["sub"])
            permissions = list(payload.get("permissions", []))
        except (jwt.PyJWTError, KeyError, ValueError):
            raise HTTPException(401, "Token không hợp lệ hoặc đã hết hạn")
    elif legacy_user_id is not None:
        user_id = legacy_user_id
    else:
        raise HTTPException(401, "Thiếu token xác thực")

    result = await session.execute(
        text("SELECT ma_vai_tro, trang_thai_tai_khoan FROM NguoiDung WHERE ma_nguoi_dung = :id"),
        {"id": user_id},
    )
    row = result.first()
    if row is None:
        raise HTTPException(401, "Người dùng không tồn tại")
    if row.trang_thai_tai_khoan == "BI_KHOA":
        raise HTTPException(403, "Tài khoản đã bị khóa")
    if not permissions:
        permissions = ROLE_PERMISSIONS.get(row.ma_vai_tro, [])

    return {"user_id": user_id, "role": row.ma_vai_tro, "permissions": permissions}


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
    return {
        "ma_nguoi_dung": user["user_id"],
        "ma_vai_tro": user["role"],
        "ds_ma_phong_kho": await get_room_ids(session, user),
    }