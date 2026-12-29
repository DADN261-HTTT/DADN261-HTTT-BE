"""API cấu hình lịch trình tự động (nhiệm vụ 16, UC03). Bảng mã xử lý, khung giờ và bộ chạy: schedule_engine.py.

Phạm vi giống rule (rules.py): không có cột nhà kho, suy ra từ thiết bị đang gắn qua ThietLapLich.
- Mẫu chuẩn (la_mau, V9): mọi người thấy và gắn được; không ai sửa, xóa được.
- Lịch người dùng tạo: thấy khi có ít nhất một thiết bị đang gắn thuộc phòng mình. Sửa, xóa chỉ khi MỌI
  thiết bị đang gắn đều trong phạm vi người gọi. Gỡ thiết bị cuối cùng: tự xóa nếu chưa có lịch sử, ngược lại ẩn.
- Ghi cần quyền schedule:manage. Chỉ gắn thiết bị điều khiển (trigger V8 chặn thêm ở CSDL).
- Một thiết bị không được có hai lịch trùng khung giờ (409). Lịch và rule cùng điều khiển một thiết bị:
  hệ thống không phân xử, chỉ nhắc trong canh_bao_cau_hinh.
- Giờ nhập và trả về là giờ Việt Nam (HH:MM), không kèm múi giờ.
"""

from datetime import datetime, time
from typing import Any

from fastapi import APIRouter, Depends, HTTPException, Query, Response, status
from pydantic import BaseModel, ConfigDict, Field, model_validator
from sqlalchemy import bindparam, text
from sqlalchemy.exc import OperationalError
from sqlalchemy.ext.asyncio import AsyncSession

from app.audit_logs import check_room_and_device
from app.auth import get_current_user, get_room_ids
from app.database import get_session
from app.rule_engine import has_command
from app.rules import _rooms_param, _trigger_error
from app.schedule_engine import (
    BAT_DAU,
    KET_THUC,
    SCHEDULE_ACTIONS,
    VN_TZ,
    WEEKDAYS,
    current_window,
    next_start,
    overlaps,
    parse_days,
    to_time,
    validate_schedule,
    week_intervals,
)

router = APIRouter(prefix="/api", tags=["Schedules"])

ALL_WEEK = list(WEEKDAYS)


class ScheduleCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    ten_lich_trinh: str = Field(min_length=1, max_length=100)
    thong_tin_mo_ta: str | None = Field(default=None, max_length=255)
    thoi_gian_bat_dau: time  # giờ Việt Nam, HH:MM
    thoi_gian_ket_thuc: time  # nhỏ hơn giờ bắt đầu: lịch qua đêm
    thoi_gian_trong_tuan: list[str] = Field(default_factory=lambda: list(ALL_WEEK))
    ma_xu_ly_bat_dau: str
    ma_xu_ly_ket_thuc: str
    ds_ma_thiet_bi: list[int] = Field(min_length=1, max_length=100)

    @model_validator(mode="after")
    def check_schedule(self):
        validate_schedule(
            self.thoi_gian_bat_dau,
            self.thoi_gian_ket_thuc,
            self.thoi_gian_trong_tuan,
            self.ma_xu_ly_bat_dau,
            self.ma_xu_ly_ket_thuc,
        )
        if len(set(self.ds_ma_thiet_bi)) != len(self.ds_ma_thiet_bi):
            raise ValueError("ds_ma_thiet_bi has duplicates")
        return self


class ScheduleUpdate(BaseModel):
    """Không gửi hoặc gửi null là không đổi."""

    model_config = ConfigDict(extra="forbid")

    ten_lich_trinh: str | None = Field(default=None, min_length=1, max_length=100)
    thong_tin_mo_ta: str | None = Field(default=None, max_length=255)
    thoi_gian_bat_dau: time | None = None
    thoi_gian_ket_thuc: time | None = None
    thoi_gian_trong_tuan: list[str] | None = None
    ma_xu_ly_bat_dau: str | None = None
    ma_xu_ly_ket_thuc: str | None = None


