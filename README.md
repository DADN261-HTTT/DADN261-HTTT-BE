# Backend – Hệ thống kho lạnh IoT (DADN261)

Backend viết bằng **FastAPI** (Python 3.12), đọc và ghi dữ liệu trên MySQL. Cấu trúc bảng do **Flyway** quản lý (thư mục `database/` ở gốc repo); backend không tạo hay sửa bảng.

## Đã hoàn thiện

| Nhiệm vụ | Nội dung | File |
|---|---|---|
| 8 | Thu nhận dữ liệu cảm biến từ Adafruit IO: MQTT tức thời, REST đọc bù, chống trùng, cập nhật lần hoạt động cuối | `iot_gateway.py`, `telemetry.py` |
| 9 | Đẩy dữ liệu mới lên web qua WebSocket theo từng phòng, kiểm tra phạm vi truy cập; 8 ca kiểm thử tay đều đạt | `event_bus.py`, `realtime.py` |
| 12 | Xác thực tạm thời qua `X-User-Id`, phạm vi phòng theo vai trò, phạm vi nhắn tin theo tổ chức | `auth.py`, `messages.py` |
| 13 | Quản lý cấu trúc kho: nhà kho và phòng kho (danh sách, chi tiết, tạo, sửa, xóa; chặn xóa khi còn thiết bị hoặc nhân viên) | `warehouses.py`, `storage_rooms.py` |
| 14 | Quản lý thiết bị: loại thiết bị, đăng ký, cập nhật (chuyển phòng, thay bo mạch), ngừng sử dụng, dùng lại | `device_management.py` |
| 14.1 | Tự tạo feed trên Adafruit IO khi đăng ký thiết bị (báo lỗi khi vượt hạn mức); nghe hoặc bỏ nghe feed theo sự kiện, không cần khởi động lại | `iot_gateway.py`, `device_management.py` |
| 14.2 | WebSocket cập nhật danh sách thiết bị của phòng theo sự kiện; gửi thêm `device.status_changed` và `device.*` | `realtime.py` |
| 14.3 | Đọc feed `trang-thai` (pin, thời gian hoạt động theo MAC bo mạch); hàm cập nhật trạng thái dùng chung, chỉ cho thiết bị "sống lại" khi tín hiệu đủ mới; `device_monitor` xét cả thiết bị điều khiển | `device_status.py`, `iot_gateway.py`, `telemetry.py`, `device_monitor.py` |
| 15 | Quản lý người dùng và vai trò: danh sách cấp dưới, tạo tài khoản, sửa, khóa/mở khóa, đặt lại mật khẩu | `users.py` |
| 17.1 | Tự chuyển thiết bị sang `MAT_KET_NOI` và tạo cảnh báo khi quá ngưỡng không gửi dữ liệu; tự đóng cảnh báo khi thiết bị gửi lại | `device_monitor.py`, `telemetry.py`, migration V5, V6 |
| 19 | API danh sách phòng, dashboard phòng 24 giờ, danh sách thiết bị, chi tiết thiết bị, lịch sử bản ghi có lọc thời gian | `storage_rooms.py`, `devices.py` |
| 21 | Tin nhắn nội bộ: gửi (có thể đính kèm cảnh báo), hộp thư đến/đã gửi, đánh dấu đã nhận, xác nhận | `messages.py` |
| – | Tạo tài khoản chủ doanh nghiệp đầu tiên bằng dòng lệnh | `create_owner.py` |
| – | Frontend (repo `fresh-food-storage-frontend`) đã nối các API phòng, thiết bị và WebSocket | – |

Chưa có:

- Đăng nhập JWT.
- Lệnh điều khiển thiết bị.
- API xem và xử lý cảnh báo.
- Đọc feed `phan-hoi` (xác nhận lệnh, nhiệm vụ 10).
- WebSocket theo người dùng (để đẩy tin nhắn).
- Báo cáo.

Xem thêm mục "Hạn chế hiện tại" và "Việc tiếp theo". Hướng dẫn riêng cho người làm firmware: `firmware/BACKEND_INTEGRATION.md`; cho người làm frontend: `docs/FRONTEND_INTEGRATION.md`.

## Cấu trúc

```
backend/
├── app/
│   ├── __init__.py
│   ├── main.py            # tạo ứng dụng, CORS, gắn router, khởi động/dừng iot_gateway và device_monitor, endpoint sức khỏe
│   ├── configuration.py   # đọc cấu hình từ .env
│   ├── database.py        # kết nối MySQL, cấp phiên CSDL cho mỗi request
│   ├── auth.py            # người dùng hiện tại, phạm vi phòng kho theo vai trò, GET /api/users/me
│   ├── storage_rooms.py   # phòng kho: danh sách, dashboard 24 giờ, chi tiết, tạo, sửa, xóa
│   ├── devices.py         # danh sách thiết bị theo phòng, chi tiết thiết bị, bản ghi của thiết bị
│   ├── device_management.py # loại thiết bị, đăng ký, cập nhật, ngừng sử dụng, dùng lại thiết bị
│   ├── users.py           # vai trò, người dùng cấp dưới, tạo/sửa/khóa tài khoản, đặt lại mật khẩu
│   ├── warehouses.py      # nhà kho: danh sách, chi tiết, tạo, sửa, xóa
│   ├── messages.py        # tin nhắn nội bộ, danh sách liên hệ, đính kèm cảnh báo
│   ├── event_bus.py       # EventBus nội bộ (mẫu Observer)
│   ├── telemetry.py       # lưu dữ liệu cảm biến, chống trùng, phát sự kiện
│   ├── device_status.py   # cập nhật trạng thái thiết bị dùng chung; xử lý tin feed trang-thai
│   ├── iot_gateway.py     # kết nối Adafruit IO: MQTT tức thời + REST đọc bù, tạo feed, nghe feed theo sự kiện
│   ├── device_monitor.py  # tác vụ định kỳ 60 giây: phát hiện thiết bị mất kết nối
│   ├── realtime.py        # WebSocket đẩy dữ liệu mới lên dashboard theo từng phòng
│   └── create_owner.py    # dòng lệnh tạo tài khoản chủ doanh nghiệp đầu tiên
├── dev_server.py          # chạy backend trên Windows/khi debug (xem mục "Chạy trên Windows")
├── requirements.txt       # thư viện khi chạy
├── requirements-dev.txt   # thêm pytest, ruff
├── pyproject.toml         # cấu hình ruff
├── .env.example           # mẫu cấu hình (commit)
└── .env                   # cấu hình thật, có mật khẩu và khóa (KHÔNG commit)
```

Luồng dữ liệu cảm biến và trạng thái thiết bị:

```
GHI (tác vụ nền, liên tục)
  Bo ESP32 ─► Adafruit IO ─MQTT/REST đọc bù─► iot_gateway ─► telemetry ─► BangGhiDuLieu
                                                   │               └─► device_status ─► ThietBiIot (thời gian hoạt động, HOAT_DONG)
                                                   └─ feed trang-thai ─► device_status ─► ThietBiIot (pin, thời gian hoạt động theo MAC)
                         event_bus ("telemetry.created", "device.status_changed") ─► realtime ─WebSocket─► trình duyệt

QUẢN LÝ THIẾT BỊ (chủ doanh nghiệp)
  Trình duyệt ─REST─► device_management ─► tạo feed trên Adafruit IO, ghi ThietBiIot
                                       └─► event_bus ("device.*") ─► iot_gateway (nghe/bỏ nghe feed), realtime (danh sách thiết bị của phòng)

KIỂM TRA MẤT KẾT NỐI (mỗi 60 giây)
  device_monitor ─► ThietBiIot (MAT_KET_NOI) + NhatKiCanhBao (loại 3) ─► event_bus ("device.status_changed")

ĐỌC (khi người dùng mở màn hình)
  Trình duyệt ─REST─► storage_rooms / devices / device_management / users / warehouses / messages ─► MySQL
```

CSDL là nguồn dữ liệu chuẩn: REST trả "toàn bộ đến hiện tại", WebSocket bổ sung "phần mới từ giờ trở đi". WebSocket không ghi gì vào CSDL.

## Cài đặt và chạy

Yêu cầu: MySQL trong Docker đang chạy và đã migrate đến **V6** (`docker compose run --rm flyway migrate`, kiểm tra bằng `flyway info`). Chạy các lệnh dưới đây trong thư mục `backend/`:

```powershell
py -3.12 -m venv venv
venv\Scripts\Activate.ps1
pip install -r requirements-dev.txt
copy .env.example .env          # rồi điền DB_PASSWORD, AIO_USERNAME, AIO_KEY
uvicorn app.main:app --reload
```

Những lần sau chỉ cần: mở terminal ở thư mục `backend/`, chạy `.\venv\Scripts\activate` (đầu dòng lệnh có `(venv)`), rồi `uvicorn app.main:app --reload`. Lệnh `uvicorn` chỉ có trong venv, nên chạy ở thư mục khác hoặc chưa kích hoạt venv sẽ báo `uvicorn is not recognized`.

Sau khi pull các module giai đoạn 2, chạy lại `pip install -r requirements-dev.txt` để cài thêm `APScheduler` (cho `device_monitor.py`), `bcrypt` (băm mật khẩu) và `httpx`.

Thứ tự khi chạy cùng frontend: MySQL (`docker compose up -d mysql` ở gốc repo) → backend → frontend (`npm run dev` trong repo frontend).

- Tài liệu API tự sinh: http://127.0.0.1:8000/docs (không hiển thị WebSocket).
- Kiểm tra code: `ruff check app --fix` và `ruff format app`.
- Chỉ chạy **một worker** (không dùng `--workers`); nhiều worker sẽ nhận trùng tin MQTT và chạy trùng `device_monitor`.
- Python **3.12 trở lên** (`dev_server.py` cần `asyncio.run(..., loop_factory=...)`).

### Tạo tài khoản chủ doanh nghiệp đầu tiên

API `POST /api/users` chỉ cho chủ doanh nghiệp tạo quản lý kho và nhân viên, nên tài khoản chủ doanh nghiệp đầu tiên của một bản triển khai mới được tạo bằng dòng lệnh. Trong thư mục `backend/`, đã kích hoạt venv:

```powershell
python -m app.create_owner
```

