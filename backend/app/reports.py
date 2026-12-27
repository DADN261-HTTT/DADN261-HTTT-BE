"""Báo cáo đa chiều và tổng kết chuỗi thời gian (Nhiệm vụ 23 & 23.1 - UC05)."""

from datetime import UTC, datetime, timedelta
from typing import Any, Literal
from zoneinfo import ZoneInfo

from fastapi import APIRouter, Depends, HTTPException, Query, status
from pydantic import BaseModel
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

from app.auth import MANAGER, OWNER, get_current_user
from app.configuration import config
from app.database import get_session

import asyncio
import csv
import io

from fastapi.responses import Response
from openpyxl import Workbook
from openpyxl.styles import Alignment, Font, PatternFill
from openpyxl.utils import get_column_letter

router = APIRouter(prefix="/api/reports", tags=["Reports"])

BUCKET_FORMATS: dict[str, str] = {
    "hour": "%Y-%m-%dT%H:00:00",
    "day": "%Y-%m-%dT00:00:00",
}
DEFAULT_MAX_POINTS = 500
HARD_MAX_POINTS = 1000
MAX_SERIES_ROWS = 5000


class SeriesPoint(BaseModel):
    thoi_diem_bat_dau: str
    ma_phan_loai: int
    ten_phan_loai: str | None = None
    don_vi_do: str | None = None
    ma_thiet_bi: int | None = None
    ten_thiet_bi: str | None = None
    gia_tri_nho_nhat: float
    gia_tri_trung_binh: float
    gia_tri_lon_nhat: float
    so_ban_ghi: int
    so_canh_bao: int = 0


class SeriesResponse(BaseModel):
    tu_thoi_diem: str
    den_thoi_diem: str
    mui_gio: str
    buoc_gom: Literal["hour", "day"]
    so_moc_thoi_gian: int
    bi_cat_bot: bool
    du_lieu: list[SeriesPoint]


class SummaryRow(BaseModel):
    ma_nha_kho: int | None = None
    ten_nha_kho: str | None = None
    ma_phong_kho: int | None = None
    ten_phong_kho: str | None = None
    ma_thiet_bi: int | None = None
    ten_thiet_bi: str | None = None
    ma_phan_loai: int
    ten_phan_loai: str | None = None
    don_vi_do: str | None = None
    so_nha_kho: int
    so_phong_kho: int
    so_thiet_bi: int
    so_ban_ghi: int
    gia_tri_nho_nhat: float
    gia_tri_trung_binh: float
    gia_tri_lon_nhat: float
    so_canh_bao: int = 0


class SummaryResponse(BaseModel):
    tu_thoi_diem: str
    den_thoi_diem: str
    mui_gio: str
    nhom_theo: Literal["all", "warehouse", "room", "device_type", "device"]
    tong_so_ban_ghi: int
    tong_so_canh_bao: int
    du_lieu: list[SummaryRow]


def _get_tz() -> ZoneInfo:
    tz_name = getattr(config, "timezone", None) or "Asia/Ho_Chi_Minh"
    return ZoneInfo(tz_name)


def _to_utc_naive(dt: datetime, tz: ZoneInfo) -> datetime:
    """Chuyển thời điểm đầu vào về UTC naive để lọc đúng cột datetime(3) lưu UTC."""
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=tz)
    return dt.astimezone(UTC).replace(tzinfo=None)


def _offset_minutes(ref_utc_naive: datetime, tz: ZoneInfo) -> int:
    """Tính độ lệch múi giờ theo phút (Asia/Ho_Chi_Minh là +420, không có DST)."""
    offset = ref_utc_naive.replace(tzinfo=UTC).astimezone(tz).utcoffset() or timedelta()
    return int(offset.total_seconds() // 60)


def _count_buckets(
    start_utc: datetime,
    end_utc: datetime,
    interval: Literal["hour", "day"],
    tz: ZoneInfo,
) -> int:
    start_local = start_utc.replace(tzinfo=UTC).astimezone(tz)
    end_local = end_utc.replace(tzinfo=UTC).astimezone(tz)
    if interval == "day":
        return (end_local.date() - start_local.date()).days + 1
    s_floor = start_local.replace(minute=0, second=0, microsecond=0)
    e_floor = end_local.replace(minute=0, second=0, microsecond=0)
    return int((e_floor - s_floor).total_seconds() // 3600) + 1


def _validate_range(start: datetime, end: datetime, tz: ZoneInfo) -> tuple[datetime, datetime]:
    start_utc = _to_utc_naive(start, tz)
    end_utc = _to_utc_naive(end, tz)
    if end_utc < start_utc:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Tham số end phải lớn hơn hoặc bằng start",
        )
    return start_utc, end_utc


def _require_report_user(user: dict = Depends(get_current_user)) -> dict:
    if user["role"] not in (OWNER, MANAGER):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Chỉ chủ doanh nghiệp và quản lý kho được phép truy cập báo cáo",
        )
    return user


