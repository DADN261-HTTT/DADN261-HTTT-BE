"""Rule engine (nhiệm vụ 11): bảng đăng ký mã xử lý và đánh giá rule khi có số đo, pin mới.

- Mỗi ngưỡng một mã xử lý (V8); mỗi mã là một danh sách thao tác đơn vị (RULE_ACTIONS).
  Thêm kiểu xử lý mới chỉ cần thêm một dòng ở đây, không cần migration.
- Cảnh báo chỉ tạo khi giá trị VỪA vượt qua ngưỡng (so với điểm đo trước, pin trước), không lặp ở mỗi điểm đo.
- Lệnh chỉ gửi khi giá trị điều khiển hiện tại khác giá trị cần đặt, tới quạt, máy nén gắn cùng rule
  và cùng phòng với cảm biến; gửi ở tác vụ nền để vòng nhận MQTT không bị kẹt chờ phan-hoi.
- Cấu hình đọc lại từ CSDL ở mỗi lần đánh giá: sửa rule có hiệu lực ngay, không cần nạp lại.
"""

import asyncio
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from typing import Any

from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

from app.alert_service import create_alert, notify_alerts
from app.command_service import CommandError, execute_command
from app.database import SessionLocal
from app.device_monitor import get_timeout_seconds
from app.event_bus import event_bus


@dataclass(frozen=True)
class RuleAction:
    ten: str
    canh_bao: bool  # tạo cảnh báo
    lenh: int | None  # gửi lệnh 1 (bật) / 0 (tắt) tới thiết bị điều khiển gắn cùng rule
    nguon: tuple[str, ...]  # nguồn dữ liệu dùng được mã này


RULE_ACTIONS: dict[str, RuleAction] = {
    "CANH_BAO": RuleAction("Cảnh báo", True, None, ("SO_DO", "PIN")),
    "BAT_THIET_BI": RuleAction("Bật thiết bị điều khiển", False, 1, ("SO_DO",)),
    "TAT_THIET_BI": RuleAction("Tắt thiết bị điều khiển", False, 0, ("SO_DO",)),
    "CANH_BAO_VA_BAT": RuleAction("Cảnh báo và bật thiết bị điều khiển", True, 1, ("SO_DO",)),
    "CANH_BAO_VA_TAT": RuleAction("Cảnh báo và tắt thiết bị điều khiển", True, 0, ("SO_DO",)),
}

# Nguồn dữ liệu người dùng chọn được; MAT_KET_NOI là cấu hình hệ thống (V5), không có ở đây
RULE_SOURCES = {
    "SO_DO": "Số đo của cảm biến, ngưỡng theo đơn vị của loại cảm biến",
    "PIN": "Dung lượng pin (%) của thiết bị, chỉ dùng ngưỡng dưới",
}

# Loại cảnh báo (PhanLoaiCanhBao) theo nguồn và phía bị vượt
ALERT_TYPES = {("SO_DO", "TREN"): 1, ("SO_DO", "DUOI"): 2, ("PIN", "DUOI"): 5}


def validate_rule(
    source: str,
    upper: float | None,
    upper_code: str | None,
    lower: float | None,
    lower_code: str | None,
) -> None:
    """Kiểm tra ngưỡng và mã xử lý của một rule; sai thì ném ValueError (API trả 422)."""
    if upper is None and lower is None:
        raise ValueError("At least one of gioi_han_tren, gioi_han_duoi is required")
    for side, limit, code in (("tren", upper, upper_code), ("duoi", lower, lower_code)):
        if (limit is None) != (code is None):
            raise ValueError(f"gioi_han_{side} and ma_xu_ly_{side} must be set together")
        if code is not None:
            action = RULE_ACTIONS.get(code)
            if action is None:
                raise ValueError(f"Unknown ma_xu_ly_{side}: {code}")
            if source not in action.nguon:
                raise ValueError(f"{code} cannot be used with nguon_du_lieu {source}")
    if upper is not None and lower is not None and lower >= upper:
        raise ValueError("gioi_han_duoi must be less than gioi_han_tren")
    if source == "PIN":
        if upper is not None:
            raise ValueError("Battery rules only use gioi_han_duoi")
        if not 0 < lower <= 100:
            raise ValueError("Battery gioi_han_duoi must be between 0 and 100")