Chương trình hỏi họ tên, thông tin đăng nhập, mật khẩu (nhập hai lần, tối thiểu 6 ký tự, không hiện khi gõ). Mật khẩu được lưu dạng băm bcrypt, và chương trình báo lỗi nếu thông tin đăng nhập đã tồn tại. Lệnh này chỉ chạy được trên máy có `backend/.env` trỏ tới CSDL, không có endpoint tương ứng. Dữ liệu mẫu đã có sẵn hai chủ doanh nghiệp (`X-User-Id` 1 và 2), nên khi phát triển không cần chạy lệnh này.

### Chạy trên Windows

`aiomqtt` cần vòng lặp sự kiện loại **Selector**, trong khi Windows mặc định dùng loại **Proactor**. Nếu thiếu, phần Adafruit báo `NotImplementedError` (`add_reader`/`add_writer`).

- `uvicorn app.main:app --reload`: chạy được, vì uvicorn tự dùng Selector khi có `--reload`.
- `python dev_server.py`: chạy được, file này tự tạo vòng lặp Selector. Không tự tải lại khi sửa code.
- `uvicorn app.main:app` (không `--reload`): **lỗi** trên Windows.

### Debug bằng VS Code

File `.vscode/launch.json` ở gốc repo:

```json
{
  "version": "0.2.0",
  "configurations": [
    {
      "name": "Backend: FastAPI (uvicorn)",
      "type": "debugpy",
      "request": "launch",
      "program": "${workspaceFolder}/backend/dev_server.py",
      "cwd": "${workspaceFolder}/backend",
      "justMyCode": true,
      "console": "integratedTerminal"
    }
  ]
}
```

Chọn Python của `backend\venv` (`Ctrl+Shift+P` → **Python: Select Interpreter**), đặt điểm dừng, nhấn **F5**. Sau khi sửa code, khởi động lại phiên debug bằng `Ctrl+Shift+F5`.

## Cấu hình (`.env`)

| Biến | Mặc định | Ý nghĩa |
|---|---|---|
| `DB_HOST` | `127.0.0.1` | Máy chạy MySQL |
| `DB_PORT` | `3307` | Cổng MySQL (theo `docker-compose.yml`) |
| `DB_NAME` | `DADN261` | Tên CSDL |
| `DB_USER` | `app` | Tài khoản chỉ có quyền đọc/ghi dữ liệu |
| `DB_PASSWORD` | – | Mật khẩu tài khoản `app` (`MYSQL_PASSWORD` ở `.env` gốc) |
| `CORS_ORIGINS` | `http://localhost:5173` | Địa chỉ frontend được gọi API; nhiều địa chỉ phân cách bằng dấu phẩy |
| `AIO_USERNAME` | – | Tên tài khoản Adafruit IO. Thiếu thì backend bỏ qua phần thu nhận dữ liệu |
| `AIO_KEY` | – | Khóa Adafruit IO (**bí mật**, chỉ backend và firmware giữ) |
| `AIO_MQTT_HOST` | `io.adafruit.com` | Máy chủ MQTT |
| `AIO_MQTT_PORT` | `8883` | Cổng MQTT có mã hóa TLS |
| `AIO_FEED_CANH_BAO` | `canh-bao` | Feed bật/tắt LED và còi tại chỗ |
| `AIO_FEED_PHAN_HOI` | `phan-hoi` | Feed bo mạch xác nhận lệnh (nhiệm vụ 10) |
| `AIO_FEED_TRANG_THAI` | `trang-thai` | Feed trạng thái bo mạch (nhiệm vụ 14.3) |
| `AIO_FEED_LIMIT` | `10` | Số feed tối đa của tài khoản Adafruit IO (gói Free: 10); dùng khi tự tạo feed |

Ngưỡng thời gian mất kết nối không nằm trong `.env`, mà lấy từ CSDL (rule `CANH_BAO_MAT_KET_NOI`, xem mục "Trạng thái thiết bị và cảnh báo mất kết nối").

## Các file trong `app/`

- **`configuration.py`**: lớp `Configuration` (pydantic-settings) đọc `.env`. Biến `config` dùng chung cho các file khác.
- **`database.py`**:
  - `engine` giữ pool kết nối; `pool_pre_ping` giúp tự kết nối lại khi MySQL khởi động lại.
  - `SessionLocal` tạo phiên. Endpoint dùng `get_session()` qua `Depends`; tác vụ nền (không có request) tự mở phiên bằng `SessionLocal()`.
- **`auth.py`**:
  - Hằng số vai trò `OWNER = 1` (chủ doanh nghiệp), `MANAGER = 2` (quản lý kho), `OPERATOR = 3` (nhân viên vận hành).
  - `get_current_user()`: xác định người gọi qua header `X-User-Id`. Trả 401 nếu người dùng không tồn tại, 403 nếu tài khoản bị khóa.
  - `get_room_ids()`: các phòng kho người dùng được truy cập. Chủ doanh nghiệp thấy mọi phòng trong kho mình sở hữu; quản lý kho thấy các phòng mình phụ trách (`PhongKho.ma_nguoi_quan_ly`); nhân viên thấy các phòng được phân công (`NhanVienLamViec`).
  - Endpoint `GET /api/users/me`.
- **`storage_rooms.py`**:
  - Endpoint danh sách phòng và dashboard phòng (nhiệm vụ 19).
  - Endpoint chi tiết, tạo, sửa, xóa phòng kho (nhiệm vụ 13, mục "Phòng kho"); `_validate_manager()` kiểm tra người phụ trách là quản lý kho đang hoạt động.
  - `to_json_row()` chuyển dòng kết quả thành `dict` và gắn múi giờ UTC cho giá trị ngày giờ (dùng chung cho `devices.py`, `messages.py`).
  - Hằng số `DASHBOARD_HOURS = 24` (khung thời gian của dashboard) và `VALUE_RULE_CODES` (các rule có ngưỡng áp lên giá trị đo).
- **`devices.py`**:
  - `get_device()`: hàm tiện ích lấy một thiết bị trong phạm vi người dùng, không có hoặc ngoài phạm vi thì trả 404.
  - `to_db_time()`: đổi thời điểm người dùng gửi lên về giờ UTC không kèm múi giờ (dạng CSDL lưu).
  - Endpoint danh sách thiết bị theo phòng, chi tiết thiết bị, bản ghi của thiết bị.
- **`device_management.py`**: endpoint quản lý thiết bị (mục "Quản lý thiết bị"). Gọi `iot_gateway.ensure_feed()` trước khi ghi CSDL.
  - `normalize_mac()`: đưa MAC về dạng `AA:BB:CC:DD:EE:FF` để nhiệm vụ 14.3 so khớp với feed `trang-thai`.
  - `initial_status()`: trạng thái khi đăng ký hoặc dùng lại thiết bị (luôn `MAT_KET_NOI` cho tới tín hiệu đầu tiên).
  - `_publish_device_event()`: phát `device.created`, `device.updated`, `device.deactivated`, `device.activated`.
- **`users.py`**:
  - `hash_password()`: băm mật khẩu bằng bcrypt (dùng chung cho `create_owner.py`).
  - `_get_subordinate_ids()`: cấp dưới của người gọi, xác định qua phân công phòng. Chủ doanh nghiệp: quản lý và nhân viên của các phòng trong kho mình sở hữu. Quản lý kho: nhân viên của các phòng mình phụ trách. Nhân viên: không có.
  - Endpoint vai trò và người dùng (mục "Người dùng và vai trò").
- **`warehouses.py`**: endpoint nhà kho (mục "Nhà kho"). Phạm vi nhà kho suy ra từ phòng: chủ doanh nghiệp thấy kho mình sở hữu, quản lý và nhân viên thấy kho có phòng mình phụ trách hoặc được phân công.
- **`messages.py`**:
  - `get_contact_ids()`: người cùng tổ chức với người gọi (mục "Tin nhắn nội bộ").
  - `_publish_message_event()`: phát `message.created` và `message.confirmed` lên EventBus.
  - Endpoint tin nhắn.
- **`event_bus.py`**: `subscribe(ten_su_kien, ham)` và `publish(ten_su_kien, du_lieu)`. Lỗi của một bộ nhận không làm hỏng luồng thu nhận.
- **`telemetry.py`**:
  - `get_sensor_feeds()`: các **cảm biến** (loại có `don_vi_do`) chưa ngừng sử dụng và có `feed_key`.
  - `save_telemetry_point()`: `INSERT IGNORE` vào `BangGhiDuLieu`, gọi `device_status.mark_devices_alive()` để cập nhật trạng thái, rồi phát `telemetry.created` nếu là điểm mới và `device.status_changed` nếu thiết bị vừa sống lại.
- **`device_status.py`** (nhiệm vụ 14.3):
  - `mark_devices_alive(session, device_ids, seen_at)`: cập nhật `thoi_gian_hoat_dong_lan_cuoi`; chỉ khi `seen_at` trong ngưỡng mất kết nối mới đưa thiết bị `MAT_KET_NOI` về `HOAT_DONG` và đóng cảnh báo mất kết nối. Trả về dữ liệu `device.status_changed` để người gọi phát sau khi commit.
  - `save_board_status(raw_value, seen_at)`: xử lý một tin feed `trang-thai`, cập nhật pin và trạng thái cho mọi thiết bị cùng MAC.
- **`iot_gateway.py`**: tác vụ nền chạy suốt thời gian backend hoạt động (mục "Thu nhận dữ liệu").
  - `ensure_feed(feed_key)`: tạo feed trên Adafruit IO nếu chưa có; ném `FeedLimitError` khi đã đủ hạn mức, `FeedError` với lỗi khác.
  - `on_device_enabled()` / `on_device_disabled()`: nghe `device.created`, `device.activated`, `device.deactivated` để đăng ký hoặc hủy topic MQTT khi đang chạy.
- **`device_monitor.py`**: tác vụ định kỳ dùng APScheduler (mục "Trạng thái thiết bị và cảnh báo mất kết nối"). `device_monitor.start()` và `stop()` là hàm thường, gọi không có `await`. `get_timeout_seconds()` đọc ngưỡng mất kết nối, dùng chung với `device_status`.
- **`realtime.py`**: WebSocket theo từng phòng (mục "Dữ liệu thời gian thực"). Danh sách thiết bị lưu theo phòng (`_room_devices`), cập nhật theo sự kiện `device.*`.
- **`create_owner.py`**: dòng lệnh tạo tài khoản chủ doanh nghiệp (mục "Tạo tài khoản chủ doanh nghiệp đầu tiên").
- **`main.py`**:
  - Tạo `app`, bật CORS.
  - Gắn router của `auth`, `storage_rooms`, `devices`, `device_management`, `users`, `warehouses`, `messages`, `realtime`. Router `auth` phải gắn **trước** `users`, nếu không `GET /api/users/me` bị `GET /api/users/{target_id}` bắt trước và trả 422.
  - Gọi `iot_gateway` và `device_monitor` `start()`/`stop()` trong `lifespan`.
  - Khai báo `/api/health`.

