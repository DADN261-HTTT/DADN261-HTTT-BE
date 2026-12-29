"""API cấu hình rule (nhiệm vụ 11, UC03)
Phạm vi (không có cột nhà kho; suy ra từ thiết bị đang gắn qua ThietLapRule, V9):
- Mẫu chuẩn (la_mau): mọi người thấy và gắn được; không ai sửa, xóa được.
- Rule người dùng tạo: thấy khi có ít nhất một thiết bị đang gắn thuộc phòng mình; ds_thiet_bi chỉ gồm thiết bị
  trong phạm vi. Sửa, xóa chỉ khi MỌI thiết bị đang gắn đều trong phạm vi người gọi (quản lý: phòng phụ trách;
  chủ doanh nghiệp: các kho của mình). Một rule dùng chung có hiệu lực cho mọi thiết bị đang gắn.
- Gỡ thiết bị cuối cùng của rule người dùng tạo: tự xóa rule nếu chưa có lịch sử, ngược lại rule bị ẩn.
- Ghi (tạo, sửa, xóa, gắn, gỡ) cần quyền rule:manage. Rule mất kết nối là cấu hình hệ thống, không hiện ở đây.
- Gắn đúng loại thiết bị: rule số đo chỉ cho cảm biến cùng loại; quạt, máy nén chỉ khi rule có lệnh điều khiển.
  Trigger V8 chặn thêm ở CSDL.
"""

from typing import Any, Literal

from fastapi import APIRouter, Depends, HTTPException, Query, Response, status
from pydantic import BaseModel, ConfigDict, Field, model_validator
from sqlalchemy import bindparam, text
from sqlalchemy.exc import OperationalError
from sqlalchemy.ext.asyncio import AsyncSession

from app.audit_logs import check_room_and_device
from app.auth import get_current_user, get_room_ids
from app.database import get_session
from app.rule_engine import RULE_ACTIONS, RULE_SOURCES, has_command, validate_rule

router = APIRouter(prefix="/api", tags=["Rules"])

RuleSource = Literal["SO_DO", "PIN"]


class RuleCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    ten_rule: str = Field(min_length=1, max_length=100)
    thong_tin_mo_ta: str | None = Field(default=None, max_length=255)
    nguon_du_lieu: RuleSource = "SO_DO"
    ma_phan_loai_thiet_bi: int | None = None  # bắt buộc với nguồn SO_DO, để trống với PIN
    gioi_han_tren: float | None = None
    ma_xu_ly_tren: str | None = None
    gioi_han_duoi: float | None = None
    ma_xu_ly_duoi: str | None = None
    ds_ma_thiet_bi: list[int] = Field(min_length=1, max_length=100)

    @model_validator(mode="after")
    def check_rule(self):
        validate_rule(
            self.nguon_du_lieu, self.gioi_han_tren, self.ma_xu_ly_tren, self.gioi_han_duoi, self.ma_xu_ly_duoi
        )
        if (self.nguon_du_lieu == "SO_DO") != (self.ma_phan_loai_thiet_bi is not None):
            raise ValueError(
                "ma_phan_loai_thiet_bi is required for SO_DO rules and must be empty for PIN rules"
            )
        if len(set(self.ds_ma_thiet_bi)) != len(self.ds_ma_thiet_bi):
            raise ValueError("ds_ma_thiet_bi has duplicates")
        return self


class RuleUpdate(BaseModel):
    """Không gửi hoặc gửi null là không đổi. Muốn bỏ hẳn một ngưỡng: bo_nguong_tren / bo_nguong_duoi = true.
    nguon_du_lieu, ma_phan_loai_thiet_bi không sửa được (tạo rule mới)."""

    model_config = ConfigDict(extra="forbid")

    ten_rule: str | None = Field(default=None, min_length=1, max_length=100)
    thong_tin_mo_ta: str | None = Field(default=None, max_length=255)
    gioi_han_tren: float | None = None
    ma_xu_ly_tren: str | None = None
    gioi_han_duoi: float | None = None
    ma_xu_ly_duoi: str | None = None
    bo_nguong_tren: bool = False
    bo_nguong_duoi: bool = False


