"""Adapter kết nối Adafruit IO (MQTT tức thời + REST đọc bù theo header Link)."""

import asyncio
import json
import re
import ssl
from datetime import UTC, datetime
from typing import Any

import aiomqtt
import httpx

from app.configuration import config
from app.database import SessionLocal
from app.device_status import save_board_status, save_control_value
from app.event_bus import event_bus
from app.telemetry import get_latest_recorded_at, get_sensor_feeds, parse_utc_timestamp, save_telemetry_point

AIO_API = "https://io.adafruit.com/api/v2"
LINK_NEXT_RE = re.compile(r'<([^>]+)>;\s*rel="next"')
PAGE_LIMIT = 1000


class FeedError(Exception):
    """Không tạo hoặc kiểm tra được feed trên Adafruit IO."""


class FeedLimitError(FeedError):
    """Tài khoản Adafruit IO đã dùng hết số feed cho phép (gói Free: 10)."""


class GatewayUnavailable(Exception):
    """Backend chưa kết nối MQTT tới Adafruit IO nên không gửi được lệnh."""


class CommandBusy(Exception):
    """Thiết bị đang có một lệnh chờ phản hồi."""


class AdafruitIoTGateway:
    def __init__(self) -> None:
        self._task: asyncio.Task[None] | None = None
        self._stop_event = asyncio.Event()
        self._feed_map: dict[str, int] = {}
        self._client: aiomqtt.Client | None = None
        self._background: set[asyncio.Task[None]] = set()
        # mảng giá trị feed đã gửi và đang chờ phản hồi
        self._pending: dict[str, tuple[str, asyncio.Future[str]]] = {}

    async def start(self) -> None:
        if not config.aio_username or not config.aio_key:
            print("Cảnh báo: Chưa cấu hình AIO_USERNAME hoặc AIO_KEY trong .env; bỏ qua khởi động MQTT.")
            return
        self._stop_event.clear()
        self._task = asyncio.create_task(self._run_loop())

    async def stop(self) -> None:
        self._stop_event.set()
        if self._task:
            self._task.cancel()
            try:
                await self._task
            except asyncio.CancelledError:
                pass

    @staticmethod
    def _topic(feed_key: str) -> str:
        return f"{config.aio_username}/feeds/{feed_key}/json"

    async def ensure_feed(self, feed_key: str) -> bool:
        """Tạo feed trên Adafruit IO
        Trả True nếu tạo thành công, False nếu feed đã có hoặc sai cấu hình Adafruit IO.
        Ném FeedLimitError khi đã đủ hạn mức feed, FeedError với các lỗi khác.
        """
        if not config.aio_username or not config.aio_key:
            return False
        url = f"{AIO_API}/{config.aio_username}/feeds"
        headers = {"X-AIO-Key": config.aio_key}
        try:
            async with httpx.AsyncClient(timeout=20.0) as client:
                resp = await client.get(url, headers=headers)
                resp.raise_for_status()
                existing = {feed["key"] for feed in resp.json()}
                if feed_key in existing:
                    return False
                if len(existing) >= config.aio_feed_limit:
                    raise FeedLimitError(f"{len(existing)}/{config.aio_feed_limit} feeds already used")
                resp = await client.post(
                    url, headers=headers, json={"feed": {"name": feed_key, "key": feed_key}}
                )
                resp.raise_for_status()
        except httpx.HTTPStatusError as exc:
            raise FeedError(
                f"Adafruit IO returned {exc.response.status_code}: {exc.response.text[:200]}"
            ) from exc
        except httpx.HTTPError as exc:
            raise FeedError(f"cannot reach Adafruit IO: {exc!r}") from exc
        print(f"Đã tạo feed {feed_key} trên Adafruit IO.")
        return True

    async def on_device_enabled(self, payload: dict[str, Any]) -> None:
        """device.created / device.activated: nghe feed của cảm biến mà không cần khởi động lại."""
        if not payload["la_cam_bien"]:
            return
        feed_key, ma_thiet_bi = payload["feed_key"], payload["ma_thiet_bi"]
        self._feed_map[feed_key] = ma_thiet_bi
        if self._client is None:
            return
        await self._client.subscribe(self._topic(feed_key))
        print(f"Bắt đầu nghe feed {feed_key}.")
        # Đọc bù chạy nền để không làm chậm request đăng ký/dùng lại thiết bị
        task = asyncio.create_task(self._backfill_one(ma_thiet_bi, feed_key))
        self._background.add(task)
        task.add_done_callback(self._background.discard)

    async def on_device_disabled(self, payload: dict[str, Any]) -> None:
        """device.deactivated: bỏ nghe feed; tin đến sau đó bị bỏ qua vì không còn trong _feed_map."""
        feed_key = payload["feed_key"]
        if self._feed_map.pop(feed_key, None) is None:
            return
        if self._client is not None:
            await self._client.unsubscribe(self._topic(feed_key))
            print(f"Ngừng nghe feed {feed_key}.")

    async def send_command(self, feed_key: str, value: str, timeout: float) -> str:
        """Gửi lệnh lên feed thiết bị điều khiển rồi chờ firmware trả lời trên phan-hoi.
        Trả kết quả firmware báo (THANH_CONG / THAT_BAI); quá thời gian chờ thì TimeoutError."""
        if self._client is None:
            raise GatewayUnavailable
        if feed_key in self._pending:
            raise CommandBusy
        future: asyncio.Future[str] = asyncio.get_running_loop().create_future()
        self._pending[feed_key] = (value, future)
        try:
            await self._client.publish(f"{config.aio_username}/feeds/{feed_key}", payload=value, qos=1)
            return await asyncio.wait_for(future, timeout)
        except aiomqtt.MqttError as exc:
            raise GatewayUnavailable from exc
        finally:
            self._pending.pop(feed_key, None)

    async def _on_feedback(self, data: Any) -> None:
        """phan-hoi có dạng feed|giá trị|kết quả.
        Khớp lệnh đang chờ (cùng feed và giá trị) thì trả kết quả cho lệnh đó; mọi phản hồi THANH_CONG,
        khớp hay không (bo mạch khởi động lại, nút bấm tại chỗ, phản hồi trễ), đều ghi giá trị điều khiển
        vào BangGhiDuLieu và cập nhật thời gian hoạt động lần cuối của thiết bị."""
        raw = data.get("value") if isinstance(data, dict) else None
        parts = [part.strip() for part in str(raw or "").split("|")]
        if len(parts) != 3 or not parts[0] or not parts[1]:
            print(f"Bỏ qua phản hồi sai định dạng: {raw!r}")
            return
        feed_key, value, result = parts[0], parts[1], parts[2].upper()
        pending = self._pending.get(feed_key)
        if pending is not None and pending[0] == value and not pending[1].done():
            pending[1].set_result(result)
        if result != "THANH_CONG":
            return
        try:
            seen_at = parse_utc_timestamp(data["created_at"])
        except (KeyError, TypeError, ValueError):
            seen_at = datetime.now(UTC).replace(tzinfo=None, microsecond=0)
        try:
            if not await save_control_value(feed_key, value, seen_at):
                print(f"Bỏ qua phản hồi của feed không phải thiết bị điều khiển: {raw!r}")
        except Exception as exc:  # noqa: BLE001 - lỗi CSDL khi ghi trạng thái không được làm ngắt vòng nhận MQTT
            print(f"Không ghi được giá trị điều khiển của {feed_key}: {exc!r}")

    async def _save_status(self, data: Any) -> None:
        """Lưu feed trang-thai"""
        try:
            count = await save_board_status(data["value"], parse_utc_timestamp(data["created_at"]))
        except (ValueError, KeyError, TypeError) as exc:
            print(f"Bỏ qua tin trạng thái không hợp lệ: {exc!r}")
            return
        if count:
            print(f"Trạng thái bo mạch {data['value']}: cập nhật {count} thiết bị.")
        else:
            print(f"Bỏ qua trạng thái của bo mạch chưa đăng ký: {data['value']}")

    async def _backfill_one(self, ma_thiet_bi: int, feed_key: str) -> None:
        async with httpx.AsyncClient(timeout=20.0) as http_client:
            try:
                await self._backfill_feed(http_client, ma_thiet_bi, feed_key)
            except httpx.HTTPError as exc:
                print(f"Không đọc bù được feed {feed_key}: {exc}")

    async def _save_point(self, ma_thiet_bi: int, feed_key: str, data: Any) -> bool:
        """Lưu một điểm dữ liệu; trả True nếu là điểm mới. Dữ liệu không hợp lệ chỉ bị bỏ qua."""
        try:
            return await save_telemetry_point(
                ma_thiet_bi=ma_thiet_bi,
                feed_key=feed_key,
                raw_value=data["value"],
                created_at_iso=data["created_at"],
            )
        except (ValueError, KeyError, TypeError) as exc:
            # ValueError: giá trị không phải số, created_at sai định dạng
            # KeyError: thiếu trường value hoặc created_at
            # TypeError: dữ liệu không phải object JSON, hoặc value rỗng
            print(f"Bỏ qua dữ liệu không hợp lệ từ {feed_key}: {exc!r}")
            return False

    async def _backfill_feed(self, client_http: httpx.AsyncClient, ma_thiet_bi: int, feed_key: str) -> None:
        """Đọc bù dữ liệu lịch sử qua REST API từ thời điểm ghi mới nhất trong MySQL."""
        async with SessionLocal() as session:
            latest_dt = await get_latest_recorded_at(session, ma_thiet_bi)

        url: str | None = f"https://io.adafruit.com/api/v2/{config.aio_username}/feeds/{feed_key}/data"
        params: dict[str, Any] | None = {"limit": PAGE_LIMIT}
        if latest_dt is not None:
            params["start_time"] = latest_dt.strftime("%Y-%m-%dT%H:%M:%SZ")

        headers = {"X-AIO-Key": config.aio_key}
        saved = 0
        while url:
            resp = await client_http.get(url, params=params, headers=headers)
            resp.raise_for_status()
            # REST trả sẵn danh sách điểm dữ liệu (không lồng trong "data" như MQTT /json).
            items = resp.json()
            for item in reversed(items):
                if await self._save_point(ma_thiet_bi, feed_key, item):
                    saved += 1

            if len(items) < PAGE_LIMIT:
                break  # trang chưa đầy là trang cuối: dừng, tránh lặp vô hạn
            match = LINK_NEXT_RE.search(resp.headers.get("Link", ""))
            url = match.group(1) if match else None
            params = None  # URL trang kế trong header Link đã chứa sẵn tham số

        print(f"Đọc bù {feed_key}: lưu {saved} điểm mới.")

    async def _run_loop(self) -> None:
        """Vòng lặp MQTT tự kết nối lại, subscribe trước rồi mới đọc bù qua REST."""
        tls_context = ssl.create_default_context()
        while not self._stop_event.is_set():
            try:
                async with SessionLocal() as session:
                    feeds = await get_sensor_feeds(session)

                self._feed_map = {item["feed_key"]: item["ma_thiet_bi"] for item in feeds}

                async with aiomqtt.Client(
                    hostname=config.aio_mqtt_host,
                    port=config.aio_mqtt_port,
                    username=config.aio_username,
                    password=config.aio_key,
                    tls_context=tls_context,
                ) as mqtt_client:
                    self._client = mqtt_client
                    for feed_key in list(self._feed_map):
                        await mqtt_client.subscribe(self._topic(feed_key))
                    print(
                        f"Đã kết nối Adafruit IO, đang nghe {len(self._feed_map)} feed: {', '.join(self._feed_map)}"
                    )
                    await mqtt_client.subscribe(self._topic(config.aio_feed_trang_thai))
                    await mqtt_client.subscribe(self._topic(config.aio_feed_phan_hoi))
                    # Đọc bù qua REST sau khi đã subscribe
                    async with httpx.AsyncClient(timeout=20.0) as http_client:
                        for feed_key, ma_thiet_bi in list(self._feed_map.items()):
                            try:
                                await self._backfill_feed(http_client, ma_thiet_bi, feed_key)
                            except httpx.HTTPError as exc:
                                # Ví dụ 404: feed có trong CSDL nhưng chưa tạo trên Adafruit IO; 429: vượt hạn mức
                                print(f"Không đọc bù được feed {feed_key}: {exc}")
                    print("Đọc bù xong, bắt đầu nhận dữ liệu tức thời.")

                    # Lắng nghe tin MQTT tức thời
                    async for message in mqtt_client.messages:
                        # Dạng topic: {username}/feeds/{feed_key}/json
                        parts = str(message.topic).split("/")
                        if len(parts) < 4 or parts[1] != "feeds":
                            continue
                        feed_key = parts[2]
                        is_status = feed_key == config.aio_feed_trang_thai
                        is_feedback = feed_key == config.aio_feed_phan_hoi
                        ma_thiet_bi = self._feed_map.get(feed_key)
                        if ma_thiet_bi is None and not is_status and not is_feedback:
                            continue
                        try:
                            message_json = json.loads(message.payload.decode("utf-8"))
                        except ValueError as exc:
                            print(f"Bỏ qua tin MQTT không đọc được từ {feed_key}: {exc!r}")
                            continue
                        # Topic /json gửi thông tin cả feed; điểm dữ liệu (value, created_at) nằm trong "data".
                        point = message_json.get("data") if isinstance(message_json, dict) else None
                        if is_feedback:
                            await self._on_feedback(point)
                        elif is_status:
                            await self._save_status(point)
                        elif await self._save_point(ma_thiet_bi, feed_key, point):
                            print(f"Nhận {feed_key} = {point['value']} ({point['created_at']})")

            except asyncio.CancelledError:
                self._client = None
                break
            except Exception as exc:  # noqa: BLE001 - vòng kết nối lại phải chạy tiếp sau mọi lỗi
                self._client = None
                print(f"Lỗi kết nối Adafruit IO ({exc!r}), thử kết nối lại sau 5s...")
                await asyncio.sleep(5)


iot_gateway = AdafruitIoTGateway()
event_bus.subscribe("device.created", iot_gateway.on_device_enabled)
event_bus.subscribe("device.activated", iot_gateway.on_device_enabled)
event_bus.subscribe("device.deactivated", iot_gateway.on_device_disabled)