## Endpoint

Mọi endpoint REST (trừ `/api/health`) cần header **`X-User-Id`**. Đối tượng không tồn tại **hoặc ngoài phạm vi** người dùng đều trả **404**. Đối tượng trong phạm vi nhưng vai trò không đủ quyền thao tác trả **403**.

| Endpoint | Mô tả |
|---|---|
| `GET /api/health` | Backend còn chạy và kết nối được CSDL; lỗi thì trả 503 |
| `GET /api/users/me` | Người dùng hiện tại, vai trò, danh sách mã phòng trong phạm vi |
| `GET /api/storage-rooms` | Các phòng trong phạm vi, kèm số thiết bị và số thiết bị đang hoạt động |
| `GET /api/storage-rooms/{room_id}/readings` | **Dashboard phòng**: thông tin phòng, mỗi cảm biến kèm ngưỡng và bản ghi thô 24 giờ gần nhất |
| `GET /api/storage-rooms/{room_id}/devices` | Danh sách thiết bị của phòng, thông tin ngắn gọn |
| `GET /api/devices/{device_id}` | Chi tiết một thiết bị: thông tin đầy đủ, rule đang gán, bản ghi mới nhất |
| `GET /api/devices/{device_id}/readings` | Bản ghi thô của một cảm biến, lọc theo khoảng thời gian |
| `GET /api/storage-rooms/{room_id}` | Chi tiết phòng kho kèm người quản lý |
| `POST /api/storage-rooms` | Tạo phòng kho trong nhà kho mình sở hữu (chủ doanh nghiệp) |
| `PUT /api/storage-rooms/{room_id}` | Sửa phòng kho (chủ doanh nghiệp; quản lý kho sửa phòng mình phụ trách, không đổi người quản lý) |
| `DELETE /api/storage-rooms/{room_id}` | Xóa phòng kho không còn thiết bị và nhân viên (chủ doanh nghiệp) |
| `GET /api/device-types` | Các loại thiết bị (để chọn khi đăng ký) |
| `POST /api/devices` | Đăng ký thiết bị vào một phòng (chủ doanh nghiệp) |
| `PUT /api/devices/{device_id}` | Sửa tên, vị trí, chuyển phòng, thay bo mạch (chủ doanh nghiệp) |
| `DELETE /api/devices/{device_id}` | Ngừng sử dụng thiết bị, giữ lịch sử (chủ doanh nghiệp) |
| `PATCH /api/devices/{device_id}/activate` | Dùng lại thiết bị đã ngừng sử dụng (chủ doanh nghiệp) |
| `GET /api/roles` | Danh sách vai trò |
| `GET /api/users` | Người dùng cấp dưới (mục "Người dùng và vai trò") |
| `GET /api/users/{target_id}` | Chi tiết chính mình hoặc một người cấp dưới, kèm phòng kho |
| `POST /api/users` | Tạo quản lý kho hoặc nhân viên (chủ doanh nghiệp) |
| `PUT /api/users/{target_id}` | Sửa tên, vai trò, phân công phòng (chủ doanh nghiệp) |
| `DELETE /api/users/{target_id}` | Khóa tài khoản (chủ doanh nghiệp) |
| `PATCH /api/users/{target_id}/unlock` | Mở khóa tài khoản (chủ doanh nghiệp) |
| `POST /api/users/{target_id}/reset-password` | Đặt lại mật khẩu của chính mình, hoặc của cấp dưới (chủ doanh nghiệp) |
| `GET /api/warehouses` | Nhà kho trong phạm vi, kèm số phòng kho |
| `GET /api/warehouses/{warehouse_id}` | Chi tiết nhà kho kèm các phòng trong phạm vi |
| `POST /api/warehouses` | Tạo nhà kho (chủ doanh nghiệp) |
| `PUT /api/warehouses/{warehouse_id}` | Sửa nhà kho (chủ doanh nghiệp sở hữu) |
| `DELETE /api/warehouses/{warehouse_id}` | Xóa nhà kho không còn phòng (chủ doanh nghiệp sở hữu) |
| `GET /api/messages/contacts` | Người có thể nhắn tin (cùng tổ chức) |
| `POST /api/messages` | Gửi tin nhắn, có thể đính kèm cảnh báo |
| `GET /api/messages` | Hộp thư đến, đã gửi hoặc tất cả |
| `GET /api/messages/{message_id}` | Chi tiết tin nhắn (người gửi hoặc người nhận) |
| `PATCH /api/messages/{message_id}/receive` | Người nhận đánh dấu đã nhận |
| `PATCH /api/messages/{message_id}/confirm` | Người nhận xác nhận đã đọc/xử lý |
| `WS /api/ws/storage-rooms/{room_id}?user_id=` | Nhận dữ liệu mới, thay đổi trạng thái và thay đổi danh sách thiết bị của phòng (mục "Dữ liệu thời gian thực") |

> **TẠM THỜI:** header `X-User-Id` và tham số `?user_id=` chỉ dùng khi phát triển, vì ai cũng có thể khai mã bất kỳ. Nhiệm vụ 6 thay bằng đăng nhập JWT: REST dùng `Authorization: Bearer <token>`, WebSocket dùng `?token=<JWT>` (nhiệm vụ 6.1). Mật khẩu đã được băm bcrypt từ bây giờ để dùng được cho đăng nhập sau này.

### `GET /api/storage-rooms`

```json
[{"ma_phong_kho": 1, "ten_phong_kho": "Phòng cấp đông A1", "ma_nha_kho": 1, "ten_nha_kho": "Kho lạnh số 1",
  "so_luong_thiet_bi": 5, "so_luong_thiet_bi_dang_hoat_dong": 5}]
```

Không tính thiết bị đã ngừng sử dụng. `so_luong_thiet_bi_dang_hoat_dong` đếm thiết bị có trạng thái `HOAT_DONG`.

### `GET /api/storage-rooms/{room_id}/readings`: dashboard phòng

Khung thời gian **cố định 24 giờ gần nhất** (`DASHBOARD_HOURS`), không có tham số truy vấn. Chỉ gồm **cảm biến** (thiết bị có `don_vi_do`).

```json
{
  "ma_phong_kho": 1, "ten_phong_kho": "Phòng cấp đông A1", "vi_tri_phong_kho": "Tầng trệt, dãy A",
  "thong_tin_phong_kho": "...", "ma_nha_kho": 1, "ten_nha_kho": "Kho lạnh số 1",
  "start": "2026-11-24T11:17:56+00:00", "end": "2026-11-25T11:17:56+00:00",
  "thiet_bi": [
    {
      "ma_thiet_bi": 1, "ten_thiet_bi": "Nhiệt độ A1", "ten_phan_loai": "Cảm biến nhiệt độ", "don_vi_do": "°C",
      "nguong": [{"ma_rule": 2, "ten_rule": "Nhiệt độ phòng mát", "gioi_han_tren": 5, "gioi_han_duoi": 0}],
      "ban_ghi": [
        {"thoi_gian_ghi": "2026-11-24T15:25:55+00:00", "gia_tri_thong_so": -19.6},
        {"thoi_gian_ghi": "2026-11-24T15:43:40+00:00", "gia_tri_thong_so": -19.6}
      ]
    }
  ]
}
```

- `ban_ghi` xếp **cũ trước, mới sau** (đúng thứ tự vẽ biểu đồ). Giá trị hiện tại là **phần tử cuối**.
- Cảm biến không gửi dữ liệu trong 24 giờ có `"ban_ghi": []`.
- `nguong` chỉ gồm rule có ngưỡng áp lên giá trị đo (`CANH_BAO_NGOAI_KHOANG`, `BAT_KHI_VUOT_NGUONG_TREN`); `gioi_han_tren` hoặc `gioi_han_duoi` có thể là `null`.
- Trạng thái, pin của thiết bị **không** có ở đây; lấy ở `/storage-rooms/{room_id}/devices`.

### `GET /api/storage-rooms/{room_id}/devices`

| Tham số | Mặc định | Ý nghĩa |
|---|---|---|
| `include_inactive` | `false` | `true` thì hiện cả thiết bị đã ngừng sử dụng |

```json
[{"ma_thiet_bi": 1, "ten_thiet_bi": "Nhiệt độ A1", "ten_phan_loai": "Cảm biến nhiệt độ",
  "don_vi_do": "°C", "trang_thai_hoat_dong": "HOAT_DONG"},
 {"ma_thiet_bi": 12, "ten_thiet_bi": "Quạt A1", "ten_phan_loai": "Quạt thông gió",
  "don_vi_do": null, "trang_thai_hoat_dong": "HOAT_DONG"}]
```

`trang_thai_hoat_dong`: `HOAT_DONG`, `MAT_KET_NOI` hoặc `NGUNG_SU_DUNG`.

### `GET /api/devices/{device_id}`

```json
{
  "ma_thiet_bi": 2, "ten_thiet_bi": "Độ ẩm A1", "dia_chi_mac": "A4:CF:12:3B:5E:01", "feed_key": "a1-do-am",
  "vi_tri_trong_phong": "Giữa phòng", "trang_thai_hoat_dong": "HOAT_DONG", "dung_luong_pin": 85,
  "thoi_gian_hoat_dong_lan_cuoi": "2026-11-24T18:53:01+00:00",
  "ma_phong_kho": 1, "ten_phong_kho": "Phòng cấp đông A1", "ten_phan_loai": "Cảm biến độ ẩm", "don_vi_do": "%",
  "thiet_lap_rule": [{"ma_rule": 3, "ten_rule": "Độ ẩm bảo quản", "ma_xu_ly": "CANH_BAO_NGOAI_KHOANG",
                      "gioi_han_tren": 95, "gioi_han_duoi": 85}],
  "ban_ghi_moi_nhat": {"thoi_gian_ghi": "2026-11-24T18:53:01+00:00", "gia_tri_thong_so": 91.2}
}
```