class RuleDeviceAdd(BaseModel):
    model_config = ConfigDict(extra="forbid")
    ma_thiet_bi: int


def _require_manage(user: dict) -> None:
    if "rule:manage" not in user["permissions"]:
        raise HTTPException(403, "Only managers or owners can manage rules")


def _rooms_param(rooms: list[int]) -> list[int]:
    return rooms or [0]  # IN () không hợp lệ; không có phòng nào mã 0


# Phạm vi tính theo phòng của thiết bị đang gắn; :rooms là phòng của người gọi
RULE_SELECT = """
    SELECT r.ma_rule, r.ten_rule, r.thong_tin_mo_ta, r.la_mau, r.nguon_du_lieu,
           r.ma_phan_loai_thiet_bi, pl.ten_phan_loai, pl.don_vi_do,
           r.gioi_han_tren, r.ma_xu_ly_tren, r.gioi_han_duoi, r.ma_xu_ly_duoi,
           (SELECT COUNT(*) FROM ThietLapRule tl JOIN ThietBiIot tb ON tb.ma_thiet_bi = tl.ma_thiet_bi
            WHERE tl.ma_rule = r.ma_rule AND tb.ma_phong_kho IN :rooms) AS so_trong_pham_vi,
           (SELECT COUNT(*) FROM ThietLapRule tl JOIN ThietBiIot tb ON tb.ma_thiet_bi = tl.ma_thiet_bi
            WHERE tl.ma_rule = r.ma_rule AND tb.ma_phong_kho NOT IN :rooms) AS so_ngoai_pham_vi
    FROM RuleEngine r
    LEFT JOIN PhanLoaiThietBi pl ON pl.ma_phan_loai_thiet_bi = r.ma_phan_loai_thiet_bi
    WHERE r.nguon_du_lieu <> 'MAT_KET_NOI'
"""
VISIBLE = """(r.la_mau OR EXISTS (
    SELECT 1 FROM ThietLapRule tl JOIN ThietBiIot tb ON tb.ma_thiet_bi = tl.ma_thiet_bi
    WHERE tl.ma_rule = r.ma_rule AND tb.ma_phong_kho IN :rooms))"""


def _editable(row: Any) -> bool:
    return not row.la_mau and row.so_trong_pham_vi > 0 and row.so_ngoai_pham_vi == 0


async def _load_rule(session: AsyncSession, rooms: list[int], rule_id: int, lock: bool = False) -> Any:
    row = (
        await session.execute(
            text(
                f"{RULE_SELECT} AND r.ma_rule = :id AND {VISIBLE} {'FOR UPDATE OF r' if lock else ''}"
            ).bindparams(bindparam("rooms", expanding=True)),
            {"id": rule_id, "rooms": _rooms_param(rooms)},
        )
    ).first()
    if row is None:
        raise HTTPException(404, "Rule not found")
    return row


async def _devices_in_scope(
    session: AsyncSession, rule_ids: list[int], rooms: list[int]
) -> dict[int, list[dict]]:
    if not rule_ids:
        return {}
    rows = (
        await session.execute(
            text("""
                SELECT tl.ma_rule, tb.ma_thiet_bi, tb.ten_thiet_bi, tb.ma_phong_kho, pk.ten_phong_kho,
                       tb.trang_thai_hoat_dong, pl.ten_phan_loai, pl.don_vi_do IS NOT NULL AS la_cam_bien
                FROM ThietLapRule tl
                JOIN ThietBiIot tb ON tb.ma_thiet_bi = tl.ma_thiet_bi
                JOIN PhongKho pk ON pk.ma_phong_kho = tb.ma_phong_kho
                JOIN PhanLoaiThietBi pl ON pl.ma_phan_loai_thiet_bi = tb.ma_phan_loai
                WHERE tl.ma_rule IN :rule_ids AND tb.ma_phong_kho IN :rooms
                ORDER BY tb.ma_phong_kho, tb.ma_thiet_bi
            """).bindparams(bindparam("rule_ids", expanding=True), bindparam("rooms", expanding=True)),
            {"rule_ids": rule_ids, "rooms": _rooms_param(rooms)},
        )
    ).mappings()
    result: dict[int, list[dict]] = {rule_id: [] for rule_id in rule_ids}
    for row in rows:
        item = dict(row)
        item["la_cam_bien"] = bool(item["la_cam_bien"])
        result[item.pop("ma_rule")].append(item)
    return result


