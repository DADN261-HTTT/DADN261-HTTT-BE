"""Lịch trình tự động (nhiệm vụ 16): bảng mã xử lý, tính khung giờ theo giờ Việt Nam và bộ chạy lịch.

- Giờ trong LichTrinhTuDong là giờ Việt Nam (UTC+7 cố định, không có giờ mùa hè), kiểu TIME (V8).
  Giờ kết thúc nhỏ hơn giờ bắt đầu: lịch qua đêm. Ngày trong tuần tính theo ngày của giờ bắt đầu.
- Mỗi lịch có hai mốc: ma_xu_ly_bat_dau chạy khi vào khung giờ, ma_xu_ly_ket_thuc khi ra khỏi khung giờ.
  KHOI_PHUC đặt lại giá trị trước khi lịch bắt đầu, chỉ khi lệnh lúc bắt đầu thành công và giá trị hiện tại
  vẫn là giá trị lịch đã đặt (người dùng, rule đã đổi giữa chừng thì giữ nguyên).
- Lệnh chỉ gửi khi giá trị điều khiển hiện tại khác giá trị cần đặt; mọi lệnh đi qua command_service.
  Mốc không cần gửi lệnh vẫn ghi NhatKiThaoTac với ket_qua_thao_tac = BO_QUA và lý do trong ghi_chu (V10).
- Bộ chạy kiểm tra mỗi phút. Mỗi mốc của mỗi lần chạy chỉ thực hiện một lần; mốc đã xong suy ra từ
  NhatKiThaoTac nên khởi động lại backend vẫn chạy bù đúng mốc bị lỡ, không chạy lại mốc đã xong.
- Lệnh bị chặn trước khi gửi (thiết bị mất kết nối, chưa nối Adafruit IO, đang có lệnh chờ) chưa được ghi
  nhật kí và thử lại ở phút sau, cho tới khi hết mốc đó.

Hạn chế hiện tại:
- Lệnh đã gửi mà HET_THOI_GIAN hoặc THAT_BAI (mốc bắt đầu cũng như mốc kết thúc) không gửi lại: giữ một lần
  gửi như QoS 1 của MQTT, cảnh báo loại 4 báo cho người phụ trách. Sau lệnh bắt đầu không thành công, KHOI_PHUC
  ghi BO_QUA; mã kết thúc BAT/TAT vẫn xét như thường (thường là BO_QUA vì thiết bị chưa đổi trạng thái).
- Mốc bắt đầu không chạy được suốt khung giờ (backend tắt, thiết bị mất kết nối suốt khung giờ) thì cả hai mốc
  của lần đó bị bỏ và không có dòng nhật kí nào.
- Gỡ thiết bị khỏi lịch giữa khung giờ thì mốc kết thúc không chạy cho thiết bị đó (API nhắc).
- Lịch và rule cùng điều khiển một thiết bị: không phân xử, chỉ nhắc trong canh_bao_cau_hinh.
"""

import asyncio
from dataclasses import dataclass
from datetime import UTC, date, datetime, time, timedelta, timezone
from typing import Any

from apscheduler.schedulers.asyncio import AsyncIOScheduler
from sqlalchemy import text

from app.command_service import CommandError, execute_command
from app.database import SessionLocal
from app.device_status import control_number

VN_TZ = timezone(timedelta(hours=7), "UTC+07:00")
WEEKDAYS = ("T2", "T3", "T4", "T5", "T6", "T7", "CN")  # date.weekday(): 0 = thứ Hai
WEEK_SECONDS = 7 * 24 * 3600
BAT_DAU, KET_THUC = "BAT_DAU", "KET_THUC"


@dataclass(frozen=True)
class ScheduleAction:
    ten: str
    gia_tri: int | None  # 1 bật, 0 tắt; None: khôi phục giá trị trước khi lịch bắt đầu
    moc: tuple[str, ...]  # mốc dùng được mã này