- `thiet_lap_rule` gồm **mọi** rule đang gán (kể cả rule pin yếu).
- `ban_ghi_moi_nhat` là `null` với thiết bị điều khiển hoặc cảm biến chưa có bản ghi.

### `GET /api/devices/{device_id}/readings`

| Tham số | Mặc định | Ý nghĩa |
|---|---|---|
| `start` | không lọc | Lấy bản ghi có `thoi_gian_ghi >= start` |
| `end` | không lọc | Lấy bản ghi có `thoi_gian_ghi <= end` |
| `limit` | `200` | Số bản ghi tối đa, từ 1 đến 1000 |

```json
{"ma_thiet_bi": 1, "don_vi_do": "°C",
 "ban_ghi": [{"thoi_gian_ghi": "2026-11-25T11:30:20+00:00", "gia_tri_thong_so": -19.6}]}
```

- `ban_ghi` xếp **mới trước, cũ sau** (dùng cho bảng tra cứu).
- Lỗi: 400 khi thiết bị là thiết bị điều khiển (`This device has no readings`) hoặc `start` sau `end`; 422 khi `limit` ngoài khoảng hoặc thời gian sai định dạng (để trống ô thay vì gõ `null`).
- Ví dụ: `/api/devices/1/readings?limit=50`, `/api/devices/1/readings?start=2026-11-24T00:00:00Z&end=2026-11-25T00:00:00Z&limit=1000`. Khi tự ghép URL, dấu `+` trong múi giờ (`+07:00`) phải viết `%2B`; dùng `URLSearchParams` hoặc hậu tố `Z` để tránh.

### Phòng kho

| Endpoint | Chủ doanh nghiệp | Quản lý kho | Nhân viên |
|---|---|---|---|
| `GET /storage-rooms/{id}` | Phòng trong kho mình | Phòng mình phụ trách | Phòng được phân công |
| `POST /storage-rooms` | Trong kho mình sở hữu (kho khác 404) | 403 | 403 |
| `PUT /storage-rooms/{id}` | Mọi trường | Phòng mình phụ trách, trừ `ma_nguoi_quan_ly` (403) | 403 |
| `DELETE /storage-rooms/{id}` | Phòng trong kho mình | 403 | 403 |

```json
{"ma_nha_kho": 1, "ma_nguoi_quan_ly": 3, "ten_phong_kho": "Phòng C1 - Cấp đông hải sản",
 "vi_tri_phong_kho": "Tầng 1", "thong_tin_phong_kho": "Hải sản đông lạnh"}
```

- `ma_nguoi_quan_ly` bắt buộc khi tạo; phải là tài khoản quản lý kho chưa bị khóa (400 nếu không).
- `PUT` không có trường nào thì 400.
- `DELETE` trả 204; còn thiết bị (kể cả thiết bị đã ngừng sử dụng) hoặc nhân viên được phân công thì 409 (UC01-E2). Chuyển thiết bị sang phòng khác bằng `PUT /api/devices/{id}` trước khi xóa.

### Quản lý thiết bị

Chỉ chủ doanh nghiệp được thao tác (UC01): vai trò khác nhận 403 với thiết bị trong phạm vi; thiết bị hoặc phòng ngoài phạm vi trả 404.

`POST /api/devices`:

```json
{"ten_thiet_bi": "Nhiệt độ A2", "ma_phan_loai": 1, "ma_phong_kho": 2,
 "feed_key": "a2-nhiet-do", "dia_chi_mac": "A4:CF:12:3B:5E:02", "vi_tri_trong_phong": "Cửa phòng"}
```

- `feed_key` duy nhất (409 `Feed key already exists`), chỉ gồm chữ thường, số và dấu `-` (tự đổi sang chữ thường).
- `dia_chi_mac` là MAC của **bo mạch**, không bắt buộc và không cần duy nhất: các cảm biến và relay trên cùng một bo mạch dùng chung MAC (nhiệm vụ 14.3 cập nhật mọi thiết bị cùng MAC). Nhận `AA:BB:...` hoặc `aa-bb-...`, lưu dạng chữ hoa, dấu `:`.
- `ma_phan_loai` lấy từ `GET /api/device-types`; không tồn tại thì 400.
- **Feed trên Adafruit IO được tạo tự động** trước khi ghi CSDL (nhiệm vụ 14.1), cho cả cảm biến lẫn thiết bị điều khiển. Feed đã có thì dùng lại. Đủ hạn mức (`AIO_FEED_LIMIT`, mặc định 10) thì trả **409** `Adafruit IO feed limit reached: ...` và không đăng ký; Adafruit không trả lời được thì **502**. Chưa cấu hình `AIO_USERNAME`/`AIO_KEY` thì bỏ qua bước này.
- Cảm biến mới được `iot_gateway` nghe ngay, không cần khởi động lại backend.
- Trạng thái ban đầu của mọi thiết bị là `MAT_KET_NOI`, `thoi_gian_hoat_dong_lan_cuoi` để trống. Cảm biến chuyển `HOAT_DONG` khi có gói dữ liệu đầu tiên; mọi thiết bị trên bo mạch chuyển `HOAT_DONG` khi có tin `trang-thai` đầu tiên với đúng MAC (UC13).

`PUT /api/devices/{device_id}` nhận `ten_thiet_bi`, `vi_tri_trong_phong`, `ma_phong_kho`, `dia_chi_mac`:

- Không gửi hoặc gửi `null` là không đổi; không có trường nào thì 400.
- `feed_key` và `ma_phan_loai` không sửa được (gửi lên bị 422), vì lịch sử bản ghi gắn với feed và loại thiết bị.
- Đổi `dia_chi_mac` là thay bo mạch hỏng (UC01-A1): giữ nguyên lịch sử, `dung_luong_pin` về `null` cho tới khi bo mạch mới báo pin.
- Chuyển phòng: phòng mới phải trong phạm vi; lịch sử bản ghi đi theo thiết bị.

`DELETE /api/devices/{device_id}` không xóa dòng mà đặt `NGUNG_SU_DUNG`, đồng thời đóng cảnh báo mất kết nối (không có rule) đang mở của thiết bị, người xử lý là người gọi. Cảnh báo có rule giữ nguyên. Backend bỏ nghe feed của thiết bị ngay; feed trên Adafruit IO **không bị xóa** (muốn trả lại hạn mức thì xóa tay trên io.adafruit.com, dữ liệu trong MySQL vẫn giữ). `PATCH .../activate` đưa thiết bị về trạng thái như khi mới đăng ký. Gọi lại khi thiết bị đã ở đúng trạng thái thì không đổi gì và không phát sự kiện.

Mỗi thao tác thành công phát `device.created`, `device.updated` (kèm `ma_phong_kho_cu`), `device.deactivated` hoặc `device.activated` lên EventBus (mục "Sự kiện nội bộ").

### Người dùng và vai trò

Quyền theo vai trò:

| Endpoint | Chủ doanh nghiệp | Quản lý kho | Nhân viên |
|---|---|---|---|
| `GET /roles` | Được | Được | Được |
| `GET /users` | Quản lý và nhân viên của các phòng trong kho mình | Nhân viên của các phòng mình phụ trách | 403 |
| `GET /users/{id}` | Chính mình hoặc cấp dưới | Chính mình hoặc cấp dưới | Chính mình |
| `POST /users` | Được | 403 | 403 |
| `PUT`, `DELETE /users/{id}`, `PATCH .../unlock` | Với cấp dưới | 403 | 403 |
| `POST /users/{id}/reset-password` | Chính mình hoặc cấp dưới | Chính mình; cấp dưới thì 403 | Chính mình |

Ngoài phạm vi (không phải cấp dưới) luôn trả 404 `User not found`, kể cả với chủ doanh nghiệp.

`POST /api/users`:

```json
{"ten_nguoi_dung": "Nguyễn Văn F", "thong_tin_dang_nhap": "nv.f", "mat_khau": "123456",
 "ma_vai_tro": 3, "ds_ma_phong_kho": [1, 2]}
```

- `ma_vai_tro` chỉ nhận `2` (quản lý kho) hoặc `3` (nhân viên). Chủ doanh nghiệp tạo bằng dòng lệnh.
- `ds_ma_phong_kho` chỉ dùng cho nhân viên; phải là phòng trong phạm vi người gọi. Quản lý kho được gán ở phòng kho (`PhongKho.ma_nguoi_quan_ly`), không gán ở đây.
- `thong_tin_dang_nhap` từ 3 đến 50 ký tự, không trùng (409 `Login name already exists`). `mat_khau` tối thiểu 6 ký tự, lưu dạng băm bcrypt.
- **Tài khoản mới chưa gán phòng chưa là cấp dưới của ai**: không hiện trong `GET /users`, không sửa hay khóa được qua API, danh sách liên hệ tin nhắn rỗng. Nên truyền `ds_ma_phong_kho` ngay khi tạo nhân viên.

`PUT /api/users/{id}` nhận `ten_nguoi_dung`, `ma_vai_tro`, `ds_ma_phong_kho` (đều không bắt buộc):

- Trường không gửi hoặc gửi `null` nghĩa là không đổi.
- `ds_ma_phong_kho` thay toàn bộ phân công cũ, chỉ áp dụng cho nhân viên.
- Không đổi được vai trò khi người đó còn phụ trách hoặc được phân công phòng (409), khớp với trigger ở migration V2.

`DELETE /api/users/{id}` không xóa dòng mà **khóa** tài khoản (`trang_thai_tai_khoan = BI_KHOA`); không tự khóa chính mình (400). Tài khoản bị khóa nhận 403 ở mọi endpoint.

### Nhà kho

- `GET /api/warehouses`: mọi vai trò, chỉ các kho trong phạm vi; `so_luong_phong_kho` đếm mọi phòng của kho.
- `GET /api/warehouses/{id}`: `ds_phong_kho` chỉ gồm các phòng trong phạm vi người gọi (quản lý chỉ thấy phòng mình phụ trách, nhân viên chỉ thấy phòng được phân công).
- `POST`, `PUT`, `DELETE`: chỉ chủ doanh nghiệp (vai trò khác 403), và chỉ với kho mình sở hữu (kho khác 404).
- `PUT` nhận `ten_nha_kho`, `vi_tri_nha_kho`; gửi `null` là không đổi; không có trường nào để đổi thì 400 `No fields to update`.
- `DELETE` trả 204; kho còn phòng thì 409 `Cannot delete a warehouse that still has storage rooms`.