def _rule_json(row: Any, devices: list[dict]) -> dict:
    return {
        "ma_rule": row.ma_rule,
        "ten_rule": row.ten_rule,
        "thong_tin_mo_ta": row.thong_tin_mo_ta,
        "la_mau": bool(row.la_mau),
        "nguon_du_lieu": row.nguon_du_lieu,
        "ma_phan_loai_thiet_bi": row.ma_phan_loai_thiet_bi,
        "ten_phan_loai": row.ten_phan_loai,
        "don_vi_do": row.don_vi_do if row.nguon_du_lieu == "SO_DO" else "%",
        "gioi_han_tren": row.gioi_han_tren,
        "ma_xu_ly_tren": row.ma_xu_ly_tren,
        "gioi_han_duoi": row.gioi_han_duoi,
        "ma_xu_ly_duoi": row.ma_xu_ly_duoi,
        "co_lenh_dieu_khien": has_command(row.ma_xu_ly_tren, row.ma_xu_ly_duoi),
        "duoc_sua": _editable(row),
        "ds_thiet_bi": devices,
    }


async def _rule_detail(session: AsyncSession, rooms: list[int], rule_id: int) -> dict:
    row = await _load_rule(session, rooms, rule_id)
    return _rule_json(row, (await _devices_in_scope(session, [rule_id], rooms))[rule_id])


async def _check_device(
    session: AsyncSession,
    rooms: list[int],
    device_id: int,
    *,
    source: str,
    sensor_type: int | None,
    sensor_type_name: str | None,
    with_command: bool,
) -> tuple[Any, list[str]]:
    """Thiết bị gắn được vào rule không; trả (thiết bị, các dòng nhắc cấu hình)."""
    device = (
        await session.execute(
            text("""
                SELECT tb.ma_thiet_bi, tb.ten_thiet_bi, tb.ma_phong_kho, tb.trang_thai_hoat_dong, tb.ma_phan_loai,
                       pl.ten_phan_loai, pl.don_vi_do
                FROM ThietBiIot tb JOIN PhanLoaiThietBi pl ON pl.ma_phan_loai_thiet_bi = tb.ma_phan_loai
                WHERE tb.ma_thiet_bi = :id
            """),
            {"id": device_id},
        )
    ).first()
    if device is None or device.ma_phong_kho not in rooms:
        raise HTTPException(404, "Device not found")
    if device.trang_thai_hoat_dong == "NGUNG_SU_DUNG":
        raise HTTPException(409, f"Device {device_id} is NGUNG_SU_DUNG")
    is_sensor = device.don_vi_do is not None
    if source == "SO_DO" and is_sensor and device.ma_phan_loai != sensor_type:
        raise HTTPException(
            422, f"Rule applies to {sensor_type_name}, device {device_id} is {device.ten_phan_loai}"
        )
    if source == "SO_DO" and not is_sensor and not with_command:
        raise HTTPException(
            422, f"Rule has no control action, device {device_id} ({device.ten_phan_loai}) cannot use it"
        )

    warnings: list[str] = []
    if not is_sensor and source == "SO_DO":
        schedules = (
            await session.execute(
                text("""
                    SELECT lt.ten_lich_trinh FROM ThietLapLich tl
                    JOIN LichTrinhTuDong lt ON lt.ma_lich_trinh = tl.ma_lich_trinh
                    WHERE tl.ma_thiet_bi = :id ORDER BY lt.ma_lich_trinh
                """),
                {"id": device_id},
            )
        ).scalars()
        names = [name or "không tên" for name in schedules]
        if names:
            warnings.append(
                f"{device.ten_thiet_bi} đang có lịch tự động ({', '.join(names)}); "
                "Đề xuất kiểm tra thêm tính tương tích giữ lịch và rule"
            )
    return device, warnings