def has_command(upper_code: str | None, lower_code: str | None) -> bool:
    """Rule có gửi lệnh không: chỉ rule như vậy mới gắn được quạt, máy nén."""
    return any(
        code in RULE_ACTIONS and RULE_ACTIONS[code].lenh is not None for code in (upper_code, lower_code)
    )


# ---------------------------------------------------------------------------
# Đánh giá
# ---------------------------------------------------------------------------

_background: set[asyncio.Task] = set()  # giữ tham chiếu để tác vụ nền không bị thu hồi giữa chừng


def _spawn(coro) -> None:
    task = asyncio.create_task(coro)
    _background.add(task)
    task.add_done_callback(_background.discard)


async def _send_command(device_id: int, value: int, rule_id: int) -> None:
    try:
        async with SessionLocal() as session:
            await execute_command(session, device_id, value, rule_id=rule_id)
    except CommandError as exc:
        print(
            f"Rule {rule_id}: lệnh {value} tới thiết bị {device_id} không thành công ({exc.status_code} {exc.detail})"
        )
    except Exception as exc:  # noqa: BLE001 - tác vụ nền: chỉ ghi log, không làm hỏng vòng nhận dữ liệu
        print(f"Rule {rule_id}: lỗi khi gửi lệnh tới thiết bị {device_id}: {exc!r}")


async def _command_targets(session: AsyncSession, rule_id: int, room_id: int, value: int) -> list[int]:
    """Quạt, máy nén gắn rule, cùng phòng, đang hoạt động, có giá trị điều khiển khác giá trị cần đặt."""
    rows = await session.execute(
        text("""
            SELECT tb.ma_thiet_bi
            FROM ThietLapRule tl
            JOIN ThietBiIot tb ON tb.ma_thiet_bi = tl.ma_thiet_bi
            JOIN PhanLoaiThietBi pl ON pl.ma_phan_loai_thiet_bi = tb.ma_phan_loai
            WHERE tl.ma_rule = :rule_id AND tb.ma_phong_kho = :room_id
              AND pl.don_vi_do IS NULL AND tb.trang_thai_hoat_dong = 'HOAT_DONG'
              AND NOT ((
                  SELECT bg.gia_tri_thong_so FROM BangGhiDuLieu bg
                  WHERE bg.ma_thiet_bi = tb.ma_thiet_bi
                  ORDER BY bg.thoi_gian_ghi DESC LIMIT 1
              ) <=> :value)
        """),
        {"rule_id": rule_id, "room_id": room_id, "value": value},
    )
    return list(rows.scalars().all())


def _crossed_side(value: float, previous: float | None, rule: Any) -> tuple[str | None, bool]:
    """Phía bị vượt ('TREN', 'DUOI' hoặc None) và có phải vừa vượt qua không (so với giá trị trước)."""
    if rule.gioi_han_tren is not None and value > rule.gioi_han_tren:
        return "TREN", previous is None or previous <= rule.gioi_han_tren
    if rule.gioi_han_duoi is not None and value < rule.gioi_han_duoi:
        return "DUOI", previous is None or previous >= rule.gioi_han_duoi
    return None, False