SCHEDULE_ACTIONS: dict[str, ScheduleAction] = {
    "BAT_THIET_BI": ScheduleAction("Bật thiết bị", 1, (BAT_DAU, KET_THUC)),
    "TAT_THIET_BI": ScheduleAction("Tắt thiết bị", 0, (BAT_DAU, KET_THUC)),
    "KHOI_PHUC": ScheduleAction("Khôi phục giá trị trước khi lịch bắt đầu", None, (KET_THUC,)),
}


def validate_schedule(start: time, end: time, days: list[str], start_code: str, end_code: str) -> None:
    """Kiểm tra cấu hình một lịch; sai thì ném ValueError (API trả 422)."""
    for value, name in ((start, "thoi_gian_bat_dau"), (end, "thoi_gian_ket_thuc")):
        if value.second or value.microsecond or value.tzinfo:
            raise ValueError(f"{name} must be HH:MM (Vietnam time, no seconds or time zone)")
    if start == end:
        raise ValueError("thoi_gian_ket_thuc must differ from thoi_gian_bat_dau")
    if not days:
        raise ValueError("thoi_gian_trong_tuan needs at least one day")
    unknown = [day for day in days if day not in WEEKDAYS]
    if unknown:
        raise ValueError(f"Unknown days: {unknown} (use {', '.join(WEEKDAYS)})")
    if len(set(days)) != len(days):
        raise ValueError("thoi_gian_trong_tuan has duplicates")
    for code, moc, name in (
        (start_code, BAT_DAU, "ma_xu_ly_bat_dau"),
        (end_code, KET_THUC, "ma_xu_ly_ket_thuc"),
    ):
        action = SCHEDULE_ACTIONS.get(code)
        if action is None:
            raise ValueError(f"Unknown {name}: {code}")
        if moc not in action.moc:
            raise ValueError(f"{code} cannot be used for {name}")
    if start_code == end_code:
        raise ValueError("ma_xu_ly_bat_dau and ma_xu_ly_ket_thuc must differ")


# ---------------------------------------------------------------------------
# Khung giờ
# ---------------------------------------------------------------------------


