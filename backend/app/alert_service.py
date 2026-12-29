"""Ghi, đọc cảnh báo và thông báo lên EventBus (nhiệm vụ 17, 18; dùng lại ở 11).

Người gọi tự quản lý giao dịch: gọi create_alert / close_system_alerts / escalate_overdue_alerts
trong giao dịch, rồi notify_alerts sau khi commit, để không báo một cảnh báo chưa được lưu.
Mọi sự kiện alert.* và API /api/alerts dùng chung một dạng JSON (alert_json).
"""

from datetime import UTC, datetime, timedelta, timezone
from typing import Any

from sqlalchemy import Row, bindparam, text
from sqlalchemy.ext.asyncio import AsyncSession

from app.event_bus import event_bus

DISCONNECT, NO_RESPONSE = 3, 4  # PhanLoaiCanhBao trong V3
VN_TIME = timezone(timedelta(hours=7))  # Việt Nam không có giờ mùa hè; không cần gói tzdata trên Windows


class _Values(dict):
    """Chỗ trống {…} không có giá trị thì để rỗng thay vì báo lỗi."""

    def __missing__(self, key: str) -> str:
        return ""


def _iso(value: datetime | None) -> str | None:
    return value.replace(tzinfo=UTC).isoformat() if value else None


def _vn_text(value: datetime | None) -> str:
    return value.replace(tzinfo=UTC).astimezone(VN_TIME).strftime("%d/%m/%Y %H:%M") if value else "chưa rõ"


def _number(value: float | None) -> str:
    return "" if value is None else f"{value:g}"


# Nội dung cảnh báo không lưu trong CSDL: dựng lại từ mẫu PhanLoaiCanhBao.thong_tin_mo_ta khi đọc.
# Loại 4 lấy tên thao tác từ lệnh HET_THOI_GIAN gần nhất của thiết bị (ghi cùng thời điểm với cảnh báo).
ALERT_SELECT = """
    SELECT nk.ma_nhat_ki_canh_bao, nk.ma_thiet_bi, tb.ten_thiet_bi, tb.ma_phong_kho, pk.ten_phong_kho,
           nk.ma_canh_bao, pc.ten_phan_loai_canh_bao, pc.thong_tin_mo_ta,
           nk.ma_rule, r.ten_rule, r.gioi_han_tren, r.gioi_han_duoi,
           nk.gia_tri_canh_bao, nk.nguong_canh_bao, pl.don_vi_do, tb.thoi_gian_hoat_dong_lan_cuoi,
           CASE WHEN nk.ma_canh_bao = 4 THEN (
               SELECT pt.ten_phan_loai_thao_tac
               FROM NhatKiThaoTac tt
               JOIN PhanLoaiThaoTac pt ON pt.ma_phan_loai_thao_tac = tt.ma_thao_tac
               WHERE tt.ma_thiet_bi = nk.ma_thiet_bi AND tt.ket_qua_thao_tac = 'HET_THOI_GIAN'
                 AND tt.thoi_gian_ghi <= nk.thoi_gian_phat
               ORDER BY tt.thoi_gian_ghi DESC, tt.ma_nhat_ki_thao_tac DESC
               LIMIT 1
           ) END AS thao_tac,
           nk.thoi_gian_phat, nk.trang_thai_xu_ly,
           nk.ma_nguoi_dung AS ma_nguoi_xu_ly, nd.ten_nguoi_dung AS ten_nguoi_xu_ly,
           nk.thoi_gian_xu_ly, nk.ghi_chu_xu_ly
    FROM NhatKiCanhBao nk
    JOIN ThietBiIot tb ON tb.ma_thiet_bi = nk.ma_thiet_bi
    JOIN PhongKho pk ON pk.ma_phong_kho = tb.ma_phong_kho
    JOIN PhanLoaiThietBi pl ON pl.ma_phan_loai_thiet_bi = tb.ma_phan_loai
    JOIN PhanLoaiCanhBao pc ON pc.ma_phan_loai_canh_bao = nk.ma_canh_bao
    LEFT JOIN RuleEngine r ON r.ma_rule = nk.ma_rule
    LEFT JOIN NguoiDung nd ON nd.ma_nguoi_dung = nk.ma_nguoi_dung
"""


