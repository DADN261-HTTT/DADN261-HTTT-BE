"""Đường gửi lệnh duy nhất cho người dùng, lịch trình và rule (nhiệm vụ 10).

Mọi lệnh đều qua execute_command: kiểm tra thiết bị, gửi qua cổng IoT, chờ phản hồi
và ghi đúng một dòng NhatKiThaoTac với đúng một tác nhân.
"""

from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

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
) -> str:
    """Gửi lệnh 1 (bật) hoặc 0 (tắt). Trả THANH_CONG, hoặc ghi nhật kí rồi ném CommandError."""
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

    error: CommandError | None = None
    if row.trang_thai_hoat_dong != "HOAT_DONG":
        result = "THAT_BAI"
        error = CommandError(409, f"Device is {row.trang_thai_hoat_dong}")
    else:
        try:
            feedback = await iot_gateway.send_command(
                row.feed_key, str(value), config.command_timeout_seconds
            )
        except CommandBusy as exc:  # lệnh trước chưa xong: không gửi, không ghi nhật kí
            raise CommandError(409, "Another command for this device is in progress") from exc
        except GatewayUnavailable:
            result = "THAT_BAI"
            error = CommandError(503, "Not connected to Adafruit IO")
        except TimeoutError:
            result = "HET_THOI_GIAN"
            error = CommandError(504, "Device did not respond in time")
        else:
            result = "THANH_CONG" if feedback == "THANH_CONG" else "THAT_BAI"
            if result == "THAT_BAI":
                error = CommandError(502, "Device reported a failure")

    # thong_so_goc để NULL: trigger NhatKiThaoTac_BI_luu_vet_du_lieu tự điền giá trị của lệnh trước
    await session.execute(
        text("""
            INSERT INTO NhatKiThaoTac
                (ma_thiet_bi, ma_nguoi_dung, ma_lich_trinh, ma_rule, thong_so_moi, ma_thao_tac, ket_qua_thao_tac)
            VALUES (:device_id, :user_id, :schedule_id, :rule_id, :value, :action, :result)
        """),
        {
            "device_id": device_id,
            "user_id": user_id,
            "schedule_id": schedule_id,
            "rule_id": rule_id,
            "value": str(value),
            "action": BAT if value == 1 else TAT,
            "result": result,
        },
    )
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
    if error is not None:
        raise error
    return result