def _build_scope_where(
    user: dict,
    warehouse_id: int | None,
    room_id: int | None,
    device_id: int | None,
    device_type_id: int | None,
) -> tuple[list[str], dict[str, Any]]:
    clauses: list[str] = []
    params: dict[str, Any] = {"actor_id": user["user_id"]}

    if user["role"] == OWNER:
        clauses.append("nk.ma_chu_doanh_nghiep = :actor_id")
    elif user["role"] == MANAGER:
        clauses.append("pk.ma_nguoi_quan_ly = :actor_id")

    if warehouse_id is not None:
        clauses.append("nk.ma_nha_kho = :warehouse_id")
        params["warehouse_id"] = warehouse_id
    if room_id is not None:
        clauses.append("pk.ma_phong_kho = :room_id")
        params["room_id"] = room_id
    if device_id is not None:
        clauses.append("tb.ma_thiet_bi = :device_id")
        params["device_id"] = device_id
    if device_type_id is not None:
        clauses.append("tb.ma_phan_loai = :device_type_id")
        params["device_type_id"] = device_type_id

    return clauses, params


async def _fetch_alert_counts(
    session: AsyncSession,
    where_sql: str,
    params: dict[str, Any],
    select_dims_sql: str,
    group_dims_sql: str,
    key_cols: tuple[str, ...],
) -> dict[tuple[Any, ...], int]:
    """Đếm cảnh báo tách riêng để tránh nhân dòng khi JOIN với BangGhiDuLieu.

    Lưu ý: khi module cảnh báo (nhiệm vụ 18/20) hoàn tất, có thể chuyển sang gọi service nội bộ.
    """
    sql = f"""
        SELECT {select_dims_sql}, COUNT(*) AS so_canh_bao
        FROM NhatKiCanhBao cb
        JOIN ThietBiIot tb ON tb.ma_thiet_bi = cb.ma_thiet_bi
        JOIN PhongKho pk ON pk.ma_phong_kho = tb.ma_phong_kho
        JOIN NhaKho nk ON nk.ma_nha_kho = pk.ma_nha_kho
        JOIN PhanLoaiThietBi pltb ON pltb.ma_phan_loai_thiet_bi = tb.ma_phan_loai
        WHERE cb.thoi_gian_phat >= :start_utc
          AND cb.thoi_gian_phat <= :end_utc
          AND {where_sql}
        GROUP BY {group_dims_sql}
    """
    rows = (await session.execute(text(sql), params)).mappings().all()
    counts: dict[tuple[Any, ...], int] = {}
    for r in rows:
        key = tuple(str(r[c]) if c == "bucket_key" else int(r[c]) for c in key_cols)
        counts[key] = int(r["so_canh_bao"])
    return counts


def _iso_local(utc_naive: datetime, tz: ZoneInfo) -> str:
    return utc_naive.replace(tzinfo=UTC).astimezone(tz).isoformat()


def _bucket_iso(bucket_key: str, tz: ZoneInfo) -> str:
    return datetime.fromisoformat(bucket_key).replace(tzinfo=tz).isoformat()