async def _no_sensor_warning(session: AsyncSession, rule_id: int, device: Any) -> list[str]:
    """Quạt, máy nén chỉ được điều khiển khi rule cũng gắn cảm biến cùng phòng."""
    if device.don_vi_do is not None:
        return []
    has_sensor = (
        await session.execute(
            text("""
                SELECT 1 FROM ThietLapRule tl
                JOIN ThietBiIot tb ON tb.ma_thiet_bi = tl.ma_thiet_bi
                JOIN PhanLoaiThietBi pl ON pl.ma_phan_loai_thiet_bi = tb.ma_phan_loai
                WHERE tl.ma_rule = :rule_id AND tb.ma_phong_kho = :room_id AND pl.don_vi_do IS NOT NULL
                LIMIT 1
            """),
            {"rule_id": rule_id, "room_id": device.ma_phong_kho},
        )
    ).first()
    if has_sensor:
        return []
    return [f"Chưa có cảm biến cùng phòng gắn rule này: rule chưa điều khiển {device.ten_thiet_bi}"]


def _trigger_error(exc: OperationalError) -> HTTPException | None:
    """Trigger V8 từ chối (MySQL 1644): trả 422 kèm thông báo của trigger."""
    if exc.orig and exc.orig.args and exc.orig.args[0] == 1644:
        return HTTPException(422, str(exc.orig.args[1]))
    return None


async def _has_history(session: AsyncSession, rule_id: int) -> bool:
    return bool(
        (
            await session.execute(
                text("""
                    SELECT EXISTS (SELECT 1 FROM NhatKiCanhBao WHERE ma_rule = :id)
                        OR EXISTS (SELECT 1 FROM NhatKiThaoTac WHERE ma_rule = :id)
                """),
                {"id": rule_id},
            )
        ).scalar()
    )


# ---------------------------------------------------------------------------
# Endpoint
# ---------------------------------------------------------------------------


@router.get("/rule-types")
async def list_rule_types(
    user: dict = Depends(get_current_user), session: AsyncSession = Depends(get_session)
):
    """Nguồn dữ liệu, loại cảm biến và mã xử lý cho form cấu hình rule."""
    sensor_types = (
        await session.execute(
            text("""
                SELECT ma_phan_loai_thiet_bi, ten_phan_loai, don_vi_do FROM PhanLoaiThietBi
                WHERE don_vi_do IS NOT NULL ORDER BY ma_phan_loai_thiet_bi
            """)
        )
    ).mappings()
    return {
        "nguon_du_lieu": [{"ma": code, "mo_ta": desc} for code, desc in RULE_SOURCES.items()],
        "loai_cam_bien": [dict(row) for row in sensor_types],
        "ma_xu_ly": [
            {
                "ma_xu_ly": code,
                "ten": action.ten,
                "canh_bao": action.canh_bao,
                "lenh": action.lenh,
                "nguon_du_lieu": list(action.nguon),
            }
            for code, action in RULE_ACTIONS.items()
        ],
    }


@router.get("/rules")
async def list_rules(
    ma_phong_kho: int | None = Query(default=None),
    ma_thiet_bi: int | None = Query(default=None),
    nguon_du_lieu: RuleSource | None = Query(default=None),
    ma_phan_loai_thiet_bi: int | None = Query(default=None),
    la_mau: bool | None = Query(default=None),
    user: dict = Depends(get_current_user),
    session: AsyncSession = Depends(get_session),
):
    """Mẫu chuẩn và rule đang gắn cho thiết bị trong phạm vi; lọc theo phòng hoặc thiết bị đang gắn."""
    rooms = await get_room_ids(session, user)
    await check_room_and_device(session, rooms, ma_phong_kho, ma_thiet_bi)
    where = [VISIBLE]
    params: dict[str, Any] = {"rooms": _rooms_param(rooms)}
    filters = {
        "r.nguon_du_lieu = :source": ("source", nguon_du_lieu),
        "r.ma_phan_loai_thiet_bi = :sensor_type": ("sensor_type", ma_phan_loai_thiet_bi),
        "r.la_mau = :template": ("template", la_mau),
        "EXISTS (SELECT 1 FROM ThietLapRule x JOIN ThietBiIot y ON y.ma_thiet_bi = x.ma_thiet_bi "
        "WHERE x.ma_rule = r.ma_rule AND y.ma_phong_kho = :room_id)": ("room_id", ma_phong_kho),
        "EXISTS (SELECT 1 FROM ThietLapRule x WHERE x.ma_rule = r.ma_rule AND x.ma_thiet_bi = :device_id)": (
            "device_id",
            ma_thiet_bi,
        ),
    }
    for condition, (name, value) in filters.items():
        if value is not None:
            where.append(condition)
            params[name] = value
    rows = (
        await session.execute(
            text(f"{RULE_SELECT} AND {' AND '.join(where)} ORDER BY r.la_mau DESC, r.ma_rule").bindparams(
                bindparam("rooms", expanding=True)
            ),
            params,
        )
    ).all()
    devices = await _devices_in_scope(session, [row.ma_rule for row in rows], rooms)
    return [_rule_json(row, devices[row.ma_rule]) for row in rows]