class ScheduleDeviceAdd(BaseModel):
    model_config = ConfigDict(extra="forbid")
    ma_thiet_bi: int


def _require_manage(user: dict) -> None:
    if "schedule:manage" not in user["permissions"]:
        raise HTTPException(403, "Only managers or owners can manage schedules")


SCHEDULE_SELECT = """
    SELECT lt.ma_lich_trinh, lt.ten_lich_trinh, lt.thong_tin_mo_ta, lt.la_mau,
           lt.thoi_gian_bat_dau, lt.thoi_gian_ket_thuc, lt.thoi_gian_trong_tuan,
           lt.ma_xu_ly_bat_dau, lt.ma_xu_ly_ket_thuc,
           (SELECT COUNT(*) FROM ThietLapLich tl JOIN ThietBiIot tb ON tb.ma_thiet_bi = tl.ma_thiet_bi
            WHERE tl.ma_lich_trinh = lt.ma_lich_trinh AND tb.ma_phong_kho IN :rooms) AS so_trong_pham_vi,
           (SELECT COUNT(*) FROM ThietLapLich tl JOIN ThietBiIot tb ON tb.ma_thiet_bi = tl.ma_thiet_bi
            WHERE tl.ma_lich_trinh = lt.ma_lich_trinh AND tb.ma_phong_kho NOT IN :rooms) AS so_ngoai_pham_vi
    FROM LichTrinhTuDong lt
    WHERE 1 = 1
"""
VISIBLE = """(lt.la_mau OR EXISTS (
    SELECT 1 FROM ThietLapLich tl JOIN ThietBiIot tb ON tb.ma_thiet_bi = tl.ma_thiet_bi
    WHERE tl.ma_lich_trinh = lt.ma_lich_trinh AND tb.ma_phong_kho IN :rooms))"""


def _editable(row: Any) -> bool:
    return not row.la_mau and row.so_trong_pham_vi > 0 and row.so_ngoai_pham_vi == 0


def _config(row: Any) -> tuple[time, time, list[str]]:
    return (
        to_time(row.thoi_gian_bat_dau),
        to_time(row.thoi_gian_ket_thuc),
        parse_days(row.thoi_gian_trong_tuan),
    )


async def _load_schedule(
    session: AsyncSession, rooms: list[int], schedule_id: int, lock: bool = False
) -> Any:
    row = (
        await session.execute(
            text(
                f"{SCHEDULE_SELECT} AND lt.ma_lich_trinh = :id AND {VISIBLE} {'FOR UPDATE OF lt' if lock else ''}"
            ).bindparams(bindparam("rooms", expanding=True)),
            {"id": schedule_id, "rooms": _rooms_param(rooms)},
        )
    ).first()
    if row is None:
        raise HTTPException(404, "Schedule not found")
    return row


async def _devices_in_scope(
    session: AsyncSession, schedule_ids: list[int], rooms: list[int]
) -> dict[int, list[dict]]:
    if not schedule_ids:
        return {}
    rows = (
        await session.execute(
            text("""
                SELECT tl.ma_lich_trinh, tb.ma_thiet_bi, tb.ten_thiet_bi, tb.ma_phong_kho, pk.ten_phong_kho,
                       tb.trang_thai_hoat_dong, pl.ten_phan_loai,
                       (SELECT bg.gia_tri_thong_so FROM BangGhiDuLieu bg WHERE bg.ma_thiet_bi = tb.ma_thiet_bi
                        ORDER BY bg.thoi_gian_ghi DESC LIMIT 1) AS gia_tri_dieu_khien
                FROM ThietLapLich tl
                JOIN ThietBiIot tb ON tb.ma_thiet_bi = tl.ma_thiet_bi
                JOIN PhongKho pk ON pk.ma_phong_kho = tb.ma_phong_kho
                JOIN PhanLoaiThietBi pl ON pl.ma_phan_loai_thiet_bi = tb.ma_phan_loai
                WHERE tl.ma_lich_trinh IN :ids AND tb.ma_phong_kho IN :rooms
                ORDER BY tb.ma_phong_kho, tb.ma_thiet_bi
            """).bindparams(bindparam("ids", expanding=True), bindparam("rooms", expanding=True)),
            {"ids": schedule_ids, "rooms": _rooms_param(rooms)},
        )
    ).mappings()
    result: dict[int, list[dict]] = {schedule_id: [] for schedule_id in schedule_ids}
    for row in rows:
        item = dict(row)
        value = item["gia_tri_dieu_khien"]
        item["gia_tri_dieu_khien"] = (
            None if value is None else (int(value) if float(value).is_integer() else value)
        )
        result[item.pop("ma_lich_trinh")].append(item)
    return result