@router.get("/series", response_model=SeriesResponse)
async def get_report_series(
    start: datetime = Query(
        ...,
        description="Thời điểm bắt đầu (ISO-8601; không ghi múi giờ thì hiểu theo Asia/Ho_Chi_Minh)",
    ),
    end: datetime = Query(..., description="Thời điểm kết thúc (ISO-8601)"),
    interval: Literal["hour", "day"] = Query(
        "day",
        description="Bước gom: hour hoặc day (căn theo 0 giờ Việt Nam)",
    ),
    warehouse_id: int | None = Query(None, gt=0),
    room_id: int | None = Query(None, gt=0),
    device_id: int | None = Query(None, gt=0),
    device_type_id: int | None = Query(None, gt=0),
    by_device: bool = Query(False, description="Tách riêng từng thiết bị thay vì gộp theo loại thiết bị"),
    include_alerts: bool = Query(True, description="Kèm số cảnh báo trong từng mốc"),
    max_points: int = Query(DEFAULT_MAX_POINTS, ge=1, le=HARD_MAX_POINTS),
    user: dict = Depends(_require_report_user),
    session: AsyncSession = Depends(get_session),
) -> SeriesResponse:
    """23.1: Gom BangGhiDuLieu theo giờ hoặc ngày (nhỏ nhất, trung bình, lớn nhất, số bản ghi)."""
    tz = _get_tz()
    start_utc, end_utc = _validate_range(start, end, tz)
    bucket_count = _count_buckets(start_utc, end_utc, interval, tz)
    if bucket_count > max_points:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=(
                f"Khoảng thời gian tạo ra {bucket_count} mốc ({interval}), vượt giới hạn {max_points}. "
                "Hãy thu hẹp khoảng thời gian hoặc đổi sang bước gom day."
            ),
        )

    where_clauses, base_params = _build_scope_where(
        user, warehouse_id, room_id, device_id, device_type_id
    )
    where_sql = " AND ".join(where_clauses)
    offset_min = _offset_minutes(start_utc, tz)
    fmt = BUCKET_FORMATS[interval]

    series_params = {
        **base_params,
        "start_utc": start_utc,
        "end_utc": end_utc,
        "offset_min": offset_min,
        "row_limit": MAX_SERIES_ROWS + 1,
    }

    if by_device:
        extra_select = ", tb.ma_thiet_bi, tb.ten_thiet_bi"
        extra_group = ", tb.ma_thiet_bi, tb.ten_thiet_bi"
        extra_order = ", tb.ma_thiet_bi ASC"
        alert_dims_select = (
            f"DATE_FORMAT(DATE_ADD(cb.thoi_gian_phat, INTERVAL :offset_min MINUTE), '{fmt}') AS bucket_key, "
            "pltb.ma_phan_loai_thiet_bi, tb.ma_thiet_bi"
        )
        alert_dims_group = "bucket_key, pltb.ma_phan_loai_thiet_bi, tb.ma_thiet_bi"
        alert_key_cols = ("bucket_key", "ma_phan_loai_thiet_bi", "ma_thiet_bi")
    else:
        extra_select = ""
        extra_group = ""
        extra_order = ""
        alert_dims_select = (
            f"DATE_FORMAT(DATE_ADD(cb.thoi_gian_phat, INTERVAL :offset_min MINUTE), '{fmt}') AS bucket_key, "
            "pltb.ma_phan_loai_thiet_bi"
        )
        alert_dims_group = "bucket_key, pltb.ma_phan_loai_thiet_bi"
        alert_key_cols = ("bucket_key", "ma_phan_loai_thiet_bi")

    sql = f"""
        SELECT
            DATE_FORMAT(DATE_ADD(b.thoi_gian_ghi, INTERVAL :offset_min MINUTE), '{fmt}') AS bucket_key,
            pltb.ma_phan_loai_thiet_bi,
            pltb.ten_phan_loai,
            pltb.don_vi_do
            {extra_select},
            MIN(b.gia_tri_thong_so) AS gia_tri_nho_nhat,
            AVG(b.gia_tri_thong_so) AS gia_tri_trung_binh,
            MAX(b.gia_tri_thong_so) AS gia_tri_lon_nhat,
            COUNT(*) AS so_ban_ghi
        FROM BangGhiDuLieu b
        JOIN ThietBiIot tb ON tb.ma_thiet_bi = b.ma_thiet_bi
        JOIN PhongKho pk ON pk.ma_phong_kho = tb.ma_phong_kho
        JOIN NhaKho nk ON nk.ma_nha_kho = pk.ma_nha_kho
        JOIN PhanLoaiThietBi pltb ON pltb.ma_phan_loai_thiet_bi = tb.ma_phan_loai
        WHERE b.thoi_gian_ghi >= :start_utc
          AND b.thoi_gian_ghi <= :end_utc
          AND {where_sql}
        GROUP BY bucket_key, pltb.ma_phan_loai_thiet_bi, pltb.ten_phan_loai, pltb.don_vi_do {extra_group}
        ORDER BY bucket_key ASC, pltb.ma_phan_loai_thiet_bi ASC {extra_order}
        LIMIT :row_limit
    """
    rows = (await session.execute(text(sql), series_params)).mappings().all()
    truncated = len(rows) > MAX_SERIES_ROWS
    rows = rows[:MAX_SERIES_ROWS]

    alert_map: dict[tuple[Any, ...], int] = {}
    if include_alerts:
        alert_params = {
            **base_params,
            "start_utc": start_utc,
            "end_utc": end_utc,
            "offset_min": offset_min,
        }
        alert_map = await _fetch_alert_counts(
            session, where_sql, alert_params, alert_dims_select, alert_dims_group, alert_key_cols
        )

    items = [
        SeriesPoint(
            thoi_diem_bat_dau=_bucket_iso(str(r["bucket_key"]), tz),
            ma_phan_loai=int(r["ma_phan_loai_thiet_bi"]),
            ten_phan_loai=r["ten_phan_loai"],
            don_vi_do=r["don_vi_do"],
            ma_thiet_bi=int(r["ma_thiet_bi"]) if by_device else None,
            ten_thiet_bi=r["ten_thiet_bi"] if by_device else None,
            gia_tri_nho_nhat=round(float(r["gia_tri_nho_nhat"]), 2),
            gia_tri_trung_binh=round(float(r["gia_tri_trung_binh"]), 2),
            gia_tri_lon_nhat=round(float(r["gia_tri_lon_nhat"]), 2),
            so_ban_ghi=int(r["so_ban_ghi"]),
            so_canh_bao=alert_map.get(
                (str(r["bucket_key"]), int(r["ma_phan_loai_thiet_bi"]), int(r["ma_thiet_bi"]))
                if by_device
                else (str(r["bucket_key"]), int(r["ma_phan_loai_thiet_bi"])),
                0,
            ),
        )
        for r in rows
    ]

    return SeriesResponse(
        tu_thoi_diem=_iso_local(start_utc, tz),
        den_thoi_diem=_iso_local(end_utc, tz),
        mui_gio=tz.key,
        buoc_gom=interval,
        so_moc_thoi_gian=bucket_count,
        bi_cat_bot=truncated,
        du_lieu=items,
    )