@router.get("/rules/{rule_id}")
async def get_rule(
    rule_id: int, user: dict = Depends(get_current_user), session: AsyncSession = Depends(get_session)
):
    return await _rule_detail(session, await get_room_ids(session, user), rule_id)


@router.post("/rules", status_code=status.HTTP_201_CREATED)
async def create_rule(
    body: RuleCreate, user: dict = Depends(get_current_user), session: AsyncSession = Depends(get_session)
):
    """Tạo rule và gắn ngay cho các thiết bị (bắt buộc ít nhất một, để rule mới không hiện với tổ chức khác)."""
    _require_manage(user)
    rooms = await get_room_ids(session, user)
    sensor_type_name = None
    if body.nguon_du_lieu == "SO_DO":
        sensor_type_name = (
            await session.execute(
                text("""
                    SELECT ten_phan_loai FROM PhanLoaiThietBi
                    WHERE ma_phan_loai_thiet_bi = :id AND don_vi_do IS NOT NULL
                """),
                {"id": body.ma_phan_loai_thiet_bi},
            )
        ).scalar()
        if sensor_type_name is None:
            raise HTTPException(422, "ma_phan_loai_thiet_bi must be a sensor type (see GET /api/rule-types)")

    warnings: list[str] = []
    for device_id in body.ds_ma_thiet_bi:
        _, device_warnings = await _check_device(
            session,
            rooms,
            device_id,
            source=body.nguon_du_lieu,
            sensor_type=body.ma_phan_loai_thiet_bi,
            sensor_type_name=sensor_type_name,
            with_command=has_command(body.ma_xu_ly_tren, body.ma_xu_ly_duoi),
        )
        warnings += device_warnings

    try:
        result = await session.execute(
            text("""
                INSERT INTO RuleEngine (ten_rule, thong_tin_mo_ta, nguon_du_lieu, ma_phan_loai_thiet_bi,
                                        gioi_han_tren, ma_xu_ly_tren, gioi_han_duoi, ma_xu_ly_duoi)
                VALUES (:ten, :mo_ta, :nguon, :loai, :tren, :ma_tren, :duoi, :ma_duoi)
            """),
            {
                "ten": body.ten_rule,
                "mo_ta": body.thong_tin_mo_ta,
                "nguon": body.nguon_du_lieu,
                "loai": body.ma_phan_loai_thiet_bi,
                "tren": body.gioi_han_tren,
                "ma_tren": body.ma_xu_ly_tren,
                "duoi": body.gioi_han_duoi,
                "ma_duoi": body.ma_xu_ly_duoi,
            },
        )
        rule_id = result.lastrowid
        await session.execute(
            text("INSERT INTO ThietLapRule (ma_thiet_bi, ma_rule) VALUES (:device_id, :rule_id)"),
            [{"device_id": device_id, "rule_id": rule_id} for device_id in body.ds_ma_thiet_bi],
        )
        await session.commit()
    except OperationalError as exc:
        await session.rollback()
        error = _trigger_error(exc)
        if error is None:
            raise
        raise error from exc

    for device_id in body.ds_ma_thiet_bi:
        device = (
            await session.execute(
                text("""
                    SELECT tb.ma_phong_kho, tb.ten_thiet_bi, pl.don_vi_do FROM ThietBiIot tb
                    JOIN PhanLoaiThietBi pl ON pl.ma_phan_loai_thiet_bi = tb.ma_phan_loai WHERE tb.ma_thiet_bi = :id
                """),
                {"id": device_id},
            )
        ).first()
        warnings += await _no_sensor_warning(session, rule_id, device)
    return {**await _rule_detail(session, rooms, rule_id), "canh_bao_cau_hinh": warnings}