def to_time(value: Any) -> time:
    """aiomysql trả cột TIME dưới dạng timedelta."""
    if isinstance(value, time):
        return value
    seconds = int(value.total_seconds()) % 86400
    return time(seconds // 3600, seconds // 60 % 60, seconds % 60)


def parse_days(value: Any) -> list[str]:
    """Cột SET trả chuỗi 'T2,T4' (hoặc set); giữ thứ tự T2..CN."""
    items = value if isinstance(value, (set, list, tuple)) else str(value or "").split(",")
    return [day for day in WEEKDAYS if day in items]


def _seconds(value: time) -> int:
    return value.hour * 3600 + value.minute * 60 + value.second


def duration(start: time, end: time) -> timedelta:
    return timedelta(seconds=(_seconds(end) - _seconds(start)) % 86400)


def week_intervals(start: time, end: time, days: list[str]) -> list[tuple[int, int]]:
    """Các khoảng [đầu, cuối) tính bằng giây từ 00:00 thứ Hai; lịch qua đêm CN chuyển sang thứ Hai."""
    length = int(duration(start, end).total_seconds())
    result = []
    for day in days:
        begin = WEEKDAYS.index(day) * 86400 + _seconds(start)
        finish = begin + length
        if finish <= WEEK_SECONDS:
            result.append((begin, finish))
        else:
            result += [(begin, WEEK_SECONDS), (0, finish - WEEK_SECONDS)]
    return result


def overlaps(a: list[tuple[int, int]], b: list[tuple[int, int]]) -> bool:
    return any(s1 < e2 and s2 < e1 for s1, e1 in a for s2, e2 in b)


def last_start(start: time, days: list[str], now: datetime) -> datetime | None:
    """Lần bắt đầu gần nhất không muộn hơn now (giờ Việt Nam)."""
    today = now.astimezone(VN_TZ).date()
    for back in range(8):
        day: date = today - timedelta(days=back)
        begin = datetime.combine(day, start, VN_TZ)
        if WEEKDAYS[day.weekday()] in days and begin <= now:
            return begin
    return None


def next_start(start: time, days: list[str], now: datetime) -> datetime | None:
    today = now.astimezone(VN_TZ).date()
    for ahead in range(8):
        day = today + timedelta(days=ahead)
        begin = datetime.combine(day, start, VN_TZ)
        if WEEKDAYS[day.weekday()] in days and begin > now:
            return begin
    return None


def current_window(
    start: time, end: time, days: list[str], now: datetime
) -> tuple[datetime, datetime] | None:
    """Khung giờ đang chứa now, nếu có."""
    begin = last_start(start, days, now)
    if begin is None:
        return None
    finish = begin + duration(start, end)
    return (begin, finish) if now < finish else None


def _utc(value: datetime) -> datetime:
    return value.astimezone(UTC).replace(tzinfo=None)


# ---------------------------------------------------------------------------
# Bộ chạy lịch
# ---------------------------------------------------------------------------

# (mã lịch, mã thiết bị, lần bắt đầu, mốc) đã xong: chỉ là bộ nhớ đệm để khỏi đọc nhật kí mỗi phút.
# Mốc nào đã xong luôn suy ra được từ NhatKiThaoTac (V10 ghi cả mốc không cần gửi lệnh), nên khởi động
# lại backend không làm mất mốc. Chỉ giữ các lần trong 8 ngày gần nhất.
_done: set[tuple[int, int, datetime, str]] = set()

BAT, TAT, DAT_GIA_TRI = 1, 2, 3  # PhanLoaiThaoTac (V3)

# Lý do ghi vào ghi_chu của dòng BO_QUA (V10)
DA_DUNG_TRANG_THAI = "Thiết bị đã ở trạng thái cần đặt"
KHONG_DOI_LUC_BAT_DAU = "Lịch không đổi giá trị lúc bắt đầu, không có gì để khôi phục"
BAT_DAU_KHONG_THANH_CONG = "Lệnh lúc bắt đầu không thành công ({}), không khôi phục"
CHUA_BIET_GIA_TRI_CU = "Chưa biết giá trị trước khi lịch bắt đầu, không khôi phục"
DA_BI_DOI = "Giá trị đã bị đổi giữa khung giờ (hiện tại {}), không khôi phục"
DA_O_GIA_TRI_CU = "Thiết bị đã ở giá trị trước khi lịch bắt đầu"


@dataclass
class Step:
    schedule_id: int
    device_id: int
    begin: datetime  # lần bắt đầu (giờ Việt Nam) của lần chạy đang xét
    finish: datetime
    moc: str
    code: str

    @property
    def key(self) -> tuple[int, int, datetime, str]:
        return (self.schedule_id, self.device_id, self.begin, self.moc)


@dataclass
class Decision:
    """Kết quả xét một mốc: send = giá trị cần gửi; skip = (thong_so_moi, lý do) để ghi BO_QUA;
    cả hai None: mốc đã xong từ trước hoặc không có gì để làm (không ghi nhật kí)."""

    send: int | None = None
    skip: tuple[str, str] | None = None


async def _logged(session, step: Step, since: datetime, until: datetime | None) -> Any:
    """Dòng nhật kí gần nhất của lịch cho thiết bị trong [since, until) (giờ UTC trong CSDL)."""
    return (
        await session.execute(
            text(f"""
                SELECT thong_so_goc, thong_so_moi, ket_qua_thao_tac FROM NhatKiThaoTac
                WHERE ma_lich_trinh = :schedule_id AND ma_thiet_bi = :device_id AND thoi_gian_ghi >= :since
                  {"AND thoi_gian_ghi < :until" if until else ""}
                ORDER BY thoi_gian_ghi DESC, ma_nhat_ki_thao_tac DESC LIMIT 1
            """),
            {
                "schedule_id": step.schedule_id,
                "device_id": step.device_id,
                "since": _utc(since),
                "until": until and _utc(until),
            },
        )
    ).first()


def _set_value(value: int, current: str | None) -> Decision:
    """BAT_THIET_BI / TAT_THIET_BI: gửi khi giá trị hiện tại khác, ngược lại ghi BO_QUA."""
    if current == str(value):
        return Decision(skip=(str(value), DA_DUNG_TRANG_THAI))
    return Decision(send=value)


async def _plan(session, step: Step, current: str | None) -> Decision:
    if step.moc == BAT_DAU:
        if await _logged(session, step, step.begin, step.finish):
            return Decision()  # mốc bắt đầu của lần này đã ghi nhật kí
        return _set_value(SCHEDULE_ACTIONS[step.code].gia_tri, current)

    if await _logged(session, step, step.finish, None):
        return Decision()  # mốc kết thúc đã ghi nhật kí
    started = await _logged(session, step, step.begin, step.finish)
    if started is None:
        # Mốc bắt đầu của lần này không chạy (backend tắt suốt khung giờ, thiết bị mất kết nối suốt khung giờ,
        # lịch tạo hoặc gắn sau khi khung giờ kết thúc): không có lần chạy nào để kết thúc
        return Decision()
    action = SCHEDULE_ACTIONS[step.code]
    if action.gia_tri is not None:
        return _set_value(action.gia_tri, current)

    # KHOI_PHUC: chỉ khi lịch đã đổi giá trị thành công lúc bắt đầu và chưa ai đổi lại
    target = started.thong_so_goc or current or started.thong_so_moi
    if started.ket_qua_thao_tac == "BO_QUA":
        return Decision(skip=(target, KHONG_DOI_LUC_BAT_DAU))
    if started.ket_qua_thao_tac != "THANH_CONG":
        return Decision(skip=(target, BAT_DAU_KHONG_THANH_CONG.format(started.ket_qua_thao_tac)))
    if started.thong_so_goc is None:
        return Decision(skip=(target, CHUA_BIET_GIA_TRI_CU))
    if current != started.thong_so_moi:
        return Decision(skip=(target, DA_BI_DOI.format(current if current is not None else "chưa rõ")))
    if started.thong_so_goc == current:
        return Decision(skip=(target, DA_O_GIA_TRI_CU))
    return Decision(send=int(float(started.thong_so_goc)))


async def _log_skip(session, step: Step, current: str | None, target: str, note: str) -> None:
    """Ghi BO_QUA (V10). thong_so_goc NULL thì trigger V7 điền giá trị của lệnh thành công gần nhất."""
    action = {"1": BAT, "0": TAT}.get(target, DAT_GIA_TRI)
    await session.execute(
        text("""
            INSERT INTO NhatKiThaoTac (ma_thiet_bi, ma_lich_trinh, thoi_gian_ghi, thong_so_goc, thong_so_moi,
                                       ma_thao_tac, ket_qua_thao_tac, ghi_chu)
            VALUES (:device_id, :schedule_id, :now, :current, :target, :action, 'BO_QUA', :note)
        """),
        {
            "device_id": step.device_id,
            "schedule_id": step.schedule_id,
            "now": datetime.now(UTC).replace(tzinfo=None, microsecond=0),
            "current": current,
            "target": target,
            "action": action,
            "note": note,
        },
    )
    await session.commit()


async def _run_step(step: Step) -> None:
    async with SessionLocal() as session:
        current_raw = (
            await session.execute(
                text("""
                    SELECT gia_tri_thong_so FROM BangGhiDuLieu WHERE ma_thiet_bi = :id
                    ORDER BY thoi_gian_ghi DESC LIMIT 1
                """),
                {"id": step.device_id},
            )
        ).scalar()
        current = None if current_raw is None else str(control_number(current_raw))
        decision = await _plan(session, step, current)
        if decision.skip is not None:
            await _log_skip(session, step, current, *decision.skip)
        await session.rollback()  # kết thúc giao dịch đọc trước khi gửi lệnh
        if decision.send is None:
            _done.add(step.key)
            return
        try:
            await execute_command(
                session, step.device_id, decision.send, schedule_id=step.schedule_id, original_value=current
            )
        except CommandError as exc:
            if exc.status_code in (409, 503):
                print(
                    f"Lịch {step.schedule_id}: thiết bị {step.device_id} chưa nhận lệnh ({exc.detail}), thử lại sau"
                )
                return  # chưa gửi được: phút sau thử lại
            # HET_THOI_GIAN, THAT_BAI: đã ghi nhật kí (và cảnh báo loại 4 nếu hết giờ), không gửi lại
            print(
                f"Lịch {step.schedule_id}: lệnh {decision.send} tới thiết bị {step.device_id}: {exc.detail}"
            )
        _done.add(step.key)


async def _run_device(steps: list[Step]) -> None:
    """Các mốc của cùng một thiết bị chạy lần lượt (kết thúc lịch trước rồi mới bắt đầu lịch sau)."""
    for step in sorted(steps, key=lambda s: (s.moc != KET_THUC, s.schedule_id)):
        try:
            await _run_step(step)
        except Exception as exc:  # noqa: BLE001 - tác vụ nền: lỗi một mốc không chặn các mốc khác
            print(f"Lịch {step.schedule_id}: lỗi ở thiết bị {step.device_id}: {exc!r}")


async def run_due_schedules(now: datetime | None = None) -> None:
    """Chạy các mốc đến hạn của mọi lịch đang gắn thiết bị hoạt động. Đọc cấu hình mới ở mỗi lần."""
    now = (now or datetime.now(VN_TZ)).astimezone(VN_TZ)
    async with SessionLocal() as session:
        rows = (
            await session.execute(
                text("""
                    SELECT lt.ma_lich_trinh, lt.thoi_gian_bat_dau, lt.thoi_gian_ket_thuc, lt.thoi_gian_trong_tuan,
                           lt.ma_xu_ly_bat_dau, lt.ma_xu_ly_ket_thuc, tl.ma_thiet_bi
                    FROM ThietLapLich tl
                    JOIN LichTrinhTuDong lt ON lt.ma_lich_trinh = tl.ma_lich_trinh
                    JOIN ThietBiIot tb ON tb.ma_thiet_bi = tl.ma_thiet_bi
                    WHERE tb.trang_thai_hoat_dong <> 'NGUNG_SU_DUNG'
                    ORDER BY tl.ma_thiet_bi, lt.ma_lich_trinh
                """)
            )
        ).all()

    by_device: dict[int, list[Step]] = {}
    for row in rows:
        start, end = to_time(row.thoi_gian_bat_dau), to_time(row.thoi_gian_ket_thuc)
        days = parse_days(row.thoi_gian_trong_tuan)
        begin = last_start(start, days, now)
        if begin is None:
            continue
        finish = begin + duration(start, end)
        moc, code = (BAT_DAU, row.ma_xu_ly_bat_dau) if now < finish else (KET_THUC, row.ma_xu_ly_ket_thuc)
        if code not in SCHEDULE_ACTIONS:
            print(f"Lịch {row.ma_lich_trinh}: bỏ qua mã xử lý chưa đăng ký {code!r}")
            continue
        step = Step(row.ma_lich_trinh, row.ma_thiet_bi, begin, finish, moc, code)
        if step.key not in _done:
            by_device.setdefault(row.ma_thiet_bi, []).append(step)

    await asyncio.gather(*(_run_device(steps) for steps in by_device.values()))
    cutoff = now - timedelta(days=8)
    _done.difference_update({key for key in _done if key[2] < cutoff})


class ScheduleRunner:
    def __init__(self) -> None:
        self._scheduler = AsyncIOScheduler(timezone=VN_TZ)

    def start(self) -> None:
        if not self._scheduler.running:
            # Mỗi phút ở giây 0; chạy ngay một lần khi khởi động để đọc bù mốc bị lỡ
            self._scheduler.add_job(
                run_due_schedules,
                trigger="cron",
                second=0,
                id="run_due_schedules",
                replace_existing=True,
                max_instances=1,
                coalesce=True,
                next_run_time=datetime.now(VN_TZ) + timedelta(seconds=5),
            )
            self._scheduler.start()

    def stop(self) -> None:
        if self._scheduler.running:
            self._scheduler.shutdown(wait=False)


schedule_runner = ScheduleRunner()