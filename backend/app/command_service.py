"""Đường gửi lệnh duy nhất cho người dùng, lịch trình và rule (nhiệm vụ 10).

Mọi lệnh đều qua execute_command: kiểm tra thiết bị, gửi qua cổng IoT, chờ phản hồi
và ghi đúng một dòng NhatKiThaoTac với đúng một tác nhân. Lệnh bị chặn trước khi gửi
(cảm biến, thiết bị không hoạt động, chưa kết nối, đang có lệnh chờ) không được ghi.
"""

from datetime import UTC, datetime

from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

from app.alert_service import NO_RESPONSE, create_alert, notify_alerts
from app.configuration import config
from app.event_bus import event_bus
from app.iot_gateway import CommandBusy, GatewayUnavailable, iot_gateway

BAT, TAT = 1, 2  # PhanLoaiThaoTac trong V3


class CommandError(Exception):
    def __init__(self, status_code: int, detail: str) -> None:
        super().__init__(detail)
        self.status_code = status_code
        self.detail = detail


async def execute_command(
    session: AsyncSession,
    device_id: int,
    value: int,
    *,
    user_id: int | None = None,
    schedule_id: int | None = None,
    rule_id: int | None = None,
    original_value: str | None = None,
) -> str:
    """Gửi lệnh 1 (bật) hoặc 0 (tắt). Trả THANH_CONG, hoặc ném CommandError.

    original_value: giá trị điều khiển ngay trước lệnh (lịch trình truyền vào để KHOI_PHUC đặt lại đúng giá trị);
    để None thì trigger V7 điền giá trị của lệnh thành công gần nhất."""
    if (user_id is not None) + (schedule_id is not None) + (rule_id is not None) != 1:
        raise ValueError("Exactly one of user_id, schedule_id, rule_id is required")

    row = (
        await session.execute(
            text("""
                SELECT tb.feed_key, tb.ma_phong_kho, tb.trang_thai_hoat_dong, pl.don_vi_do
                FROM ThietBiIot tb
                JOIN PhanLoaiThietBi pl ON pl.ma_phan_loai_thiet_bi = tb.ma_phan_loai
                WHERE tb.ma_thiet_bi = :id
            """),
            {"id": device_id},
        )
    ).first()
    if row is None:
        raise CommandError(404, "Device not found")
    if row.don_vi_do is not None:
        raise CommandError(422, "Sensors cannot receive commands")
    if row.trang_thai_hoat_dong != "HOAT_DONG":
        raise CommandError(409, f"Device is {row.trang_thai_hoat_dong}")

    action = BAT if value == 1 else TAT
    try:
        feedback = await iot_gateway.send_command(row.feed_key, str(value), config.command_timeout_seconds)
    except CommandBusy as exc:
        raise CommandError(409, "Another command for this device is in progress") from exc
    except GatewayUnavailable as exc:
        raise CommandError(503, "Not connected to Adafruit IO") from exc
    except TimeoutError:
        result, error = "HET_THOI_GIAN", CommandError(504, "Device did not respond in time")
    else:
        result = "THANH_CONG" if feedback == "THANH_CONG" else "THAT_BAI"
        error = None if result == "THANH_CONG" else CommandError(502, "Device reported a failure")

    # Từ đây lệnh đã được gửi tới bo mạch: luôn ghi nhật kí.
    # thong_so_goc NULL: trigger (V7) tự điền giá trị của lệnh thành công gần nhất
    now = datetime.now(UTC).replace(tzinfo=None, microsecond=0)
    await session.execute(
        text("""
            INSERT INTO NhatKiThaoTac
                (ma_thiet_bi, ma_nguoi_dung, ma_lich_trinh, ma_rule, thoi_gian_ghi,
                 thong_so_goc, thong_so_moi, ma_thao_tac, ket_qua_thao_tac)
            VALUES (:device_id, :user_id, :schedule_id, :rule_id, :now, :original, :value, :action, :result)
        """),
        {
            "device_id": device_id,
            "user_id": user_id,
            "schedule_id": schedule_id,
            "rule_id": rule_id,
            "now": now,
            "original": original_value,
            "value": str(value),
            "action": action,
            "result": result,
        },
    )
    alert = None
    if result == "HET_THOI_GIAN":
        alert = await create_alert(session, device_id, NO_RESPONSE, now)
    await session.commit()

    await event_bus.publish(
        "device.command_executed",
        {
            "ma_thiet_bi": device_id,
            "ma_phong_kho": row.ma_phong_kho,
            "gia_tri": value,
            "ket_qua": result,
            "ma_nguoi_dung": user_id,
            "ma_lich_trinh": schedule_id,
            "ma_rule": rule_id,
        },
    )
    if alert:
        await notify_alerts(created=[alert])
    if error is not None:
        raise error
    return result