from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import BaseModel, Field
from sqlalchemy import bindparam, text
from sqlalchemy.ext.asyncio import AsyncSession

from app.auth import MANAGER, OWNER, get_current_user
from app.database import get_session

router = APIRouter(prefix="/api", tags=["Warehouses"])


class WarehouseCreate(BaseModel):
    ten_nha_kho: str = Field(..., min_length=1, max_length=100)
    vi_tri_nha_kho: str = Field(..., min_length=1, max_length=255)


class WarehouseUpdate(BaseModel):
    ten_nha_kho: str | None = Field(default=None, min_length=1, max_length=100)
    vi_tri_nha_kho: str | None = Field(default=None, min_length=1, max_length=255)


async def _get_accessible_warehouse_ids(session: AsyncSession, user: dict) -> list[int]:
    if user["role"] == OWNER:
        sql = "SELECT ma_nha_kho FROM NhaKho WHERE ma_chu_doanh_nghiep = :id"
    elif user["role"] == MANAGER:
        sql = "SELECT DISTINCT ma_nha_kho FROM PhongKho WHERE ma_nguoi_quan_ly = :id"
    else:
        sql = """
            SELECT DISTINCT pk.ma_nha_kho
            FROM NhanVienLamViec nv
            JOIN PhongKho pk ON pk.ma_phong_kho = nv.ma_phong_kho
            WHERE nv.ma_nhan_vien = :id
        """
    result = await session.execute(text(sql), {"id": user["user_id"]})
    return sorted(result.scalars().all())


@router.get("/warehouses")
async def list_warehouses(
    user: dict = Depends(get_current_user),
    session: AsyncSession = Depends(get_session),
):
    """Danh sách nhà kho trong phạm vi truy cập của người dùng, kèm số lượng phòng kho."""
    warehouse_ids = await _get_accessible_warehouse_ids(session, user)
    if not warehouse_ids:
        return []

    sql = text("""
        SELECT nk.ma_nha_kho, nk.ma_chu_doanh_nghiep, nk.ten_nha_kho, nk.vi_tri_nha_kho,
               COUNT(pk.ma_phong_kho) AS so_luong_phong_kho
        FROM NhaKho nk
        LEFT JOIN PhongKho pk ON pk.ma_nha_kho = nk.ma_nha_kho
        WHERE nk.ma_nha_kho IN :ids
        GROUP BY nk.ma_nha_kho, nk.ma_chu_doanh_nghiep, nk.ten_nha_kho, nk.vi_tri_nha_kho
        ORDER BY nk.ma_nha_kho
    """).bindparams(ids=warehouse_ids)
    # SQLAlchemy expanding bindparam for IN clause

    sql = text("""
        SELECT nk.ma_nha_kho, nk.ma_chu_doanh_nghiep, nk.ten_nha_kho, nk.vi_tri_nha_kho,
               COUNT(pk.ma_phong_kho) AS so_luong_phong_kho
        FROM NhaKho nk
        LEFT JOIN PhongKho pk ON pk.ma_nha_kho = nk.ma_nha_kho
        WHERE nk.ma_nha_kho IN :ids
        GROUP BY nk.ma_nha_kho, nk.ma_chu_doanh_nghiep, nk.ten_nha_kho, nk.vi_tri_nha_kho
        ORDER BY nk.ma_nha_kho
    """).bindparams(bindparam("ids", expanding=True))
    rows = (await session.execute(sql, {"ids": warehouse_ids})).mappings().all()
    return [dict(row) for row in rows]


@router.get("/warehouses/{warehouse_id}")
async def get_warehouse(
    warehouse_id: int,
    user: dict = Depends(get_current_user),
    session: AsyncSession = Depends(get_session),
):
    """Chi tiết một nhà kho kèm danh sách phòng kho trực thuộc (cây Nhà kho -> Phòng kho)."""
    if warehouse_id not in await _get_accessible_warehouse_ids(session, user):
        raise HTTPException(404, "Warehouse not found")

    wh = (
        (
            await session.execute(
                text("""
                SELECT ma_nha_kho, ma_chu_doanh_nghiep, ten_nha_kho, vi_tri_nha_kho
                FROM NhaKho
                WHERE ma_nha_kho = :id
            """),
                {"id": warehouse_id},
            )
        )
        .mappings()
        .one()
    )

    # Lọc phòng kho theo phạm vi của người dùng
    if user["role"] == OWNER:
        room_sql = """
            SELECT ma_phong_kho, ma_nguoi_quan_ly, ten_phong_kho, vi_tri_phong_kho, thong_tin_phong_kho
            FROM PhongKho
            WHERE ma_nha_kho = :wid
            ORDER BY ma_phong_kho
        """
        params = {"wid": warehouse_id}
    elif user["role"] == MANAGER:
        room_sql = """
            SELECT ma_phong_kho, ma_nguoi_quan_ly, ten_phong_kho, vi_tri_phong_kho, thong_tin_phong_kho
            FROM PhongKho
            WHERE ma_nha_kho = :wid AND ma_nguoi_quan_ly = :uid
            ORDER BY ma_phong_kho
        """
        params = {"wid": warehouse_id, "uid": user["user_id"]}
    else:
        room_sql = """
            SELECT pk.ma_phong_kho, pk.ma_nguoi_quan_ly, pk.ten_phong_kho,
                   pk.vi_tri_phong_kho, pk.thong_tin_phong_kho
            FROM PhongKho pk
            JOIN NhanVienLamViec nv ON nv.ma_phong_kho = pk.ma_phong_kho
            WHERE pk.ma_nha_kho = :wid AND nv.ma_nhan_vien = :uid
            ORDER BY pk.ma_phong_kho
        """
        params = {"wid": warehouse_id, "uid": user["user_id"]}

    rooms = (await session.execute(text(room_sql), params)).mappings().all()
    return {**dict(wh), "ds_phong_kho": [dict(r) for r in rooms]}