def _hhmm(value: time) -> str:
    return value.strftime("%H:%M")


def _schedule_json(row: Any, devices: list[dict]) -> dict:
    start, end, days = _config(row)
    now = datetime.now(VN_TZ)
    upcoming = next_start(start, days, now)
    return {
        "ma_lich_trinh": row.ma_lich_trinh,
        "ten_lich_trinh": row.ten_lich_trinh,
        "thong_tin_mo_ta": row.thong_tin_mo_ta,
        "la_mau": bool(row.la_mau),
        "thoi_gian_bat_dau": _hhmm(start),
        "thoi_gian_ket_thuc": _hhmm(end),
        "qua_dem": end < start,
        "thoi_gian_trong_tuan": days,
        "ma_xu_ly_bat_dau": row.ma_xu_ly_bat_dau,
        "ma_xu_ly_ket_thuc": row.ma_xu_ly_ket_thuc,
        "dang_trong_khung_gio": current_window(start, end, days, now) is not None,
        "lan_bat_dau_tiep_theo": upcoming.isoformat() if upcoming else None,
        "duoc_sua": _editable(row),
        "ds_thiet_bi": devices,
    }


async def _schedule_detail(session: AsyncSession, rooms: list[int], schedule_id: int) -> dict:
    row = await _load_schedule(session, rooms, schedule_id)
    return _schedule_json(row, (await _devices_in_scope(session, [schedule_id], rooms))[schedule_id])


async def _check_device(session: AsyncSession, rooms: list[int], device_id: int) -> Any:
    device = (
        await session.execute(
            text("""
                SELECT tb.ma_thiet_bi, tb.ten_thiet_bi, tb.ma_phong_kho, tb.trang_thai_hoat_dong,
                       pl.ten_phan_loai, pl.don_vi_do
                FROM ThietBiIot tb JOIN PhanLoaiThietBi pl ON pl.ma_phan_loai_thiet_bi = tb.ma_phan_loai
                WHERE tb.ma_thiet_bi = :id
                FOR UPDATE OF tb
            """),
            {"id": device_id},
        )
    ).first()  # khóa dòng thiết bị: hai yêu cầu gắn lịch đồng thời không cùng lọt qua kiểm tra trùng giờ
    if device is None or device.ma_phong_kho not in rooms:
        raise HTTPException(404, "Device not found")
    if device.trang_thai_hoat_dong == "NGUNG_SU_DUNG":
        raise HTTPException(409, f"Device {device_id} is NGUNG_SU_DUNG")
    if device.don_vi_do is not None:
        raise HTTPException(
            422, f"Schedules only apply to control devices, device {device_id} is {device.ten_phan_loai}"
        )
    return device