@router.put("/rules/{rule_id}")
async def update_rule(
    rule_id: int,
    body: RuleUpdate,
    user: dict = Depends(get_current_user),
    session: AsyncSession = Depends(get_session),
):
    """Sửa ngưỡng, mã xử lý, tên; áp dụng ngay cho mọi thiết bị đang gắn."""
    _require_manage(user)
    rooms = await get_room_ids(session, user)
    row = await _load_rule(session, rooms, rule_id, lock=True)
    if row.la_mau:
        raise HTTPException(403, "Template rules are read-only; create a new rule instead")
    if not _editable(row):
        raise HTTPException(403, "Rule is used by devices outside your scope; create a new rule instead")

    upper, upper_code = row.gioi_han_tren, row.ma_xu_ly_tren
    lower, lower_code = row.gioi_han_duoi, row.ma_xu_ly_duoi
    if body.bo_nguong_tren:
        upper = upper_code = None
    if body.bo_nguong_duoi:
        lower = lower_code = None
    upper = body.gioi_han_tren if body.gioi_han_tren is not None else upper
    upper_code = body.ma_xu_ly_tren if body.ma_xu_ly_tren is not None else upper_code
    lower = body.gioi_han_duoi if body.gioi_han_duoi is not None else lower
    lower_code = body.ma_xu_ly_duoi if body.ma_xu_ly_duoi is not None else lower_code
    try:
        validate_rule(row.nguon_du_lieu, upper, upper_code, lower, lower_code)
    except ValueError as exc:
        raise HTTPException(422, str(exc)) from exc

    if row.nguon_du_lieu == "SO_DO" and not has_command(upper_code, lower_code):
        has_actuator = (
            await session.execute(
                text("""
                    SELECT 1 FROM ThietLapRule tl
                    JOIN ThietBiIot tb ON tb.ma_thiet_bi = tl.ma_thiet_bi
                    JOIN PhanLoaiThietBi pl ON pl.ma_phan_loai_thiet_bi = tb.ma_phan_loai
                    WHERE tl.ma_rule = :id AND pl.don_vi_do IS NULL LIMIT 1
                """),
                {"id": rule_id},
            )
        ).first()
        if has_actuator:
            raise HTTPException(
                409, "Remove control devices from this rule before removing its control actions"
            )

    await session.execute(
        text("""
            UPDATE RuleEngine
            SET ten_rule = COALESCE(:ten, ten_rule), thong_tin_mo_ta = COALESCE(:mo_ta, thong_tin_mo_ta),
                gioi_han_tren = :tren, ma_xu_ly_tren = :ma_tren, gioi_han_duoi = :duoi, ma_xu_ly_duoi = :ma_duoi
            WHERE ma_rule = :id
        """),
        {
            "id": rule_id,
            "ten": body.ten_rule,
            "mo_ta": body.thong_tin_mo_ta,
            "tren": upper,
            "ma_tren": upper_code,
            "duoi": lower,
            "ma_duoi": lower_code,
        },
    )
    await session.commit()
    return await _rule_detail(session, rooms, rule_id)