async def evaluate_rules(
    device_id: int, source: str, value: float, previous: float | None, seen_at: datetime
) -> tuple[list[dict], list[tuple[int, int, int]]]:
    """Đánh giá mọi rule nguồn `source` gắn với thiết bị. Trả (cảnh báo đã tạo, lệnh cần gửi)."""
    created: list[dict] = []
    commands: list[tuple[int, int, int]] = []
    async with SessionLocal() as session, session.begin():
        rules = (
            await session.execute(
                text("""
                    SELECT r.ma_rule, r.gioi_han_tren, r.ma_xu_ly_tren, r.gioi_han_duoi, r.ma_xu_ly_duoi,
                           tb.ma_phong_kho
                    FROM ThietLapRule tl
                    JOIN RuleEngine r ON r.ma_rule = tl.ma_rule
                    JOIN ThietBiIot tb ON tb.ma_thiet_bi = tl.ma_thiet_bi
                    JOIN PhanLoaiThietBi pl ON pl.ma_phan_loai_thiet_bi = tb.ma_phan_loai
                    WHERE tl.ma_thiet_bi = :id AND r.nguon_du_lieu = :source
                      AND tb.trang_thai_hoat_dong <> 'NGUNG_SU_DUNG'
                      AND (r.nguon_du_lieu = 'PIN' OR (pl.don_vi_do IS NOT NULL
                           AND tb.ma_phan_loai = r.ma_phan_loai_thiet_bi))
                    ORDER BY r.ma_rule
                """),
                {"id": device_id, "source": source},
            )
        ).all()
        for rule in rules:
            side, just_crossed = _crossed_side(value, previous, rule)
            if side is None:
                continue
            code = rule.ma_xu_ly_tren if side == "TREN" else rule.ma_xu_ly_duoi
            action = RULE_ACTIONS.get(code)
            if action is None:
                print(f"Rule {rule.ma_rule}: bỏ qua mã xử lý chưa đăng ký {code!r}")
                continue
            if action.canh_bao and just_crossed and (source, side) in ALERT_TYPES:
                alert = await create_alert(
                    session,
                    device_id,
                    ALERT_TYPES[(source, side)],
                    seen_at,
                    rule_id=rule.ma_rule,
                    value=value,
                    threshold=rule.gioi_han_tren if side == "TREN" else rule.gioi_han_duoi,
                )
                if alert:
                    created.append(alert)
            if action.lenh is not None:
                targets = await _command_targets(session, rule.ma_rule, rule.ma_phong_kho, action.lenh)
                commands.extend((target, action.lenh, rule.ma_rule) for target in targets)
    return created, commands


async def _run(device_id: int, source: str, value: float, previous: float | None, seen_at: datetime) -> None:
    created, commands = await evaluate_rules(device_id, source, value, previous, seen_at)
    await notify_alerts(created=created)  # sau khi commit
    sent: set[tuple[int, int]] = set()
    for target, command, rule_id in commands:
        if (target, command) not in sent:  # hai rule cùng muốn bật một quạt: chỉ gửi một lệnh
            sent.add((target, command))
            _spawn(_send_command(target, command, rule_id))


async def on_telemetry(data: dict) -> None:
    """telemetry.created: đánh giá rule số đo với điểm mới nhất, còn đủ mới."""
    device_id = data["ma_thiet_bi"]
    value = float(data["gia_tri_thong_so"])
    seen_at = datetime.fromisoformat(data["thoi_gian_ghi"]).astimezone(UTC).replace(tzinfo=None)
    now = datetime.now(UTC).replace(tzinfo=None)
    async with SessionLocal() as session:
        # Điểm đọc bù cũ: không ra lệnh, không cảnh báo theo dữ liệu đã qua
        if now - seen_at > timedelta(seconds=await get_timeout_seconds(session)):
            return
        rows = (
            await session.execute(
                text("""
                    SELECT
                        EXISTS (SELECT 1 FROM BangGhiDuLieu WHERE ma_thiet_bi = :id AND thoi_gian_ghi > :t) AS co_moi_hon,
                        (SELECT gia_tri_thong_so FROM BangGhiDuLieu
                         WHERE ma_thiet_bi = :id AND thoi_gian_ghi < :t
                         ORDER BY thoi_gian_ghi DESC LIMIT 1) AS gia_tri_truoc
                """),
                {"id": device_id, "t": seen_at},
            )
        ).one()
    if rows.co_moi_hon:
        return
    await _run(device_id, "SO_DO", value, rows.gia_tri_truoc, seen_at)


async def on_battery_changed(data: dict) -> None:
    """device.battery_changed (device_status.save_board_status): đánh giá rule pin."""
    seen_at = datetime.fromisoformat(data["thoi_gian_cap_nhat"]).astimezone(UTC).replace(tzinfo=None)
    await _run(data["ma_thiet_bi"], "PIN", float(data["pin_moi"]), data["pin_cu"], seen_at)


event_bus.subscribe("telemetry.created", on_telemetry)
event_bus.subscribe("device.battery_changed", on_battery_changed)