### Tin nhắn nội bộ

**Phạm vi nhắn tin** (`get_contact_ids`): chỉ nhắn được cho người **cùng tổ chức**, gồm:

- Chủ doanh nghiệp của các nhà kho liên quan.
- Quản lý của mọi phòng trong các nhà kho đó.
- Nhân viên của mọi phòng trong các nhà kho đó.

Với chủ doanh nghiệp, "các nhà kho liên quan" là kho mình sở hữu. Với quản lý và nhân viên, đó là kho chứa các phòng mình phụ trách hoặc được phân công. Người chưa có phòng nào có danh sách liên hệ rỗng.

`POST /api/messages`:

```json
{"ma_nguoi_nhan": 3, "noi_dung_tin_nhan": "Nhiệt độ phòng A1 vượt ngưỡng, nhờ anh kiểm tra",
 "ma_nhat_ki_canh_bao": 15, "ma_thiet_bi_canh_bao": 1}
```

| Trường hợp | Mã |
|---|---|
| Gửi cho chính mình | 400 `Cannot send a message to yourself` |
| Người nhận không tồn tại hoặc ngoài tổ chức | 404 `Recipient not found` (không lộ việc tài khoản có tồn tại) |
| Người nhận bị khóa | 400 `Recipient account is locked` |
| Chỉ gửi một trong hai trường cảnh báo | 422 |
| Cảnh báo không tồn tại hoặc thuộc phòng ngoài phạm vi người gửi | 404 `Attached alert not found` |
| Người nhận không có quyền xem phòng của cảnh báo | 400 `Recipient cannot access the attached alert` |

Mỗi tin nhắn trả về có dạng:

```json
{"ma_tin_nhan": 7, "ma_nguoi_gui": 5, "ten_nguoi_gui": "Em", "ma_nguoi_nhan": 3, "ten_nguoi_nhan": "Cường",
 "ma_nhat_ki_canh_bao": 15, "ma_thiet_bi_canh_bao": 1, "noi_dung_tin_nhan": "...",
 "thoi_gian_gui": "2026-12-24T08:00:00+00:00", "thoi_gian_nhan": null, "tinh_trang_xac_nhan": 0}
```

- `GET /api/messages`: tham số `box` = `inbox` (mặc định), `sent` hoặc `all`; `only_unconfirmed=true` chỉ lấy tin chưa xác nhận; `limit` (1 đến 200, mặc định 50), `offset`. Xếp mới trước.
- `PATCH .../receive`: chỉ người nhận; điền `thoi_gian_nhan` ở lần đầu, gọi lại không đổi gì.
- `PATCH .../confirm`: chỉ người nhận; đặt `tinh_trang_xac_nhan = 1`, trigger V2 tự điền `thoi_gian_nhan` nếu còn trống. Lần xác nhận đầu tiên phát sự kiện `message.confirmed` để báo cho người gửi.
- Người gửi xem tin mình đã gửi được xác nhận chưa bằng `GET /api/messages?box=sent` (trường `tinh_trang_xac_nhan`).
- Xác nhận tin nhắn **không** đóng cảnh báo đính kèm. Việc xử lý cảnh báo (người xử lý, ghi chú) ghi ở `NhatKiCanhBao`, thuộc API cảnh báo (chưa có).

## Trạng thái thiết bị và cảnh báo mất kết nối

`device_monitor.py` chạy mỗi **60 giây**:

1. Đọc ngưỡng từ `RuleEngine.gioi_han_tren` của rule `ma_xu_ly = 'CANH_BAO_MAT_KET_NOI'` (migration V5), tính bằng **giây**. Không có rule hoặc giá trị không hợp lệ thì dùng 300 giây.
2. Tìm thiết bị (cảm biến lẫn thiết bị điều khiển) đang `HOAT_DONG`, có `thoi_gian_hoat_dong_lan_cuoi` khác `NULL` và cũ hơn ngưỡng.
3. Với mỗi thiết bị:
   - Chuyển sang `MAT_KET_NOI`.
   - Tạo một dòng `NhatKiCanhBao` loại `ma_canh_bao = 3`, `ma_rule = NULL`, nếu thiết bị chưa có cảnh báo loại này đang mở. Ràng buộc `UNIQUE` của bảng chỉ áp cho cảnh báo có rule, nên backend tự kiểm tra trùng.
   - Phát `device.status_changed`.

Thiết bị được coi là còn sống khi có một trong hai tín hiệu:

| Tín hiệu | Áp dụng cho | Nơi xử lý |
|---|---|---|
| Điểm dữ liệu đo trên feed của thiết bị | Cảm biến đó | `telemetry.save_telemetry_point()` |
| Tin `MAC\|pin\|RSSI\|thời gian chạy` trên feed `trang-thai` (firmware gửi mỗi 60 giây) | **Mọi thiết bị có `dia_chi_mac` trùng MAC**, kể cả quạt, máy nén; cập nhật thêm `dung_luong_pin` | `device_status.save_board_status()` |

Cả hai cùng gọi `device_status.mark_devices_alive()`:

- Luôn cập nhật `thoi_gian_hoat_dong_lan_cuoi` (giữ giá trị mới hơn).
- Chỉ khi thời điểm tín hiệu **trong ngưỡng mất kết nối** mới đưa thiết bị `MAT_KET_NOI` về `HOAT_DONG`, đóng các cảnh báo loại 3 **không có rule** đang mở (`trang_thai_xu_ly = 'DA_XU_LY'`, `ma_nguoi_dung = NULL`, `ghi_chu_xu_ly = 'Thiết bị đã gửi dữ liệu trở lại'`) và phát `device.status_changed`. Điểm cũ lấy về khi đọc bù chỉ cập nhật thời gian, không làm thiết bị "sống lại" rồi bị đánh dấu mất kết nối ngay sau đó.
- Bỏ qua thiết bị `NGUNG_SU_DUNG`.

Tin `trang-thai` có MAC chưa đăng ký chỉ ghi log `Bỏ qua trạng thái của bo mạch chưa đăng ký`. Tin sai định dạng hoặc pin ngoài 0–100 ghi log `Bỏ qua tin trạng thái không hợp lệ`, không làm ngắt kết nối. Vì vậy `dia_chi_mac` trong CSDL **phải trùng MAC bo mạch gửi lên** (dạng `AA:BB:CC:DD:EE:FF`); bo mạch thật phòng A1 hiện gửi `30:83:98:7D:14:34`.

Việc đóng cảnh báo **không có người xử lý** cần CHECK `NhatKiCanhBao_chk_DaXuLy_NguoiXuLy` đã được nới. V5 nới lần đầu (cho cảnh báo loại 3), V6 định nghĩa lại theo `ma_rule`:

- Cảnh báo có rule vẫn bắt buộc có người xử lý như V2.
- Cảnh báo không có rule (do hệ thống tạo) được đóng mà không có người xử lý.
- Mọi cảnh báo đã xử lý vẫn phải có `thoi_gian_xu_ly`.

Nếu CSDL chưa migrate tới V5, câu lệnh đóng cảnh báo bị MySQL từ chối (lỗi 3819). Khi đó điểm dữ liệu bị hủy, và `iot_gateway` kết nối lại liên tục.

Liên quan đến nhiệm vụ 14:

- Thiết bị mới đăng ký hoặc vừa dùng lại ở `MAT_KET_NOI` cho tới tín hiệu đầu tiên, nên `device_monitor` không tạo cảnh báo cho thiết bị chưa từng kết nối.
- Ngừng sử dụng thiết bị đóng luôn cảnh báo mất kết nối đang mở, vì `telemetry` và `device_monitor` không còn xét thiết bị `NGUNG_SU_DUNG`.

Kiểm tra trong Workbench:

```sql
SELECT ma_nhat_ki_canh_bao, ma_thiet_bi, trang_thai_xu_ly, ma_nguoi_dung,
       CONVERT_TZ(thoi_gian_phat, '+00:00', '+07:00') AS phat_vn,
       CONVERT_TZ(thoi_gian_xu_ly, '+00:00', '+07:00') AS xu_ly_vn, ghi_chu_xu_ly
FROM NhatKiCanhBao WHERE ma_canh_bao = 3 ORDER BY thoi_gian_phat DESC LIMIT 5;
```

## Sự kiện nội bộ (EventBus)

| Sự kiện | Phát từ | Dữ liệu chính | Đã đến trình duyệt chưa |
|---|---|---|---|
| `telemetry.created` | `telemetry.py` | `ma_thiet_bi`, `feed_key`, `gia_tri_thong_so`, `thoi_gian_ghi` | Có, qua WebSocket phòng |
| `device.status_changed` | `device_monitor.py`, `device_status.py` | `ma_thiet_bi`, `ma_phong_kho`, `ten_thiet_bi`, `trang_thai_hoat_dong`, `thoi_gian_cap_nhat` | Có, qua WebSocket phòng của thiết bị |
| `message.created` | `messages.py` | Tin nhắn (dạng như REST) | Chưa (cần WebSocket theo người dùng, báo cho người nhận) |
| `message.confirmed` | `messages.py` | Tin nhắn (dạng như REST) | Chưa (cần WebSocket theo người dùng, báo cho người gửi) |
| `device.created`, `device.updated`, `device.deactivated`, `device.activated` | `device_management.py` | `ma_thiet_bi`, `feed_key`, `ma_phong_kho`, `la_cam_bien`, `trang_thai_hoat_dong` (`device.updated` thêm `ma_phong_kho_cu`) | Có, qua WebSocket của phòng (cả phòng cũ khi chuyển phòng); `iot_gateway` cũng nghe |

`message.created` và `message.confirmed` đã được phát sẵn, chờ WebSocket theo người dùng.

## Hướng dẫn cho frontend

Chi tiết các thay đổi frontend cần làm theo nhiệm vụ 14 (xử lý sự kiện WebSocket mới, trạng thái thiết bị, màn hình quản lý thiết bị): `docs/FRONTEND_INTEGRATION.md`.

Repo `fresh-food-storage-frontend` đã nối các API phòng, thiết bị và WebSocket. Cấu hình phía frontend (file `.env.local`, không commit):