async def _check_overlap(
    session: AsyncSession,
    device_ids: list[int],
    start: time,
    end: time,
    days: list[str],
    exclude_id: int | None = None,
) -> None:
    """409 nếu một thiết bị đã có lịch khác trùng khung giờ (so theo tuần, tính cả lịch qua đêm)."""
    rows = (
        await session.execute(
            text("""
                SELECT tl.ma_thiet_bi, lt.ma_lich_trinh, lt.ten_lich_trinh,
                       lt.thoi_gian_bat_dau, lt.thoi_gian_ket_thuc, lt.thoi_gian_trong_tuan
                FROM ThietLapLich tl JOIN LichTrinhTuDong lt ON lt.ma_lich_trinh = tl.ma_lich_trinh
                WHERE tl.ma_thiet_bi IN :devices AND lt.ma_lich_trinh <> :exclude
                ORDER BY tl.ma_thiet_bi, lt.ma_lich_trinh
            """).bindparams(bindparam("devices", expanding=True)),
            {"devices": device_ids, "exclude": exclude_id or 0},
        )
    ).all()
    mine = week_intervals(start, end, days)
    for row in rows:
        if overlaps(mine, week_intervals(*_config(row))):
            raise HTTPException(
                409,
                f"Device {row.ma_thiet_bi} already has schedule {row.ma_lich_trinh} "
                f"({row.ten_lich_trinh or 'no name'}) in an overlapping time window",
            )


async def _rule_warnings(session: AsyncSession, device: Any) -> list[str]:
    """Lịch và rule có lệnh cùng điều khiển một thiết bị: chỉ nhắc, không chặn."""
    rows = (
        await session.execute(
            text("""
                SELECT r.ten_rule, r.ma_xu_ly_tren, r.ma_xu_ly_duoi FROM ThietLapRule tl
                JOIN RuleEngine r ON r.ma_rule = tl.ma_rule
                WHERE tl.ma_thiet_bi = :id ORDER BY r.ma_rule
            """),
            {"id": device.ma_thiet_bi},
        )
    ).all()
    names = [row.ten_rule or "không tên" for row in rows if has_command(row.ma_xu_ly_tren, row.ma_xu_ly_duoi)]
    if not names:
        return []
    return [
        (
            f"{device.ten_thiet_bi} đang gắn rule điều khiển ({', '.join(names)}); "
            "lịch và rule có thể đặt trạng thái ngược nhau"
        )
    ]


def _window_warning(start: time, end: time, days: list[str]) -> list[str]:
    if current_window(start, end, days, datetime.now(VN_TZ)) is None:
        return []
    return ["Lịch đang trong khung giờ: thao tác lúc bắt đầu sẽ chạy trong vòng một phút"]


async def _has_history(session: AsyncSession, schedule_id: int) -> bool:
    return bool(
        (
            await session.execute(
                text("SELECT EXISTS (SELECT 1 FROM NhatKiThaoTac WHERE ma_lich_trinh = :id)"),
                {"id": schedule_id},
            )
        ).scalar()
    )


async def _insert_assignments(session: AsyncSession, schedule_id: int, device_ids: list[int]) -> None:
    try:
        await session.execute(
            text("INSERT INTO ThietLapLich (ma_thiet_bi, ma_lich_trinh) VALUES (:device_id, :schedule_id)"),
            [{"device_id": device_id, "schedule_id": schedule_id} for device_id in device_ids],
        )
        await session.commit()
    except OperationalError as exc:
        await session.rollback()
        error = _trigger_error(exc)
        if error is None:
            raise
        raise error from exc


# ---------------------------------------------------------------------------
# Endpoint
# ---------------------------------------------------------------------------


@router.get("/schedule-types")
async def list_schedule_types(user: dict = Depends(get_current_user)):
    """Mã xử lý, ngày trong tuần và múi giờ cho form cấu hình lịch."""
    return {
        "mui_gio": "UTC+07:00",
        "ngay_trong_tuan": ALL_WEEK,
        "ma_xu_ly": [
            {
                "ma_xu_ly": code,
                "ten": action.ten,
                "gia_tri": action.gia_tri,
                "dung_luc_bat_dau": BAT_DAU in action.moc,
                "dung_luc_ket_thuc": KET_THUC in action.moc,
            }
            for code, action in SCHEDULE_ACTIONS.items()
        ],
    }