@router.get("/summary", response_model=SummaryResponse)
async def get_report_summary(
    start: datetime = Query(..., description="Thời điểm bắt đầu (ISO-8601)"),
    end: datetime = Query(..., description="Thời điểm kết thúc (ISO-8601)"),
    group_by: Literal["all", "warehouse", "room", "device_type", "device"] = Query(
        "warehouse",
        description="Chiều tổng hợp; 'all' là báo cáo tổng kết toàn bộ khu vực (UC05-A4)",
    ),
    warehouse_id: int | None = Query(None, gt=0),
    room_id: int | None = Query(None, gt=0),
    device_id: int | None = Query(None, gt=0),
    device_type_id: int | None = Query(None, gt=0),
    user: dict = Depends(_require_report_user),
    session: AsyncSession = Depends(get_session),
) -> SummaryResponse:
    """23: Báo cáo đa chiều theo phạm vi người dùng (kho, phòng, loại thiết bị, toàn khu vực)."""
    tz = _get_tz()
    start_utc, end_utc = _validate_range(start, end, tz)
    where_clauses, base_params = _build_scope_where(
        user, warehouse_id, room_id, device_id, device_type_id
    )
    params = {**base_params, "start_utc": start_utc, "end_utc": end_utc}
    where_sql = " AND ".join(where_clauses)

    dim_config: dict[str, tuple[str, str, str, str, tuple[str, ...]]] = {
        "all": ("", "", "pltb.ma_phan_loai_thiet_bi", "pltb.ma_phan_loai_thiet_bi", ("ma_phan_loai_thiet_bi",)),
        "device_type": (
            "",
            "",
            "pltb.ma_phan_loai_thiet_bi",
            "pltb.ma_phan_loai_thiet_bi",
            ("ma_phan_loai_thiet_bi",),
        ),
        "warehouse": (
            "nk.ma_nha_kho, nk.ten_nha_kho,",
            "nk.ma_nha_kho, nk.ten_nha_kho,",
            "nk.ma_nha_kho, pltb.ma_phan_loai_thiet_bi",
            "nk.ma_nha_kho, pltb.ma_phan_loai_thiet_bi",
            ("ma_nha_kho", "ma_phan_loai_thiet_bi"),
        ),
        "room": (
            "nk.ma_nha_kho, nk.ten_nha_kho, pk.ma_phong_kho, pk.ten_phong_kho,",
            "nk.ma_nha_kho, nk.ten_nha_kho, pk.ma_phong_kho, pk.ten_phong_kho,",
            "nk.ma_nha_kho, pk.ma_phong_kho, pltb.ma_phan_loai_thiet_bi",
            "nk.ma_nha_kho, pk.ma_phong_kho, pltb.ma_phan_loai_thiet_bi",
            ("ma_nha_kho", "ma_phong_kho", "ma_phan_loai_thiet_bi"),
        ),
        "device": (
            "nk.ma_nha_kho, nk.ten_nha_kho, pk.ma_phong_kho, pk.ten_phong_kho, tb.ma_thiet_bi, tb.ten_thiet_bi,",
            "nk.ma_nha_kho, nk.ten_nha_kho, pk.ma_phong_kho, pk.ten_phong_kho, tb.ma_thiet_bi, tb.ten_thiet_bi,",
            "nk.ma_nha_kho, pk.ma_phong_kho, tb.ma_thiet_bi, pltb.ma_phan_loai_thiet_bi",
            "nk.ma_nha_kho, pk.ma_phong_kho, tb.ma_thiet_bi, pltb.ma_phan_loai_thiet_bi",
            ("ma_nha_kho", "ma_phong_kho", "ma_thiet_bi", "ma_phan_loai_thiet_bi"),
        ),
    }
    extra_select, extra_group, alert_select, alert_group, alert_key_cols = dim_config[group_by]

    sql = f"""
        SELECT
            {extra_select}
            pltb.ma_phan_loai_thiet_bi,
            pltb.ten_phan_loai,
            pltb.don_vi_do,
            COUNT(DISTINCT nk.ma_nha_kho) AS so_nha_kho,
            COUNT(DISTINCT pk.ma_phong_kho) AS so_phong_kho,
            COUNT(DISTINCT tb.ma_thiet_bi) AS so_thiet_bi,
            COUNT(*) AS so_ban_ghi,
            MIN(b.gia_tri_thong_so) AS gia_tri_nho_nhat,
            AVG(b.gia_tri_thong_so) AS gia_tri_trung_binh,
            MAX(b.gia_tri_thong_so) AS gia_tri_lon_nhat
        FROM BangGhiDuLieu b
        JOIN ThietBiIot tb ON tb.ma_thiet_bi = b.ma_thiet_bi
        JOIN PhongKho pk ON pk.ma_phong_kho = tb.ma_phong_kho
        JOIN NhaKho nk ON nk.ma_nha_kho = pk.ma_nha_kho
        JOIN PhanLoaiThietBi pltb ON pltb.ma_phan_loai_thiet_bi = tb.ma_phan_loai
        WHERE b.thoi_gian_ghi >= :start_utc
          AND b.thoi_gian_ghi <= :end_utc
          AND {where_sql}
        GROUP BY {extra_group} pltb.ma_phan_loai_thiet_bi, pltb.ten_phan_loai, pltb.don_vi_do
        ORDER BY {alert_group}
    """
    rows = (await session.execute(text(sql), params)).mappings().all()
    alert_map = await _fetch_alert_counts(
        session, where_sql, params, alert_select, alert_group, alert_key_cols
    )

    data = [
        SummaryRow(
            ma_nha_kho=int(r["ma_nha_kho"]) if "ma_nha_kho" in r else None,
            ten_nha_kho=r["ten_nha_kho"] if "ten_nha_kho" in r else None,
            ma_phong_kho=int(r["ma_phong_kho"]) if "ma_phong_kho" in r else None,
            ten_phong_kho=r["ten_phong_kho"] if "ten_phong_kho" in r else None,
            ma_thiet_bi=int(r["ma_thiet_bi"]) if "ma_thiet_bi" in r else None,
            ten_thiet_bi=r["ten_thiet_bi"] if "ten_thiet_bi" in r else None,
            ma_phan_loai=int(r["ma_phan_loai_thiet_bi"]),
            ten_phan_loai=r["ten_phan_loai"],
            don_vi_do=r["don_vi_do"],
            so_nha_kho=int(r["so_nha_kho"]),
            so_phong_kho=int(r["so_phong_kho"]),
            so_thiet_bi=int(r["so_thiet_bi"]),
            so_ban_ghi=int(r["so_ban_ghi"]),
            gia_tri_nho_nhat=round(float(r["gia_tri_nho_nhat"]), 2),
            gia_tri_trung_binh=round(float(r["gia_tri_trung_binh"]), 2),
            gia_tri_lon_nhat=round(float(r["gia_tri_lon_nhat"]), 2),
            so_canh_bao=alert_map.get(tuple(int(r[c]) for c in alert_key_cols), 0),
        )
        for r in rows
    ]

    return SummaryResponse(
        tu_thoi_diem=_iso_local(start_utc, tz),
        den_thoi_diem=_iso_local(end_utc, tz),
        mui_gio=tz.key,
        nhom_theo=group_by,
        tong_so_ban_ghi=sum(x.so_ban_ghi for x in data),
        tong_so_canh_bao=sum(alert_map.values()),
        du_lieu=data,
    )