def alert_json(row: Row) -> dict[str, Any]:
    # Thiết bị đã gửi dữ liệu lại thì thời gian hoạt động lần cuối không còn là lúc mất kết nối
    last_seen = row.thoi_gian_hoat_dong_lan_cuoi
    if last_seen and last_seen > row.thoi_gian_phat:
        last_seen = None
    # Ngưỡng lúc phát (V8) để nội dung không đổi khi rule bị sửa; cảnh báo cũ chưa có thì dùng ngưỡng hiện tại
    upper = (
        row.nguong_canh_bao if row.ma_canh_bao == 1 and row.nguong_canh_bao is not None else row.gioi_han_tren
    )
    lower = (
        row.nguong_canh_bao
        if row.ma_canh_bao in (2, 5) and row.nguong_canh_bao is not None
        else row.gioi_han_duoi
    )
    values = _Values(
        thiet_bi=row.ten_thiet_bi,
        gia_tri=_number(row.gia_tri_canh_bao),
        don_vi=row.don_vi_do or "",
        gioi_han_tren=_number(upper),
        gioi_han_duoi=_number(lower),
        thoi_gian_hoat_dong_lan_cuoi=_vn_text(last_seen),
        thao_tac=row.thao_tac or "",
    )
    return {
        "ma_nhat_ki_canh_bao": row.ma_nhat_ki_canh_bao,
        "ma_canh_bao": row.ma_canh_bao,
        "ten_phan_loai_canh_bao": row.ten_phan_loai_canh_bao,
        "noi_dung": (row.thong_tin_mo_ta or "").format_map(values),
        "ma_thiet_bi": row.ma_thiet_bi,
        "ten_thiet_bi": row.ten_thiet_bi,
        "ma_phong_kho": row.ma_phong_kho,
        "ten_phong_kho": row.ten_phong_kho,
        "ma_rule": row.ma_rule,
        "ten_rule": row.ten_rule,
        "gia_tri_canh_bao": row.gia_tri_canh_bao,
        "nguong_canh_bao": row.nguong_canh_bao,
        "don_vi_do": row.don_vi_do,
        "thoi_gian_phat": _iso(row.thoi_gian_phat),
        "trang_thai_xu_ly": row.trang_thai_xu_ly,
        "ma_nguoi_xu_ly": row.ma_nguoi_xu_ly,
        "ten_nguoi_xu_ly": row.ten_nguoi_xu_ly,
        "thoi_gian_xu_ly": _iso(row.thoi_gian_xu_ly),
        "ghi_chu_xu_ly": row.ghi_chu_xu_ly,
    }


async def load_alerts(session: AsyncSession, alert_ids: list[int]) -> list[dict[str, Any]]:
    """Đọc các cảnh báo theo mã, dạng alert_json, mới nhất trước."""
    if not alert_ids:
        return []
    rows = (
        await session.execute(
            text(
                ALERT_SELECT + " WHERE nk.ma_nhat_ki_canh_bao IN :ids ORDER BY nk.thoi_gian_phat DESC"
            ).bindparams(bindparam("ids", expanding=True)),
            {"ids": alert_ids},
        )
    ).all()
    return [alert_json(row) for row in rows]


async def create_alert(
    session: AsyncSession,
    device_id: int,
    alert_type: int,
    now: datetime,
    *,
    rule_id: int | None = None,
    value: float | None = None,
    threshold: float | None = None,
) -> dict[str, Any] | None:
    """Ghi một cảnh báo nếu thiết bị chưa có cảnh báo cùng loại, cùng rule đang mở.
    threshold: ngưỡng bị vượt lúc phát (cảnh báo theo rule), lưu vào nguong_canh_bao.
    Trả dữ liệu cho alert.created, hoặc None nếu đã có cảnh báo đang mở.
    Cảnh báo loại 4: ghi nhật kí lệnh HET_THOI_GIAN trước để nội dung có tên thao tác."""
    already_open = (
        await session.execute(
            text("""
                SELECT 1 FROM NhatKiCanhBao
                WHERE ma_thiet_bi = :device_id AND ma_canh_bao = :alert_type
                  AND ma_rule <=> :rule_id AND trang_thai_xu_ly <> 'DA_XU_LY'
                LIMIT 1
            """),
            {"device_id": device_id, "alert_type": alert_type, "rule_id": rule_id},
        )
    ).first()
    if already_open:
        return None

    result = await session.execute(
        text("""
            INSERT INTO NhatKiCanhBao
                (ma_thiet_bi, ma_rule, thoi_gian_phat, gia_tri_canh_bao, nguong_canh_bao, ma_canh_bao)
            VALUES (:device_id, :rule_id, :now, :value, :threshold, :alert_type)
        """),
        {
            "device_id": device_id,
            "rule_id": rule_id,
            "now": now,
            "value": value,
            "threshold": threshold,
            "alert_type": alert_type,
        },
    )
    return (await load_alerts(session, [result.lastrowid]))[0]