@router.post("/warehouses", status_code=status.HTTP_201_CREATED)
async def create_warehouse(
    body: WarehouseCreate,
    user: dict = Depends(get_current_user),
    session: AsyncSession = Depends(get_session),
):
    """Chỉ Chủ doanh nghiệp được tạo nhà kho mới."""
    if user["role"] != OWNER:
        raise HTTPException(403, "Only business owners can create warehouses")

    result = await session.execute(
        text("""
            INSERT INTO NhaKho (ma_chu_doanh_nghiep, ten_nha_kho, vi_tri_nha_kho)
            VALUES (:owner_id, :ten, :vi_tri)
        """),
        {
            "owner_id": user["user_id"],
            "ten": body.ten_nha_kho.strip(),
            "vi_tri": body.vi_tri_nha_kho.strip(),
        },
    )
    await session.commit()
    new_id = result.lastrowid

    row = (
        (
            await session.execute(
                text("""
                SELECT ma_nha_kho, ma_chu_doanh_nghiep, ten_nha_kho, vi_tri_nha_kho
                FROM NhaKho
                WHERE ma_nha_kho = :id
            """),
                {"id": new_id},
            )
        )
        .mappings()
        .one()
    )
    return dict(row)


@router.put("/warehouses/{warehouse_id}")
async def update_warehouse(
    warehouse_id: int,
    body: WarehouseUpdate,
    user: dict = Depends(get_current_user),
    session: AsyncSession = Depends(get_session),
):
    """Chỉ Chủ doanh nghiệp sở hữu mới được cập nhật nhà kho."""
    if user["role"] != OWNER:
        raise HTTPException(403, "Only business owners can edit warehouses")

    existing = (
        await session.execute(
            text("SELECT ma_nha_kho FROM NhaKho WHERE ma_nha_kho = :id AND ma_chu_doanh_nghiep = :owner_id"),
            {"id": warehouse_id, "owner_id": user["user_id"]},
        )
    ).first()
    if existing is None:
        raise HTTPException(404, "Warehouse not found")

    updates = body.model_dump(exclude_unset=True, exclude_none=True)
    if not updates:
        raise HTTPException(400, "No fields to update")

    set_clauses = ", ".join(f"{col} = :{col}" for col in updates)
    params = {k: v.strip() if isinstance(v, str) else v for k, v in updates.items()}
    params["id"] = warehouse_id

    await session.execute(text(f"UPDATE NhaKho SET {set_clauses} WHERE ma_nha_kho = :id"), params)
    await session.commit()

    row = (
        (
            await session.execute(
                text("""
                SELECT ma_nha_kho, ma_chu_doanh_nghiep, ten_nha_kho, vi_tri_nha_kho
                FROM NhaKho
                WHERE ma_nha_kho = :id
            """),
                {"id": warehouse_id},
            )
        )
        .mappings()
        .one()
    )
    return dict(row)


@router.delete("/warehouses/{warehouse_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_warehouse(
    warehouse_id: int,
    user: dict = Depends(get_current_user),
    session: AsyncSession = Depends(get_session),
):
    """Chỉ Chủ doanh nghiệp sở hữu được xóa nhà kho; chặn nếu vẫn còn phòng kho."""
    if user["role"] != OWNER:
        raise HTTPException(403, "Only business owners can delete warehouses")

    existing = (
        await session.execute(
            text("SELECT ma_nha_kho FROM NhaKho WHERE ma_nha_kho = :id AND ma_chu_doanh_nghiep = :owner_id"),
            {"id": warehouse_id, "owner_id": user["user_id"]},
        )
    ).first()
    if existing is None:
        raise HTTPException(404, "Warehouse not found")

    room_count = (
        await session.execute(
            text("SELECT COUNT(*) FROM PhongKho WHERE ma_nha_kho = :id"),
            {"id": warehouse_id},
        )
    ).scalar_one()
    if room_count > 0:
        raise HTTPException(409, "Cannot delete a warehouse that still has storage rooms")

    await session.execute(text("DELETE FROM NhaKho WHERE ma_nha_kho = :id"), {"id": warehouse_id})
    await session.commit()