# ---------------------------------------------------------------------------
# Nhiệm vụ 24: Xuất báo cáo CSV / Excel (UC05)
# ---------------------------------------------------------------------------
CSV_MEDIA_TYPE = "text/csv; charset=utf-8"
XLSX_MEDIA_TYPE = "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
FORMULA_PREFIXES = ("=", "+", "-", "@", "\t", "\r")


def _sanitize_cell(value: Any) -> Any:
    """Tránh formula injection khi mở file bằng Excel; giữ nguyên số (kể cả số âm)."""
    if isinstance(value, str) and value.startswith(FORMULA_PREFIXES):
        return f"'{value}"
    return value


def _export_filename(kind: str, start_iso: str, end_iso: str, ext: str) -> str:
    """Tạo tên file thuần ASCII để tránh lỗi mã hóa header Content-Disposition."""
    s_part = start_iso[:10].replace("-", "")
    e_part = end_iso[:10].replace("-", "")
    return f"bao_cao_{kind}_{s_part}_{e_part}.{ext}"


def _build_csv_bytes(headers: list[str], rows: list[list[Any]]) -> bytes:
    """Xuất CSV UTF-8 có BOM (utf-8-sig) để Excel trên Windows hiển thị đúng tiếng Việt."""
    buf = io.StringIO(newline="")
    writer = csv.writer(buf)
    writer.writerow([_sanitize_cell(h) for h in headers])
    for row in rows:
        writer.writerow([_sanitize_cell(v) for v in row])
    return buf.getvalue().encode("utf-8-sig")


