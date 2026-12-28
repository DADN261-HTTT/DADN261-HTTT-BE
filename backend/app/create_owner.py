"""CLI tạo tài khoản Chủ doanh nghiệp đầu tiên cho bản triển khai mới.

Cách chạy (trong thư mục backend/):
    python -m app.create_owner
"""

import asyncio
import getpass

from sqlalchemy import text

from app.auth import OWNER
from app.auth_security import hash_password
from app.database import SessionLocal


async def main() -> None:
    print("=== Tạo tài khoản Chủ doanh nghiệp ===")
    ten = input("Họ và tên: ").strip()
    login = input("Thông tin đăng nhập (username/email): ").strip()
    mat_khau = getpass.getpass("Mật khẩu (>= 6 ký tự): ")
    xac_nhan = getpass.getpass("Nhập lại mật khẩu: ")

    if not ten or not login:
        print("Lỗi: Tên và thông tin đăng nhập không được để trống.")
        return
    if len(mat_khau) < 6:
        print("Lỗi: Mật khẩu phải có ít nhất 6 ký tự.")
        return
    if mat_khau != xac_nhan:
        print("Lỗi: Mật khẩu xác nhận không khớp.")
        return

    async with SessionLocal() as session:
        exists = (
            await session.execute(
                text("SELECT 1 FROM NguoiDung WHERE thong_tin_dang_nhap = :login"),
                {"login": login},
            )
        ).first()
        if exists:
            print(f"Lỗi: Tài khoản '{login}' đã tồn tại.")
            return

        result = await session.execute(
            text("""
                INSERT INTO NguoiDung (ten_nguoi_dung, thong_tin_dang_nhap, mat_khau, ma_vai_tro)
                VALUES (:ten, :login, :pw, :role)
            """),
            {"ten": ten, "login": login, "pw": hash_password(mat_khau), "role": OWNER},
        )
        await session.commit()
        print(f"Tạo thành công Chủ doanh nghiệp (ma_nguoi_dung = {result.lastrowid}).")


if __name__ == "__main__":
    asyncio.run(main())