@router.get("/schedules")
async def list_schedules(
    ma_phong_kho: int | None = Query(default=None),
    ma_thiet_bi: int | None = Query(default=None),
    la_mau: bool | None = Query(default=None),
    user: dict = Depends(get_current_user),
    session: AsyncSession = Depends(get_session),
):
    """Mẫu chuẩn và lịch đang gắn cho thiết bị trong phạm vi; lọc theo phòng hoặc thiết bị đang gắn."""
    rooms = await get_room_ids(session, user)
    await check_room_and_device(session, rooms, ma_phong_kho, ma_thiet_bi)
    where = [VISIBLE]
    params: dict[str, Any] = {"rooms": _rooms_param(rooms)}
    filters = {
        "lt.la_mau = :template": ("template", la_mau),
        "EXISTS (SELECT 1 FROM ThietLapLich x JOIN ThietBiIot y ON y.ma_thiet_bi = x.ma_thiet_bi "
        "WHERE x.ma_lich_trinh = lt.ma_lich_trinh AND y.ma_phong_kho = :room_id)": ("room_id", ma_phong_kho),
        "EXISTS (SELECT 1 FROM ThietLapLich x WHERE x.ma_lich_trinh = lt.ma_lich_trinh "
        "AND x.ma_thiet_bi = :device_id)": ("device_id", ma_thiet_bi),
    }
    for condition, (name, value) in filters.items():
        if value is not None:
            where.append(condition)
            params[name] = value
    rows = (
        await session.execute(
            text(
                f"{SCHEDULE_SELECT} AND {' AND '.join(where)} ORDER BY lt.la_mau DESC, lt.ma_lich_trinh"
            ).bindparams(bindparam("rooms", expanding=True)),
            params,
        )
    ).all()
    devices = await _devices_in_scope(session, [row.ma_lich_trinh for row in rows], rooms)
    return [_schedule_json(row, devices[row.ma_lich_trinh]) for row in rows]


@router.get("/schedules/{schedule_id}")
async def get_schedule(
    schedule_id: int, user: dict = Depends(get_current_user), session: AsyncSession = Depends(get_session)
):
    return await _schedule_detail(session, await get_room_ids(session, user), schedule_id)


@router.post("/schedules", status_code=status.HTTP_201_CREATED)
async def create_schedule(
    body: ScheduleCreate, user: dict = Depends(get_current_user), session: AsyncSession = Depends(get_session)
):
    """Tạo lịch và gắn ngay cho các thiết bị điều khiển (bắt buộc ít nhất một)."""
    _require_manage(user)
    rooms = await get_room_ids(session, user)
    warnings: list[str] = []
    for device_id in body.ds_ma_thiet_bi:
        warnings += await _rule_warnings(session, await _check_device(session, rooms, device_id))
    days = [day for day in WEEKDAYS if day in body.thoi_gian_trong_tuan]
    await _check_overlap(session, body.ds_ma_thiet_bi, body.thoi_gian_bat_dau, body.thoi_gian_ket_thuc, days)

    result = await session.execute(
        text("""
            INSERT INTO LichTrinhTuDong (ten_lich_trinh, thong_tin_mo_ta, thoi_gian_bat_dau, thoi_gian_ket_thuc,
                                         thoi_gian_trong_tuan, ma_xu_ly_bat_dau, ma_xu_ly_ket_thuc)
            VALUES (:ten, :mo_ta, :bat_dau, :ket_thuc, :ngay, :ma_bat_dau, :ma_ket_thuc)
        """),
        {
            "ten": body.ten_lich_trinh,
            "mo_ta": body.thong_tin_mo_ta,
            "bat_dau": body.thoi_gian_bat_dau,
            "ket_thuc": body.thoi_gian_ket_thuc,
            "ngay": ",".join(days),
            "ma_bat_dau": body.ma_xu_ly_bat_dau,
            "ma_ket_thuc": body.ma_xu_ly_ket_thuc,
        },
    )
    schedule_id = result.lastrowid
    await _insert_assignments(session, schedule_id, body.ds_ma_thiet_bi)
    warnings += _window_warning(body.thoi_gian_bat_dau, body.thoi_gian_ket_thuc, days)
    return {**await _schedule_detail(session, rooms, schedule_id), "canh_bao_cau_hinh": warnings}