```
VITE_API_BASE_URL=http://localhost:8000/api
VITE_DEV_USER_ID=1
VITE_WS_URL=ws://localhost:8000/api/ws/storage-rooms/{room_id}
```

- `VITE_API_BASE_URL` phải có `/api` ở cuối; thiếu thì mọi lệnh gọi trả 404.
- `VITE_DEV_USER_ID` được gửi thành header `X-User-Id` và tham số `?user_id=` (tạm thời, đến nhiệm vụ 6).
- Mở frontend đúng địa chỉ có trong `CORS_ORIGINS` (`http://localhost:5173`, không dùng `127.0.0.1:5173`). CORS của backend cho phép mọi header (`allow_headers=["*"]`) nên header `X-User-Id` đi qua được.
- Sửa `.env.local` xong phải khởi động lại `npm run dev`.

Luồng màn hình và endpoint tương ứng:

| Màn hình (frontend) | Gọi |
|---|---|
| Thanh bên: danh sách phòng | `GET /api/storage-rooms` |
| Thanh bên: mở một phòng để xem thiết bị | `GET /api/storage-rooms/{room_id}/devices` |
| Dashboard phòng | `GET /api/storage-rooms/{room_id}/readings` (biểu đồ, giá trị hiện tại, ngưỡng) + `GET /api/storage-rooms/{room_id}/devices` (trạng thái) + WebSocket phòng (dữ liệu mới, trạng thái, thay đổi danh sách thiết bị) |
| Chi tiết thiết bị | `GET /api/devices/{device_id}`; với cảm biến thêm `GET /api/devices/{device_id}/readings` (lọc thời gian) |
| Điều khiển (trong chi tiết thiết bị điều khiển) | `POST /api/devices/{device_id}/commands` (nhiệm vụ 10, **chưa có**, hiện trả 404) |
| Cảnh báo của phòng | `GET /api/storage-rooms/{room_id}/alerts` (**chưa có**, hiện trả 404) |
| Quản lý nhân sự (chưa có màn hình) | `GET /api/roles`, `GET/POST /api/users`, `PUT/DELETE /api/users/{id}`, `PATCH /api/users/{id}/unlock` |
| Quản lý nhà kho, phòng kho (chưa có màn hình) | `GET/POST /api/warehouses`, `GET/PUT/DELETE /api/warehouses/{id}`, `POST /api/storage-rooms`, `GET/PUT/DELETE /api/storage-rooms/{id}` |
| Quản lý thiết bị (chưa có màn hình) | `GET /api/device-types` (chọn loại), `POST /api/devices`, `PUT /api/devices/{id}`, `DELETE /api/devices/{id}`, `PATCH /api/devices/{id}/activate`; danh sách có cả thiết bị đã ngừng: `GET /api/storage-rooms/{room_id}/devices?include_inactive=true` |
| Tin nhắn (chưa có màn hình) | `GET /api/messages/contacts` (chọn người nhận), `POST /api/messages`, `GET /api/messages?box=...` (hỏi lại định kỳ cho tới khi có WebSocket theo người dùng), `PATCH .../receive` khi mở tin, `PATCH .../confirm` |

Lưu ý khi làm dashboard phòng:

- **Mỗi đại lượng một biểu đồ, chung trục thời gian.** Nhiệt độ (khoảng -25 đến 5 °C), độ ẩm (85 đến 95 %), áp suất (980 đến 1040 hPa) chênh nhau quá lớn để chung một trục tung. Vẽ `nguong` thành đường ngang trên biểu đồ tương ứng.
- **Lọc theo `event`:** WebSocket gửi nhiều loại tin; chỉ nối vào biểu đồ các tin `telemetry.created`, bỏ qua loại chưa biết.
- **Cập nhật tức thời:** mỗi tin WebSocket `telemetry.created` được nối vào cuối `ban_ghi` của đúng `ma_thiet_bi`; bỏ qua điểm đã có cùng `thoi_gian_ghi` (một điểm có thể đến bằng cả REST lẫn WebSocket trong lúc vừa mở trang); bỏ các điểm cũ hơn 24 giờ ở đầu danh sách.
- **Mất kết nối WebSocket:** kết nối lại rồi gọi lại `/readings` để lấp khoảng bị lỡ.
- **Cảm biến không có dữ liệu trong 24 giờ** (`ban_ghi` rỗng): hiện "Không có dữ liệu trong 24 giờ" kèm trạng thái lấy từ `/devices`.
- **Thời gian:** mọi giá trị là UTC dạng `...+00:00`; đổi sang giờ Việt Nam khi hiển thị, ví dụ `new Date(s).toLocaleString("vi-VN", { timeZone: "Asia/Ho_Chi_Minh" })`.
- **Cảm biến hay thiết bị điều khiển:** `don_vi_do` khác `null` là cảm biến; `null` là thiết bị điều khiển (quạt, máy nén).

## Thu nhận dữ liệu từ Adafruit IO

`iot_gateway.py` chạy theo thứ tự sau mỗi lần kết nối (tự kết nối lại sau 5 giây nếu lỗi):

1. Đọc danh sách cảm biến từ CSDL, **đăng ký** topic MQTT `{AIO_USERNAME}/feeds/{feed_key}/json` cho từng feed, và topic của feed `trang-thai`. Vẫn kết nối khi chưa có cảm biến nào.
2. **Đọc bù** qua REST từng feed, từ thời điểm mới nhất đã có trong CSDL. Đăng ký trước rồi mới đọc bù để không lỡ tin trong khoảng giữa.
3. **Nhận tức thời** qua MQTT. Tin của feed cảm biến đi vào `telemetry`, tin của feed `trang-thai` đi vào `device_status` (feed `trang-thai` không đọc bù, vì tin cũ không cho biết thiết bị đang sống).

Khi đang chạy, sự kiện `device.created` / `device.activated` của một cảm biến làm `iot_gateway` đăng ký thêm topic và đọc bù feed đó (chạy nền); `device.deactivated` làm `iot_gateway` hủy topic. Thiết bị điều khiển không được nghe feed (không có dữ liệu đo).

Quy tắc dữ liệu:

- **Định dạng khác nhau giữa hai đường.** REST trả danh sách điểm dữ liệu (`value`, `created_at` ở cấp ngoài). Topic MQTT `/json` trả **thông tin cả feed**, điểm dữ liệu nằm trong trường `data`. `created_at` ở cấp ngoài của tin MQTT là **ngày tạo feed**, không dùng.
- **`thoi_gian_ghi` = `created_at` của Adafruit, giờ UTC, cắt về đơn vị giây.** MQTT gửi kèm phần nghìn giây còn REST thì không; cắt về giây để cùng một điểm đo nhận qua hai đường có cùng thời điểm.
- **Chống trùng:** `UNIQUE(ma_thiet_bi, thoi_gian_ghi)` (migration V4) kết hợp `INSERT IGNORE`.
- **Giao dịch:** ghi trong `async with SessionLocal() as session, session.begin():`. Thiếu `session.begin()` thì dữ liệu bị hủy khi đóng phiên dù `rowcount = 1`.
- Tin hoặc điểm dữ liệu không hợp lệ (không phải số, thiếu trường) chỉ bị bỏ qua và ghi log, không làm ngắt kết nối. Lỗi CSDL (ví dụ vi phạm ràng buộc) thì **có** làm ngắt và kết nối lại.
- **Điểm gửi lùi giờ** (kèm `created_at` trong quá khứ) không đến qua MQTT, và đọc bù chỉ lấy điểm mới hơn điểm mới nhất đã lưu. Điểm lùi về trước điểm mới nhất đã lưu vì thế không vào CSDL.
- **Lưu trữ:** Adafruit IO (gói Free) chỉ giữ mỗi điểm 30 ngày; dữ liệu lâu dài nằm trong MySQL. Backend phải chạy ít nhất một lần trong 30 ngày kể từ khi dữ liệu được gửi để đọc bù kịp.

Log khi chạy bình thường:

| Log | Ý nghĩa |
|---|---|
| `Đã kết nối Adafruit IO, đang nghe N feed: ...` | Kết nối MQTT thành công |
| `Đọc bù a1-nhiet-do: lưu N điểm mới.` | Kết quả đọc bù của một feed |
| `Không đọc bù được feed a2-nhiet-do: ... 404 ...` | Feed có trong CSDL nhưng chưa tạo trên Adafruit IO (bình thường với dữ liệu mẫu) |
| `Đọc bù xong, bắt đầu nhận dữ liệu tức thời.` | Bắt đầu nhận tin MQTT |
| `Nhận a1-nhiet-do = -19.6 (...)` | Một điểm mới nhận qua MQTT đã được lưu |
| `Đã tạo feed a2-thu trên Adafruit IO.` | Feed được tạo khi đăng ký thiết bị |
| `Bắt đầu nghe feed ...` / `Ngừng nghe feed ...` | Nghe hoặc bỏ nghe feed theo sự kiện, không cần khởi động lại |
| `Trạng thái bo mạch 30:83:...\|100\|...: cập nhật N thiết bị.` | Một tin `trang-thai` đã cập nhật N thiết bị cùng MAC |
| `Bỏ qua trạng thái của bo mạch chưa đăng ký: ...` | MAC chưa có trong CSDL (kiểm tra `dia_chi_mac`) |
| `Bỏ qua tin trạng thái không hợp lệ: ...` | Tin `trang-thai` sai định dạng hoặc pin ngoài 0–100 |
| `Bỏ qua dữ liệu không hợp lệ từ ...` | Điểm dữ liệu lỗi bị bỏ qua |
| `Lỗi kết nối Adafruit IO (...), thử kết nối lại sau 5s...` | Lỗi bất kỳ trong vòng lặp; xem tên loại lỗi trong ngoặc |

Gửi dữ liệu thử: file `firmware/adafruit.http` (extension **REST Client**, đọc `AIO_USERNAME`/`AIO_KEY` từ `firmware/.env`) hoặc nút **Add Data** trên trang feed của io.adafruit.com. Hạn chế gửi dữ liệu thử lên feed thật: mọi điểm đều được lưu vĩnh viễn vào MySQL và hiện trên biểu đồ.

## Dữ liệu thời gian thực (WebSocket)

```
ws://<host>/api/ws/storage-rooms/{room_id}?user_id=<ma_nguoi_dung>
```