def _build_xlsx_bytes(
    meta: list[tuple[str, Any]],
    headers: list[str],
    rows: list[list[Any]],
    num_formats: dict[int, str],
) -> bytes:
    wb = Workbook()

    # Sheet 1: Tổng quan thông tin báo cáo
    ws_meta = wb.active
    ws_meta.title = "Tổng quan"
    label_font = Font(bold=True)
    for row_idx, (label, val) in enumerate(meta, start=1):
        c_label = ws_meta.cell(row=row_idx, column=1, value=_sanitize_cell(label))
        c_label.font = label_font
        c_val = ws_meta.cell(row=row_idx, column=2, value=_sanitize_cell(val))
        if isinstance(val, int) and not isinstance(val, bool):
            c_val.number_format = "#,##0"
    ws_meta.column_dimensions["A"].width = 24
    ws_meta.column_dimensions["B"].width = 56

    # Sheet 2: Bảng dữ liệu chi tiết
    ws_data = wb.create_sheet(title="Dữ liệu")
    header_font = Font(bold=True, color="FFFFFF")
    header_fill = PatternFill(start_color="1F4E78", end_color="1F4E78", fill_type="solid")
    header_align = Alignment(horizontal="center", vertical="center")

    for col_idx, text_val in enumerate(headers, start=1):
        cell = ws_data.cell(row=1, column=col_idx, value=_sanitize_cell(text_val))
        cell.font = header_font
        cell.fill = header_fill
        cell.alignment = header_align

    for row_idx, row in enumerate(rows, start=2):
        for col_idx, val in enumerate(row, start=1):
            cell = ws_data.cell(row=row_idx, column=col_idx, value=_sanitize_cell(val))
            fmt = num_formats.get(col_idx)
            if fmt and isinstance(val, (int, float)) and not isinstance(val, bool):
                cell.number_format = fmt

    ws_data.freeze_panes = "A2"
    ws_data.auto_filter.ref = f"A1:{get_column_letter(len(headers))}{max(1, len(rows) + 1)}"

    for col_idx, header_text in enumerate(headers, start=1):
        max_len = len(str(header_text))
        for row in rows:
            val = row[col_idx - 1]
            if val is not None:
                max_len = max(max_len, len(str(val)))
        ws_data.column_dimensions[get_column_letter(col_idx)].width = min(max(max_len + 3, 12), 45)

    buf = io.BytesIO()
    wb.save(buf)
    return buf.getvalue()


def _build_export_response(
    file_format: Literal["csv", "xlsx"],
    kind: str,
    start_iso: str,
    end_iso: str,
    meta: list[tuple[str, Any]],
    headers: list[str],
    rows: list[list[Any]],
    num_formats: dict[int, str],
    truncated: bool = False,
) -> Response:
    raise RuntimeError("Hàm này không được gọi trực tiếp; dùng _render_export_response.")


async def _render_export_response(
    file_format: Literal["csv", "xlsx"],
    kind: str,
    start_iso: str,
    end_iso: str,
    meta: list[tuple[str, Any]],
    headers: list[str],
    rows: list[list[Any]],
    num_formats: dict[int, str],
    truncated: bool = False,
) -> Response:
    if file_format == "csv":
        payload = await asyncio.to_thread(_build_csv_bytes, headers, rows)
        media_type = CSV_MEDIA_TYPE
    else:
        payload = await asyncio.to_thread(_build_xlsx_bytes, meta, headers, rows, num_formats)
        media_type = XLSX_MEDIA_TYPE

    filename = _export_filename(kind, start_iso, end_iso, file_format)
    resp_headers = {"Content-Disposition": f'attachment; filename="{filename}"'}
    if truncated:
        resp_headers["X-Report-Truncated"] = "true"
    return Response(content=payload, media_type=media_type, headers=resp_headers)