@router.put("/schedules/{schedule_id}")
async def update_schedule(
    schedule_id: int,
    body: ScheduleUpdate,
    user: dict = Depends(get_current_user),
    session: AsyncSession = Depends(get_session),
):
    """Sửa giờ, ngày, mã xử lý, tên; áp dụng từ phút kế tiếp cho mọi thiết bị đang gắn."""
    _require_manage(user)
    rooms = await get_room_ids(session, user)
    row = await _load_schedule(session, rooms, schedule_id, lock=True)
    if row.la_mau:
        raise HTTPException(403, "Template schedules are read-only; create a new schedule instead")
    if not _editable(row):
        raise HTTPException(
            403, "Schedule is used by devices outside your scope; create a new schedule instead"
        )

    old_start, old_end, old_days = _config(row)
    start = old_start if body.thoi_gian_bat_dau is None else body.thoi_gian_bat_dau
    end = old_end if body.thoi_gian_ket_thuc is None else body.thoi_gian_ket_thuc
    days = old_days if body.thoi_gian_trong_tuan is None else body.thoi_gian_trong_tuan
    start_code = body.ma_xu_ly_bat_dau or row.ma_xu_ly_bat_dau
    end_code = body.ma_xu_ly_ket_thuc or row.ma_xu_ly_ket_thuc
    try:
        validate_schedule(start, end, days, start_code, end_code)
    except ValueError as exc:
        raise HTTPException(422, str(exc)) from exc
    days = [day for day in WEEKDAYS if day in days]

    device_ids = list(
        (
            await session.execute(
                text(
                    "SELECT ma_thiet_bi FROM ThietLapLich WHERE ma_lich_trinh = :id ORDER BY ma_thiet_bi FOR UPDATE"
                ),
                {"id": schedule_id},
            )
        ).scalars()
    )
    await _check_overlap(session, device_ids, start, end, days, exclude_id=schedule_id)
    await session.execute(
        text("""
            UPDATE LichTrinhTuDong
            SET ten_lich_trinh = COALESCE(:ten, ten_lich_trinh), thong_tin_mo_ta = COALESCE(:mo_ta, thong_tin_mo_ta),
                thoi_gian_bat_dau = :bat_dau, thoi_gian_ket_thuc = :ket_thuc, thoi_gian_trong_tuan = :ngay,
                ma_xu_ly_bat_dau = :ma_bat_dau, ma_xu_ly_ket_thuc = :ma_ket_thuc
            WHERE ma_lich_trinh = :id
        """),
        {
            "id": schedule_id,
            "ten": body.ten_lich_trinh,
            "mo_ta": body.thong_tin_mo_ta,
            "bat_dau": start,
            "ket_thuc": end,
            "ngay": ",".join(days),
            "ma_bat_dau": start_code,
            "ma_ket_thuc": end_code,
        },
    )
    await session.commit()
    return {
        **await _schedule_detail(session, rooms, schedule_id),
        "canh_bao_cau_hinh": _window_warning(start, end, days),
    }