- Bị từ chối khi người dùng không tồn tại, bị khóa, thiếu `user_id`, hoặc phòng ngoài phạm vi. Backend từ chối trước khi bắt tay xong, nên trình duyệt báo mã đóng **1006** và log uvicorn ghi `403 [rejected]`.
- Danh sách thiết bị của phòng lấy từ CSDL lúc có người mở phòng (bỏ thiết bị `NGUNG_SU_DUNG`), sau đó **tự cập nhật** theo sự kiện `device.*`: thiết bị mới đăng ký, chuyển vào hoặc chuyển ra, ngừng hoặc dùng lại có hiệu lực ngay, không cần kết nối lại (nhiệm vụ 14.2).
- Các loại tin gửi xuống: `telemetry.created`, `device.status_changed`, `device.created`, `device.updated`, `device.deactivated`, `device.activated`. Sự kiện `device.updated` khi chuyển phòng được gửi tới **cả phòng cũ và phòng mới**.
- Mỗi tin có dạng `{"event": ..., "data": {...}}` (thời gian cùng định dạng với REST), ví dụ:

  ```json
  {"event": "telemetry.created",
   "data": {"ma_thiet_bi": 1, "feed_key": "a1-nhiet-do",
            "gia_tri_thong_so": -19.6, "thoi_gian_ghi": "2026-11-24T19:07:11+00:00"}}
  {"event": "device.status_changed",
   "data": {"ma_thiet_bi": 12, "ma_phong_kho": 1, "ten_thiet_bi": "Quạt A1",
            "trang_thai_hoat_dong": "MAT_KET_NOI", "thoi_gian_cap_nhat": "2026-12-26T05:00:00+00:00"}}
  ```

Cách dùng ở dashboard phòng ("ảnh chụp + dòng cập nhật"):

1. Gọi `GET /api/storage-rooms/{room_id}/readings` để lấy dữ liệu 24 giờ.
2. Mở WebSocket; mỗi tin `telemetry.created` được nối vào cuối `ban_ghi` của `ma_thiet_bi` tương ứng.
3. Khi mất kết nối: kết nối lại, rồi gọi lại bước 1 để lấp khoảng dữ liệu bị lỡ.

### Kịch bản kiểm thử (đã chạy tay, đều đạt)

Mở `http://127.0.0.1:8000/docs`, F12 → Console, dán hàm trợ giúp:

```js
function ketNoi(roomId, userId, ten) {
  const url = `ws://127.0.0.1:8000/api/ws/storage-rooms/${roomId}` + (userId ? `?user_id=${userId}` : "");
  const ws = new WebSocket(url);
  ws.onopen = () => console.log(`[${ten}] ĐÃ KẾT NỐI`);
  ws.onmessage = (e) => console.log(`[${ten}] NHẬN:`, JSON.parse(e.data));
  ws.onclose = (e) => console.log(`[${ten}] ĐÓNG, code = ${e.code}`);
  return ws;
}
```

| Ca | Lệnh | Gửi lên | Mong đợi |
|---|---|---|---|
| T1 | `t1 = ketNoi(1, 1, "T1")` | `a1-nhiet-do` | Kết nối được; nhận sự kiện của thiết bị 1 |
| T2 | `t2 = ketNoi(2, 1, "T2")` | `a1-nhiet-do` | Kết nối được; **không** nhận (thiết bị 1 thuộc phòng 1) |
| T3 | `ketNoi(1, 2, "T3")` | – | Bị từ chối (phòng của chủ doanh nghiệp khác) |
| T4 | `ketNoi(3, 3, "T4")` | – | Bị từ chối (quản lý không phụ trách phòng 3) |
| T5 | `t5 = ketNoi(1, 5, "T5")` | `a1-ap-suat` | Nhân viên được phân công: nhận sự kiện của thiết bị 11 |
| T6 | `ketNoi(1, 10, ...)`, `ketNoi(1, 999, ...)`, `ketNoi(1, null, ...)` | – | Cả ba bị từ chối (bị khóa, không tồn tại, thiếu `user_id`) |
| T7 | `t7a = ketNoi(1, 1, "T7a")`, `t7b = ketNoi(1, 1, "T7b")` | `a1-do-am` | Cả hai cùng nhận |
| T8 | `t7a.close()` | `a1-do-am` | T7a đóng (mã 1005); T7b vẫn nhận; log uvicorn không lỗi |

Kịch bản nhiệm vụ 14.1–14.3, với `p1 = ketNoi(1, 1, "P1")`, `p2 = ketNoi(2, 1, "P2")`:

| # | Làm | Mong đợi |
|---|---|---|
| 1 | Đăng ký cảm biến vào phòng 2 | Log `Đã tạo feed`, `Bắt đầu nghe feed`; P2 nhận `device.created` |
| 2 | Add Data vào feed đó | P2 nhận `device.status_changed` (`HOAT_DONG`) và `telemetry.created` |
| 3 | `PUT /api/devices/{id}` chuyển sang phòng 1 | P1 và P2 cùng nhận `device.updated`; dữ liệu sau đó chỉ đến P1 |
| 4 | `DELETE` rồi `PATCH .../activate` | `Ngừng nghe feed` / `Bắt đầu nghe feed`; điểm gửi lúc bị ngừng được đọc bù khi dùng lại |
| 5 | Gửi `MAC\|pin\|RSSI\|thời gian chạy` lên `trang-thai` (mục A7 `firmware/adafruit.http`) | Mọi thiết bị cùng MAC có pin mới, `HOAT_DONG`; MAC lạ hoặc tin sai chỉ ghi log |
| 6 | Ngừng gửi `trang-thai` quá ngưỡng | Quạt (thiết bị điều khiển) chuyển `MAT_KET_NOI`, có cảnh báo loại 3 |
| 7 | Tắt backend, gửi điểm, chờ quá ngưỡng, bật lại | Điểm được đọc bù nhưng thiết bị vẫn `MAT_KET_NOI` |

Để thử nhanh ca 6 và 7, tạm hạ ngưỡng: `UPDATE RuleEngine SET gioi_han_tren = 60 WHERE ma_xu_ly = 'CANH_BAO_MAT_KET_NOI';`, thử xong trả về `300`.

## Migration liên quan đến backend

Toàn bộ migration nằm ở `database/migration/` (xem README gốc). Các migration backend phụ thuộc trực tiếp:

| Migration | Nội dung | Dùng ở |
|---|---|---|
| V4 | `UNIQUE(ma_thiet_bi, thoi_gian_ghi)` trên `BangGhiDuLieu` | Chống trùng trong `telemetry.py` |
| V5 | Rule `CANH_BAO_MAT_KET_NOI` (ngưỡng mất kết nối, đơn vị giây, mặc định 300); nới CHECK cho cảnh báo loại 3 | `device_monitor.py`, `telemetry.py` |
| V6 | Định nghĩa lại CHECK `NhatKiCanhBao_chk_DaXuLy_NguoiXuLy` theo `ma_rule`: cảnh báo không có rule được đóng mà không có người xử lý | `telemetry.py` tự đóng cảnh báo mất kết nối |

Không sửa migration đã chạy; thay đổi cấu trúc mới luôn thêm file `V<n>__...sql` mới. Sau V6, ca kiểm thử ràng buộc nào mong đợi lỗi 3819 cho cảnh báo **không có rule** đã xử lý mà thiếu người xử lý cần đổi sang cảnh báo có rule.

## Quy ước

- **Tiếng Anh:** đường dẫn (chữ thường, nối bằng `-`), tên file, hàm, lớp, tag, thông báo lỗi.
- **Tiếng Việt:** trường JSON, trùng tên cột CSDL (`ma_phong_kho`, `gia_tri_thong_so`…). Trường tính toán đặt cùng kiểu (`so_luong_thiet_bi`, `ds_ma_phong_kho`).
- **Mỗi file nghiệp vụ** có một router với `prefix="/api"` và một tag riêng.
- **Thời gian:** CSDL lưu UTC; REST và WebSocket đều trả dạng `...+00:00`, frontend tự đổi sang giờ Việt Nam. Xem giờ Việt Nam trong Workbench: `CONVERT_TZ(thoi_gian_ghi, '+00:00', '+07:00')`.
- **Khoảng thời gian:** `start <= thoi_gian_ghi <= end` (gồm cả hai mốc) ở mọi endpoint bản ghi.
- **Cảm biến và thiết bị điều khiển:** thiết bị có `don_vi_do` khác `null` là cảm biến (có bản ghi đo); `null` là thiết bị điều khiển.
- **SQL:** giá trị luôn truyền qua tham số `:ten`, không ghép chuỗi (chống SQL injection). Chỉ ghép thêm các đoạn SQL cố định viết sẵn trong code (kể cả tên cột trong `UPDATE`, lấy từ trường của model). Danh sách cho `IN` dùng `bindparam(..., expanding=True)`. Kiểm tra rỗng bằng `IS NULL`/`IS NOT NULL`, so sánh giá trị bằng `=`/`<>`.
- **Phạm vi:** mọi endpoint lọc dữ liệu qua `get_room_ids()` (hoặc hàm suy ra từ đó: cấp dưới, nhà kho, liên hệ). Ngoài phạm vi trả 404, không trả 403, để không lộ dữ liệu của tổ chức khác. 403 chỉ dùng khi đối tượng nằm trong phạm vi nhưng vai trò không được thao tác.
- **Cập nhật một phần (`PUT`):** trường không gửi hoặc gửi `null` nghĩa là không đổi.
- **Sự kiện EventBus** đặt tên `<đối tượng>.<hành động>` (`telemetry.created`, `message.confirmed`), dữ liệu cùng dạng JSON với REST.
- **Bắt lỗi chung `Exception`** chỉ ở nơi cố ý (vòng kết nối lại, EventBus, gửi WebSocket), kèm `# noqa: BLE001` và lý do.

## Kiểm tra nhanh (dữ liệu mẫu)

| `X-User-Id` | Tài khoản | Vai trò | Phòng truy cập được |
|---|---|---|---|
| 1 | chu.an | Chủ doanh nghiệp | 1, 2, 3 |
| 2 | chu.binh | Chủ doanh nghiệp | 4 |
| 3 | ql.cuong | Quản lý kho | 1, 2 |
| 5 | nv.em | Nhân viên vận hành | 1, 2 |
| 10 | nv.khoa | Bị khóa | – (403) |

Ví dụ:

| `X-User-Id` | Gọi | Mong đợi |
|---|---|---|
| 1 | `GET /api/storage-rooms/1/readings` | Cảm biến 1, 2, 11 của phòng 1, mỗi cảm biến có `nguong` và `ban_ghi` 24 giờ |
| 1 | `GET /api/storage-rooms/1/devices` | Thiết bị 1, 2, 3, 11, 12 (không có thiết bị 10 đã ngừng sử dụng) |
| 1 | `GET /api/devices/12` | Quạt A1: `don_vi_do: null`, `ban_ghi_moi_nhat: null` |
| 1 | `GET /api/devices/3/readings` | 400 (máy nén không có bản ghi) |
| 1 | `GET /api/storage-rooms/4/readings` | 404 (phòng của chủ doanh nghiệp khác) |
| 1 | `GET /api/messages/contacts` | Người của tổ chức `chu.an`, không có 1 và không có 2 |
| 5 | `GET /api/messages/contacts` | Có 1 và 3; không có 2 |
| 5 | `POST /api/messages` gửi cho 2 | 404 `Recipient not found` |
| 3 | `POST /api/users/5/reset-password` | 403 (quản lý không đặt lại mật khẩu cho người khác) |
| 1 | `GET /api/warehouses` | Chỉ các kho của `chu.an` |
| 5 | `GET /api/users` | 403 |
| 1 | `GET /api/device-types` | Danh sách loại, có `la_cam_bien` |
| 1 | `POST /api/devices` với `feed_key` `a1-nhiet-do` | 409 (đã có) |
| 3 | `POST /api/devices` | 403 (chỉ chủ doanh nghiệp) |
| 1 | `DELETE /api/storage-rooms/1` | 409 (phòng còn thiết bị) |

Thiết bị thật đang dùng feed `a1-nhiet-do` (thiết bị 1), `a1-do-am` (2), `a1-ap-suat` (11). Các feed `a2-*`, `a3-*`, `b1-*` chỉ có trong dữ liệu mẫu.

## Hạn chế hiện tại

- **Trạng thái thiết bị điều khiển phụ thuộc feed `trang-thai`:** bo mạch phải gửi tin đều đặn (ít nhất một lần trong ngưỡng 300 giây) và `dia_chi_mac` phải trùng MAC bo mạch gửi lên; nếu không, quạt, máy nén sẽ hiện `MAT_KET_NOI`.
- **Thiết bị chưa từng có tín hiệu** (`thoi_gian_hoat_dong_lan_cuoi = NULL`) ở `MAT_KET_NOI` và không bị `device_monitor` tạo cảnh báo.
- **Điểm gửi lùi giờ trước điểm mới nhất đã lưu không vào CSDL** (mục "Thu nhận dữ liệu").
- **Một lỗi CSDL khi lưu một điểm làm ngắt và kết nối lại toàn bộ phần thu nhận** (thiết kế từ nhiệm vụ 8), ví dụ khi chưa migrate V5, V6.
- **Ngừng sử dụng thiết bị không xóa feed trên Adafruit IO**; feed vẫn tính vào hạn mức 10 feed.
- **`message.created`, `message.confirmed` chưa đến trình duyệt**, vì chưa có WebSocket theo người dùng; frontend phải hỏi lại định kỳ.
- **Thông báo lỗi của API phòng kho** (`storage_rooms.py`, phần tạo, sửa, xóa) còn tiếng Việt, chưa theo quy ước tiếng Anh.
- **Tài khoản mới chưa gán phòng** không hiện với chủ doanh nghiệp và không nhắn tin được cho tới khi được gán phòng.
- **Xác thực tạm thời** qua `X-User-Id`/`?user_id=` (nhiệm vụ 6, 6.1).

## Việc tiếp theo

- WebSocket theo người dùng cho `message.created` và `message.confirmed`.
- Frontend: xử lý các sự kiện WebSocket mới, màn hình quản lý thiết bị (`docs/FRONTEND_INTEGRATION.md`).
- Firmware: gửi feed `trang-thai` đúng định dạng, in MAC khi khởi động (`firmware/BACKEND_INTEGRATION.md`).
- Nhiệm vụ 7.1: tái cấu trúc `iot_gateway.py` thành `app/iot/` theo mẫu Adapter (`IoTAdapter`, `AdafruitAdapter`, `FakeAdapter`, chọn qua `IOT_PROVIDER`).
- Nhiệm vụ 10: điều khiển thiết bị (`POST /api/devices/{device_id}/commands`).
- API cảnh báo: danh sách cảnh báo của phòng, xử lý cảnh báo.
- Nhiệm vụ 23.1: API tổng kết dữ liệu theo khoảng (series) cho báo cáo của chủ doanh nghiệp và quản lý kho.
- Nhiệm vụ 6 và 6.1: đăng nhập JWT cho REST và WebSocket.
- Nhiệm vụ 27.1: kiểm thử tự động phần thu nhận và thời gian thực.
- Nhiệm vụ 30.1: chuẩn bị dữ liệu demo (xóa bản ghi kiểm thử, thống nhất rule phòng 1 với môi trường thật).

## Xử lý sự cố

| Triệu chứng | Nguyên nhân | Cách xử lý |
|---|---|---|
| `uvicorn is not recognized` | Chạy ở sai thư mục hoặc chưa kích hoạt venv | `cd backend`, `.\venv\Scripts\activate`, chạy lại |
| `Fatal error in launcher: Unable to create process using ...\venv\Scripts\python.exe` | Đã đổi tên hoặc di chuyển thư mục dự án; file `.exe` trong venv lưu đường dẫn cũ | Tạm thời: `python -m uvicorn app.main:app --reload`. Triệt để: xóa `venv`, tạo lại bằng `py -3.12 -m venv venv`, cài lại `requirements-dev.txt` |
| `ModuleNotFoundError: No module named 'apscheduler'` (hoặc `'bcrypt'`) | Chưa cài lại thư viện sau khi pull module giai đoạn 2 | `pip install -r requirements-dev.txt`; nếu `requirements.txt` chưa có thì thêm `apscheduler>=3.10,<4` và `bcrypt` |
| `NotImplementedError` (`add_reader`) ở phần Adafruit | Windows, chạy uvicorn không có `--reload` | Thêm `--reload` hoặc dùng `python dev_server.py` |
| Log lặp lại `Lỗi kết nối Adafruit IO (OperationalError...)` kèm `3819` / `Check constraint ... is violated` | CSDL chưa migrate V5, V6; đóng cảnh báo mất kết nối bị từ chối | `docker compose run --rm flyway migrate`, kiểm tra `flyway info` có V5, V6 `Success` |
| Thiết bị vừa đăng ký ở `MAT_KET_NOI` mãi, không có bản ghi | Bo mạch chưa gửi lên đúng `feed_key`; hoặc phần thu nhận đang kết nối lại liên tục vì lỗi khác | Xem log có `Bắt đầu nghe feed ...` và `Nhận ...`; kiểm tra trang feed trên Adafruit có điểm mới |
| Quạt, máy nén hiện `MAT_KET_NOI` dù bo mạch đang chạy | Bo mạch không gửi `trang-thai`, hoặc `dia_chi_mac` không trùng MAC bo mạch gửi lên | Xem log `Trạng thái bo mạch ...` hay `Bỏ qua trạng thái của bo mạch chưa đăng ký`; sửa MAC bằng `PUT /api/devices/{id}` |
| Đăng ký thiết bị trả 409 `Adafruit IO feed limit reached` | Tài khoản đã đủ hạn mức feed | Xóa feed thử hoặc feed của thiết bị đã ngừng trên io.adafruit.com |
| Đăng ký thiết bị trả 502 | Backend không gọi được Adafruit IO (mạng, khóa sai) | Kiểm tra `AIO_USERNAME`, `AIO_KEY`, kết nối mạng |
| Uvicorn báo `ModuleNotFoundError: No module named 'app'` | Chạy uvicorn ngoài thư mục `backend/` | `cd backend` rồi chạy lại, hoặc thêm `--app-dir backend` |
| Xóa phòng kho trả 409 | Phòng còn thiết bị (kể cả đã ngừng sử dụng) hoặc nhân viên được phân công | Chuyển thiết bị sang phòng khác (`PUT /api/devices/{id}`), gỡ phân công nhân viên |
| `GET /api/users/me` trả 422 | Router `users` gắn trước `auth` trong `main.py` | Gắn router `auth` trước `users` |
| Chủ doanh nghiệp không thấy tài khoản vừa tạo trong `GET /api/users` | Tài khoản chưa được gán phòng nên chưa là cấp dưới | Gán phòng (`ds_ma_phong_kho` cho nhân viên, `ma_nguoi_quan_ly` của phòng cho quản lý) |
| Gửi tin nhắn trả 404 `Recipient not found` dù người nhận tồn tại | Người nhận khác tổ chức hoặc chưa có phòng nào | Kiểm tra `GET /api/messages/contacts` của người gửi |
| Frontend nhận 404 ở `/storage-rooms/...` | Thiếu `/api` trong `VITE_API_BASE_URL` | Sửa `.env.local`, khởi động lại `npm run dev` |
| Frontend nhận 422 | Thiếu header `X-User-Id` | Kiểm tra `VITE_DEV_USER_ID` |
| Trình duyệt báo lỗi CORS | Mở frontend bằng địa chỉ không có trong `CORS_ORIGINS` | Mở `http://localhost:5173` hoặc thêm địa chỉ vào `CORS_ORIGINS` |
| Dashboard phòng không có bản ghi dù CSDL có | Dashboard chỉ lấy 24 giờ gần nhất; dữ liệu thử cũ hơn | Gửi dữ liệu mới, hoặc xem trang chi tiết thiết bị với khoảng thời gian dài hơn |
| Workbench không thấy bản ghi mới nhất | Câu `SELECT *` không có `ORDER BY` bị cắt ở "Limit to 1000 rows"; giờ trong CSDL là UTC | Dùng `ORDER BY thoi_gian_ghi DESC` và `CONVERT_TZ(thoi_gian_ghi, '+00:00', '+07:00')` |
| Thiếu một đoạn bản ghi trong CSDL | Adafruit trả `429` (vượt 30 điểm/phút trên cả tài khoản) hoặc nguồn gửi bị gián đoạn | Kiểm tra trang feed trên io.adafruit.com; nếu Adafruit có điểm mà CSDL không có, xem log đọc bù của backend |