def _summary_table(
    report: SummaryResponse,
) -> tuple[list[tuple[str, Any]], list[str], list[list[Any]], dict[int, str]]:
    prefix_headers: list[str] = []
    if report.nhom_theo in ("warehouse", "room", "device"):
        prefix_headers.extend(["Mã nhà kho", "Tên nhà kho"])
    if report.nhom_theo in ("room", "device"):
        prefix_headers.extend(["Mã phòng kho", "Tên phòng kho"])
    if report.nhom_theo == "device":
        prefix_headers.extend(["Mã thiết bị", "Tên thiết bị"])

    headers = prefix_headers + [
        "Mã phân loại",
        "Tên phân loại",
        "Đơn vị đo",
        "Số nhà kho",
        "Số phòng kho",
        "Số thiết bị",
        "Số bản ghi",
        "Giá trị nhỏ nhất",
        "Giá trị trung bình",
        "Giá trị lớn nhất",
        "Số cảnh báo",
    ]
    n = len(prefix_headers)
    num_formats = {
        n + 4: "#,##0",
        n + 5: "#,##0",
        n + 6: "#,##0",
        n + 7: "#,##0",
        n + 8: "0.00",
        n + 9: "0.00",
        n + 10: "0.00",
        n + 11: "#,##0",
    }

    rows: list[list[Any]] = []
    for item in report.du_lieu:
        row: list[Any] = []
        if report.nhom_theo in ("warehouse", "room", "device"):
            row.extend([item.ma_nha_kho, item.ten_nha_kho])
        if report.nhom_theo in ("room", "device"):
            row.extend([item.ma_phong_kho, item.ten_phong_kho])
        if report.nhom_theo == "device":
            row.extend([item.ma_thiet_bi, item.ten_thiet_bi])
        row.extend(
            [
                item.ma_phan_loai,
                item.ten_phan_loai,
                item.don_vi_do,
                item.so_nha_kho,
                item.so_phong_kho,
                item.so_thiet_bi,
                item.so_ban_ghi,
                item.gia_tri_nho_nhat,
                item.gia_tri_trung_binh,
                item.gia_tri_lon_nhat,
                item.so_canh_bao,
            ]
        )
        rows.append(row)

    row_alerts_sum = sum(item.so_canh_bao for item in report.du_lieu)
    meta: list[tuple[str, Any]] = [
        ("Loại báo cáo", "Tổng hợp đa chiều"),
        ("Từ thời điểm", report.tu_thoi_diem),
        ("Đến thời điểm", report.den_thoi_diem),
        ("Múi giờ", report.mui_gio),
        ("Nhóm theo", report.nhom_theo),
        ("Tổng số bản ghi", report.tong_so_ban_ghi),
        ("Tổng số cảnh báo", report.tong_so_canh_bao),
    ]
    if row_alerts_sum != report.tong_so_canh_bao:
        meta.append(
            (
                "Ghi chú cảnh báo",
                f"{report.tong_so_canh_bao - row_alerts_sum} cảnh báo thuộc thiết bị không có bản ghi đo trong khoảng thời gian này",
            )
        )
    return meta, headers, rows, num_formats


def _series_table(
    report: SeriesResponse,
    by_device: bool,
) -> tuple[list[tuple[str, Any]], list[str], list[list[Any]], dict[int, str]]:
    headers = [
        "Thời điểm bắt đầu",
        "Mã phân loại",
        "Tên phân loại",
        "Đơn vị đo",
    ]
    if by_device:
        headers.extend(["Mã thiết bị", "Tên thiết bị"])
    headers.extend(
        [
            "Giá trị nhỏ nhất",
            "Giá trị trung bình",
            "Giá trị lớn nhất",
            "Số bản ghi",
            "Số cảnh báo",
        ]
    )

    n = 6 if by_device else 4
    num_formats = {
        n + 1: "0.00",
        n + 2: "0.00",
        n + 3: "0.00",
        n + 4: "#,##0",
        n + 5: "#,##0",
    }

    rows: list[list[Any]] = []
    for item in report.du_lieu:
        row: list[Any] = [
            item.thoi_diem_bat_dau,
            item.ma_phan_loai,
            item.ten_phan_loai,
            item.don_vi_do,
        ]
        if by_device:
            row.extend([item.ma_thiet_bi, item.ten_thiet_bi])
        row.extend(
            [
                item.gia_tri_nho_nhat,
                item.gia_tri_trung_binh,
                item.gia_tri_lon_nhat,
                item.so_ban_ghi,
                item.so_canh_bao,
            ]
        )
        rows.append(row)

    meta: list[tuple[str, Any]] = [
        ("Loại báo cáo", "Chuỗi thời gian"),
        ("Từ thời điểm", report.tu_thoi_diem),
        ("Đến thời điểm", report.den_thoi_diem),
        ("Múi giờ", report.mui_gio),
        ("Bước gom", report.buoc_gom),
        ("Số mốc thời gian", report.so_moc_thoi_gian),
        ("Số dòng dữ liệu", len(rows)),
        ("Bị cắt bớt", "Có (chạm giới hạn dòng)" if report.bi_cat_bot else "Không"),
    ]
    return meta, headers, rows, num_formats