@router.delete("/schedules/{schedule_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_schedule(
    schedule_id: int, user: dict = Depends(get_current_user), session: AsyncSession = Depends(get_session)
):
    """Xóa lịch (và các dòng gắn) khi chưa có nhật kí thao tác nào tham chiếu."""
    _require_manage(user)
    rooms = await get_room_ids(session, user)
    row = await _load_schedule(session, rooms, schedule_id, lock=True)
    if row.la_mau:
        raise HTTPException(403, "Template schedules are read-only")
    if not _editable(row):
        raise HTTPException(403, "Schedule is used by devices outside your scope")
    if await _has_history(session, schedule_id):
        raise HTTPException(409, "Schedule has operation logs; remove its devices instead")
    await session.execute(text("DELETE FROM ThietLapLich WHERE ma_lich_trinh = :id"), {"id": schedule_id})
    await session.execute(text("DELETE FROM LichTrinhTuDong WHERE ma_lich_trinh = :id"), {"id": schedule_id})
    await session.commit()
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.post("/schedules/{schedule_id}/devices", status_code=status.HTTP_201_CREATED)
async def add_schedule_device(
    schedule_id: int,
    body: ScheduleDeviceAdd,
    user: dict = Depends(get_current_user),
    session: AsyncSession = Depends(get_session),
):
    """Gắn thêm một thiết bị điều khiển (mẫu chuẩn và lịch dùng chung cũng gắn được)."""
    _require_manage(user)
    rooms = await get_room_ids(session, user)
    row = await _load_schedule(session, rooms, schedule_id)
    device = await _check_device(session, rooms, body.ma_thiet_bi)
    exists = (
        await session.execute(
            text(
                "SELECT 1 FROM ThietLapLich WHERE ma_lich_trinh = :schedule_id AND ma_thiet_bi = :device_id"
            ),
            {"schedule_id": schedule_id, "device_id": body.ma_thiet_bi},
        )
    ).first()
    if exists:
        raise HTTPException(409, "Device already uses this schedule")
    start, end, days = _config(row)
    await _check_overlap(session, [body.ma_thiet_bi], start, end, days, exclude_id=schedule_id)
    warnings = await _rule_warnings(session, device)
    await _insert_assignments(session, schedule_id, [body.ma_thiet_bi])
    warnings += _window_warning(start, end, days)
    return {**await _schedule_detail(session, rooms, schedule_id), "canh_bao_cau_hinh": warnings}


@router.delete("/schedules/{schedule_id}/devices/{device_id}")
async def remove_schedule_device(
    schedule_id: int,
    device_id: int,
    user: dict = Depends(get_current_user),
    session: AsyncSession = Depends(get_session),
):
    """Gỡ một thiết bị trong phạm vi. Lịch người dùng tạo không còn thiết bị: tự xóa (chưa có lịch sử) hoặc bị ẩn.
    Gỡ giữa khung giờ thì thao tác lúc kết thúc không chạy cho thiết bị đó (canh_bao_cau_hinh nhắc)."""
    _require_manage(user)
    rooms = await get_room_ids(session, user)
    row = await _load_schedule(session, rooms, schedule_id, lock=True)
    assigned = (
        await session.execute(
            text("""
                SELECT tb.ma_phong_kho, tb.ten_thiet_bi FROM ThietLapLich tl
                JOIN ThietBiIot tb ON tb.ma_thiet_bi = tl.ma_thiet_bi
                WHERE tl.ma_lich_trinh = :schedule_id AND tl.ma_thiet_bi = :device_id
            """),
            {"schedule_id": schedule_id, "device_id": device_id},
        )
    ).first()
    if assigned is None or assigned.ma_phong_kho not in rooms:
        raise HTTPException(404, "Device is not assigned to this schedule")
    await session.execute(
        text("DELETE FROM ThietLapLich WHERE ma_lich_trinh = :schedule_id AND ma_thiet_bi = :device_id"),
        {"schedule_id": schedule_id, "device_id": device_id},
    )
    remaining = (
        await session.execute(
            text("SELECT COUNT(*) FROM ThietLapLich WHERE ma_lich_trinh = :id"), {"id": schedule_id}
        )
    ).scalar()
    deleted = False
    if not row.la_mau and remaining == 0 and not await _has_history(session, schedule_id):
        await session.execute(
            text("DELETE FROM LichTrinhTuDong WHERE ma_lich_trinh = :id"), {"id": schedule_id}
        )
        deleted = True
    await session.commit()

    warnings = []
    if current_window(*_config(row), datetime.now(VN_TZ)) is not None:
        warnings.append(
            f"Lịch đang trong khung giờ: thao tác lúc kết thúc sẽ không chạy cho {assigned.ten_thiet_bi}, "
            "kiểm tra lại trạng thái thiết bị"
        )
    schedule = None
    if not deleted:
        try:
            schedule = await _schedule_detail(session, rooms, schedule_id)
        except HTTPException:
            schedule = None  # lịch người dùng tạo đã có lịch sử, không còn thiết bị nào trong phạm vi: bị ẩn
    return {"da_xoa_lich": deleted, "lich": schedule, "canh_bao_cau_hinh": warnings}