@router.delete("/rules/{rule_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_rule(
    rule_id: int, user: dict = Depends(get_current_user), session: AsyncSession = Depends(get_session)
):
    """Xóa rule (và các dòng gắn) khi chưa có cảnh báo, nhật kí thao tác nào tham chiếu."""
    _require_manage(user)
    rooms = await get_room_ids(session, user)
    row = await _load_rule(session, rooms, rule_id, lock=True)
    if row.la_mau:
        raise HTTPException(403, "Template rules are read-only")
    if not _editable(row):
        raise HTTPException(403, "Rule is used by devices outside your scope")
    if await _has_history(session, rule_id):
        raise HTTPException(409, "Rule has alerts or operation logs; remove its devices instead")
    await session.execute(text("DELETE FROM ThietLapRule WHERE ma_rule = :id"), {"id": rule_id})
    await session.execute(text("DELETE FROM RuleEngine WHERE ma_rule = :id"), {"id": rule_id})
    await session.commit()
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.post("/rules/{rule_id}/devices", status_code=status.HTTP_201_CREATED)
async def add_rule_device(
    rule_id: int,
    body: RuleDeviceAdd,
    user: dict = Depends(get_current_user),
    session: AsyncSession = Depends(get_session),
):
    """Gắn thêm một thiết bị (mẫu chuẩn và rule dùng chung cũng gắn được)."""
    _require_manage(user)
    rooms = await get_room_ids(session, user)
    row = await _load_rule(session, rooms, rule_id)
    device, warnings = await _check_device(
        session,
        rooms,
        body.ma_thiet_bi,
        source=row.nguon_du_lieu,
        sensor_type=row.ma_phan_loai_thiet_bi,
        sensor_type_name=row.ten_phan_loai,
        with_command=has_command(row.ma_xu_ly_tren, row.ma_xu_ly_duoi),
    )
    exists = (
        await session.execute(
            text("SELECT 1 FROM ThietLapRule WHERE ma_rule = :rule_id AND ma_thiet_bi = :device_id"),
            {"rule_id": rule_id, "device_id": body.ma_thiet_bi},
        )
    ).first()
    if exists:
        raise HTTPException(409, "Device already uses this rule")
    try:
        await session.execute(
            text("INSERT INTO ThietLapRule (ma_thiet_bi, ma_rule) VALUES (:device_id, :rule_id)"),
            {"device_id": body.ma_thiet_bi, "rule_id": rule_id},
        )
        await session.commit()
    except OperationalError as exc:
        await session.rollback()
        error = _trigger_error(exc)
        if error is None:
            raise
        raise error from exc
    warnings += await _no_sensor_warning(session, rule_id, device)
    return {**await _rule_detail(session, rooms, rule_id), "canh_bao_cau_hinh": warnings}


@router.delete("/rules/{rule_id}/devices/{device_id}")
async def remove_rule_device(
    rule_id: int,
    device_id: int,
    user: dict = Depends(get_current_user),
    session: AsyncSession = Depends(get_session),
):
    """Gỡ một thiết bị trong phạm vi. Rule người dùng tạo không còn thiết bị: tự xóa (chưa có lịch sử) hoặc bị ẩn."""
    _require_manage(user)
    rooms = await get_room_ids(session, user)
    row = await _load_rule(session, rooms, rule_id, lock=True)
    assigned = (
        await session.execute(
            text("""
                SELECT tb.ma_phong_kho FROM ThietLapRule tl JOIN ThietBiIot tb ON tb.ma_thiet_bi = tl.ma_thiet_bi
                WHERE tl.ma_rule = :rule_id AND tl.ma_thiet_bi = :device_id
            """),
            {"rule_id": rule_id, "device_id": device_id},
        )
    ).scalar()
    if assigned is None or assigned not in rooms:
        raise HTTPException(404, "Device is not assigned to this rule")
    await session.execute(
        text("DELETE FROM ThietLapRule WHERE ma_rule = :rule_id AND ma_thiet_bi = :device_id"),
        {"rule_id": rule_id, "device_id": device_id},
    )
    remaining = (
        await session.execute(text("SELECT COUNT(*) FROM ThietLapRule WHERE ma_rule = :id"), {"id": rule_id})
    ).scalar()
    deleted = False
    if not row.la_mau and remaining == 0 and not await _has_history(session, rule_id):
        await session.execute(text("DELETE FROM RuleEngine WHERE ma_rule = :id"), {"id": rule_id})
        deleted = True
    await session.commit()

    rule = None
    if not deleted:
        try:
            rule = await _rule_detail(session, rooms, rule_id)
        except HTTPException:
            rule = None  # rule người dùng tạo đã có lịch sử, không còn thiết bị nào trong phạm vi: bị ẩn
    return {"da_xoa_rule": deleted, "rule": rule}