@router.get("/summary/export")
async def export_report_summary(
    start: datetime = Query(..., description="Thời điểm bắt đầu (ISO-8601)"),
    end: datetime = Query(..., description="Thời điểm kết thúc (ISO-8601)"),
    group_by: Literal["all", "warehouse", "room", "device_type", "device"] = Query(
        "warehouse",
        description="Chiều tổng hợp; 'all' là báo cáo tổng kết toàn bộ khu vực",
    ),
    file_format: Literal["csv", "xlsx"] = Query("xlsx", alias="format", description="Định dạng xuất: xlsx hoặc csv"),
    warehouse_id: int | None = Query(None, gt=0),
    room_id: int | None = Query(None, gt=0),
    device_id: int | None = Query(None, gt=0),
    device_type_id: int | None = Query(None, gt=0),
    user: dict = Depends(_require_report_user),
    session: AsyncSession = Depends(get_session),
) -> Response:
    """24: Xuất báo cáo đa chiều ra file Excel (.xlsx) hoặc CSV (.csv)."""
    report = await get_report_summary(
        start=start,
        end=end,
        group_by=group_by,
        warehouse_id=warehouse_id,
        room_id=room_id,
        device_id=device_id,
        device_type_id=device_type_id,
        user=user,
        session=session,
    )
    meta, headers, rows, num_formats = _summary_table(report)
    return await _render_export_response(
        file_format=file_format,
        kind="summary",
        start_iso=report.tu_thoi_diem,
        end_iso=report.den_thoi_diem,
        meta=meta,
        headers=headers,
        rows=rows,
        num_formats=num_formats,
    )


@router.get("/series/export")
async def export_report_series(
    start: datetime = Query(..., description="Thời điểm bắt đầu (ISO-8601)"),
    end: datetime = Query(..., description="Thời điểm kết thúc (ISO-8601)"),
    interval: Literal["hour", "day"] = Query("day", description="Bước gom: hour hoặc day"),
    file_format: Literal["csv", "xlsx"] = Query("xlsx", alias="format", description="Định dạng xuất: xlsx hoặc csv"),
    warehouse_id: int | None = Query(None, gt=0),
    room_id: int | None = Query(None, gt=0),
    device_id: int | None = Query(None, gt=0),
    device_type_id: int | None = Query(None, gt=0),
    by_device: bool = Query(False, description="Tách riêng từng thiết bị thay vì gộp theo loại thiết bị"),
    include_alerts: bool = Query(True, description="Kèm số cảnh báo trong từng mốc"),
    max_points: int = Query(DEFAULT_MAX_POINTS, ge=1, le=HARD_MAX_POINTS),
    user: dict = Depends(_require_report_user),
    session: AsyncSession = Depends(get_session),
) -> Response:
    """24: Xuất báo cáo chuỗi thời gian ra file Excel (.xlsx) hoặc CSV (.csv)."""
    report = await get_report_series(
        start=start,
        end=end,
        interval=interval,
        warehouse_id=warehouse_id,
        room_id=room_id,
        device_id=device_id,
        device_type_id=device_type_id,
        by_device=by_device,
        include_alerts=include_alerts,
        max_points=max_points,
        user=user,
        session=session,
    )
    meta, headers, rows, num_formats = _series_table(report, by_device=by_device)
    return await _render_export_response(
        file_format=file_format,
        kind="series",
        start_iso=report.tu_thoi_diem,
        end_iso=report.den_thoi_diem,
        meta=meta,
        headers=headers,
        rows=rows,
        num_formats=num_formats,
        truncated=report.bi_cat_bot,
    )