async def close_system_alerts(
    session: AsyncSession, device_ids: list[int], alert_type: int, note: str, now: datetime
) -> list[dict[str, Any]]:
    """Đóng cảnh báo không có rule (hệ thống tạo) đang mở của các thiết bị; hợp lệ từ V6.
    Trả dữ liệu cho alert.resolved."""
    if not device_ids:
        return []
    alert_ids = (
        (
            await session.execute(
                text("""
                    SELECT ma_nhat_ki_canh_bao FROM NhatKiCanhBao
                    WHERE ma_thiet_bi IN :ids AND ma_canh_bao = :alert_type
                      AND ma_rule IS NULL AND trang_thai_xu_ly <> 'DA_XU_LY'
                """).bindparams(bindparam("ids", expanding=True)),
                {"ids": device_ids, "alert_type": alert_type},
            )
        )
        .scalars()
        .all()
    )
    if not alert_ids:
        return []
    await session.execute(
        text("""
            UPDATE NhatKiCanhBao
            SET trang_thai_xu_ly = 'DA_XU_LY', thoi_gian_xu_ly = GREATEST(:now, thoi_gian_phat),
                ghi_chu_xu_ly = :note
            WHERE ma_nhat_ki_canh_bao IN :alert_ids
        """).bindparams(bindparam("alert_ids", expanding=True)),
        {"now": now, "note": note, "alert_ids": alert_ids},
    )
    return [{**alert, "tu_dong": True} for alert in await load_alerts(session, alert_ids)]


async def escalate_overdue_alerts(session: AsyncSession, now: datetime, minutes: int) -> list[dict[str, Any]]:
    """UC08-A3: cảnh báo CHUA_XU_LY quá `minutes` phút chuyển DA_LEO_THANG. Trả dữ liệu cho alert.escalated."""
    alert_ids = (
        (
            await session.execute(
                text("""
                    SELECT ma_nhat_ki_canh_bao FROM NhatKiCanhBao
                    WHERE trang_thai_xu_ly = 'CHUA_XU_LY' AND thoi_gian_phat <= :cutoff
                    FOR UPDATE
                """),
                {"cutoff": now - timedelta(minutes=minutes)},
            )
        )
        .scalars()
        .all()
    )
    if not alert_ids:
        return []
    await session.execute(
        text("""
            UPDATE NhatKiCanhBao SET trang_thai_xu_ly = 'DA_LEO_THANG'
            WHERE ma_nhat_ki_canh_bao IN :ids AND trang_thai_xu_ly = 'CHUA_XU_LY'
        """).bindparams(bindparam("ids", expanding=True)),
        {"ids": alert_ids},
    )
    return [{**alert, "tu_dong": True} for alert in await load_alerts(session, alert_ids)]


async def notify_alerts(
    created: list[dict[str, Any]] | None = None,
    resolved: list[dict[str, Any]] | None = None,
    escalated: list[dict[str, Any]] | None = None,
) -> None:
    """Phát alert.created / alert.resolved / alert.escalated; chỉ gọi sau khi giao dịch đã commit."""
    for payload in created or []:
        await event_bus.publish("alert.created", payload)
    for payload in resolved or []:
        await event_bus.publish("alert.resolved", payload)
    for payload in escalated or []:
        await event_bus.publish("alert.escalated", payload)
