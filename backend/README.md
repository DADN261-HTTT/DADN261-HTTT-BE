# Backend – Hệ thống kho lạnh IoT (DADN261)

Backend viết bằng **FastAPI** (Python 3.12), đọc và ghi dữ liệu trên MySQL. Cấu trúc bảng do **Flyway** quản lý (thư mục `database/` ở gốc repo); backend không tạo hay sửa bảng.

Đây là README duy nhất của backend (trước đây tách thành `backend/README.md` và `backend/app/README.md`). Nội dung mô tả:

- Các phần đã hoàn thiện đến hết buổi demo 28/11/2026.
- Các module giai đoạn 2: người dùng, nhà kho, tin nhắn, tự phát hiện mất kết nối, tạo tài khoản chủ doanh nghiệp.
- Các chỉnh sửa trong PR `fix/device-monitor-start`: migration V6, phạm vi tin nhắn, thông báo lỗi tiếng Anh.

Phần tạm thời dùng riêng cho buổi demo (gửi dữ liệu giả, tự đánh dấu mất kết nối) đã được thay bằng phiên bản chính thức, nên không mô tả ở đây.

## Đã hoàn thiện

| Nhiệm vụ | Nội dung | File |
|---|---|---|
| 8 | Thu nhận dữ liệu cảm biến từ Adafruit IO: MQTT tức thời, REST đọc bù, chống trùng, cập nhật lần hoạt động cuối | `iot_gateway.py`, `telemetry.py` |
| 9 | Đẩy dữ liệu mới lên web qua WebSocket theo từng phòng, kiểm tra phạm vi truy cập; 8 ca kiểm thử tay đều đạt | `event_bus.py`, `realtime.py` |
| 12 | Xác thực tạm thời qua `X-User-Id`, phạm vi phòng theo vai trò, phạm vi nhắn tin theo tổ chức | `auth.py`, `messages.py` |
| 13 | Quản lý người dùng và vai trò: danh sách cấp dưới, tạo tài khoản, sửa, khóa/mở khóa, đặt lại mật khẩu | `users.py` |
| 15 | Quản lý nhà kho: danh sách, chi tiết kèm phòng kho, tạo, sửa, xóa | `warehouses.py` |
| 17.1 | Tự chuyển thiết bị sang `MAT_KET_NOI` và tạo cảnh báo khi quá ngưỡng không gửi dữ liệu; tự đóng cảnh báo khi thiết bị gửi lại | `device_monitor.py`, `telemetry.py`, migration V5, V6 |
| 19 | API danh sách phòng, dashboard phòng 24 giờ, danh sách thiết bị, chi tiết thiết bị, lịch sử bản ghi có lọc thời gian | `storage_rooms.py`, `devices.py` |
| 21 | Tin nhắn nội bộ: gửi (có thể đính kèm cảnh báo), hộp thư đến/đã gửi, đánh dấu đã nhận, xác nhận | `messages.py` |
| – | Tạo tài khoản chủ doanh nghiệp đầu tiên bằng dòng lệnh | `khoi_tao_chu.py` |
| – | Frontend (repo `fresh-food-storage-frontend`) đã nối các API phòng, thiết bị và WebSocket | – |

Chưa có:

- Đăng nhập JWT.
- Lệnh điều khiển thiết bị.
- API xem và xử lý cảnh báo.
- Đọc feed `phan-hoi` và `trang-thai`.
- WebSocket theo người dùng (để đẩy tin nhắn và trạng thái thiết bị).
- Báo cáo.

Xem thêm mục "Hạn chế hiện tại" và "Việc tiếp theo".

## Cấu trúc

```
backend/
├── app/
│   ├── __init__.py
│   ├── main.py            # tạo ứng dụng, CORS, gắn router, khởi động/dừng iot_gateway và device_monitor, endpoint sức khỏe
│   ├── configuration.py   # đọc cấu hình từ .env
│   ├── database.py        # kết nối MySQL, cấp phiên CSDL cho mỗi request
│   ├── auth.py            # người dùng hiện tại, phạm vi phòng kho theo vai trò, GET /api/users/me
│   ├── storage_rooms.py   # danh sách phòng kho, dashboard phòng (bản ghi 24 giờ)
│   ├── devices.py         # danh sách thiết bị theo phòng, chi tiết thiết bị, bản ghi của thiết bị
│   ├── users.py           # vai trò, người dùng cấp dưới, tạo/sửa/khóa tài khoản, đặt lại mật khẩu
│   ├── warehouses.py      # nhà kho: danh sách, chi tiết, tạo, sửa, xóa
│   ├── messages.py        # tin nhắn nội bộ, danh sách liên hệ, đính kèm cảnh báo
│   ├── event_bus.py       # EventBus nội bộ (mẫu Observer)
│   ├── telemetry.py       # lưu dữ liệu cảm biến, chống trùng, đưa thiết bị về HOAT_DONG, phát sự kiện
│   ├── iot_gateway.py     # kết nối Adafruit IO: MQTT tức thời + REST đọc bù
│   ├── device_monitor.py  # tác vụ định kỳ 60 giây: phát hiện thiết bị mất kết nối
│   ├── realtime.py        # WebSocket đẩy dữ liệu mới lên dashboard theo từng phòng
│   └── khoi_tao_chu.py    # dòng lệnh tạo tài khoản chủ doanh nghiệp đầu tiên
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
  Bo ESP32 ─► Adafruit IO ─MQTT/REST đọc bù─► iot_gateway ─► telemetry ─► BangGhiDuLieu, ThietBiIot (HOAT_DONG)
                                                                  │ lưu xong, có điểm mới
                                                                  ▼
                                             event_bus ("telemetry.created") ─► realtime ─WebSocket─► trình duyệt

KIỂM TRA MẤT KẾT NỐI (mỗi 60 giây)
  device_monitor ─► ThietBiIot (MAT_KET_NOI) + NhatKiCanhBao (loại 3) ─► event_bus ("device.status_changed")

ĐỌC (khi người dùng mở màn hình)
  Trình duyệt ─REST─► storage_rooms / devices / users / warehouses / messages ─► MySQL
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

Sau khi pull các module giai đoạn 2, chạy lại `pip install -r requirements-dev.txt` để cài thêm `apscheduler` (cho `device_monitor.py`) và `bcrypt` (băm mật khẩu).

Thứ tự khi chạy cùng frontend: MySQL (`docker compose up -d mysql` ở gốc repo) → backend → frontend (`npm run dev` trong repo frontend).

- Tài liệu API tự sinh: http://127.0.0.1:8000/docs (không hiển thị WebSocket).
- Kiểm tra code: `ruff check app --fix` và `ruff format app`.
- Chỉ chạy **một worker** (không dùng `--workers`); nhiều worker sẽ nhận trùng tin MQTT và chạy trùng `device_monitor`.
- Python **3.12 trở lên** (`dev_server.py` cần `asyncio.run(..., loop_factory=...)`).

### Tạo tài khoản chủ doanh nghiệp đầu tiên

API `POST /api/users` chỉ cho chủ doanh nghiệp tạo quản lý kho và nhân viên, nên tài khoản chủ doanh nghiệp đầu tiên của một bản triển khai mới được tạo bằng dòng lệnh. Trong thư mục `backend/`, đã kích hoạt venv:

```powershell
python -m app.khoi_tao_chu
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
  - Endpoint danh sách phòng và dashboard phòng.
  - `to_json_row()` chuyển dòng kết quả thành `dict` và gắn múi giờ UTC cho giá trị ngày giờ (dùng chung cho `devices.py`, `messages.py`).
  - Hằng số `DASHBOARD_HOURS = 24` (khung thời gian của dashboard) và `VALUE_RULE_CODES` (các rule có ngưỡng áp lên giá trị đo).
- **`devices.py`**:
  - `get_device()`: hàm tiện ích lấy một thiết bị trong phạm vi người dùng, không có hoặc ngoài phạm vi thì trả 404.
  - `to_db_time()`: đổi thời điểm người dùng gửi lên về giờ UTC không kèm múi giờ (dạng CSDL lưu).
  - Endpoint danh sách thiết bị theo phòng, chi tiết thiết bị, bản ghi của thiết bị.
- **`users.py`**:
  - `hash_password()`: băm mật khẩu bằng bcrypt (dùng chung cho `khoi_tao_chu.py`).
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
  - `save_telemetry_point()`: `INSERT IGNORE` vào `BangGhiDuLieu`, cập nhật `thoi_gian_hoat_dong_lan_cuoi` và đưa thiết bị về `HOAT_DONG` (trừ thiết bị đã ngừng sử dụng). Nếu thiết bị đang `MAT_KET_NOI` thì đóng cảnh báo mất kết nối và phát `device.status_changed`. Cuối cùng phát `telemetry.created` nếu là điểm mới.
- **`iot_gateway.py`**: tác vụ nền chạy suốt thời gian backend hoạt động (mục "Thu nhận dữ liệu").
- **`device_monitor.py`**: tác vụ định kỳ dùng APScheduler (mục "Trạng thái thiết bị và cảnh báo mất kết nối"). `device_monitor.start()` và `stop()` là hàm thường, gọi không có `await`.
- **`realtime.py`**: WebSocket theo từng phòng (mục "Dữ liệu thời gian thực").
- **`khoi_tao_chu.py`**: dòng lệnh tạo tài khoản chủ doanh nghiệp (mục "Tạo tài khoản chủ doanh nghiệp đầu tiên").
- **`main.py`**:
  - Tạo `app`, bật CORS.
  - Gắn router của `auth`, `storage_rooms`, `devices`, `users`, `warehouses`, `messages`, `realtime`. Router `auth` phải gắn **trước** `users`, nếu không `GET /api/users/me` bị `GET /api/users/{target_id}` bắt trước và trả 422.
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
| `WS /api/ws/storage-rooms/{room_id}?user_id=` | Nhận dữ liệu mới của các thiết bị trong phòng (mục "Dữ liệu thời gian thực") |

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
2. Tìm thiết bị đang `HOAT_DONG`, có `thoi_gian_hoat_dong_lan_cuoi` khác `NULL` và cũ hơn ngưỡng.
3. Với mỗi thiết bị:
   - Chuyển sang `MAT_KET_NOI`.
   - Tạo một dòng `NhatKiCanhBao` loại `ma_canh_bao = 3`, `ma_rule = NULL`, nếu thiết bị chưa có cảnh báo loại này đang mở. Ràng buộc `UNIQUE` của bảng chỉ áp cho cảnh báo có rule, nên backend tự kiểm tra trùng.
   - Phát `device.status_changed`.

Khi thiết bị gửi dữ liệu trở lại, `telemetry.save_telemetry_point()` thực hiện:

- Đưa thiết bị về `HOAT_DONG`.
- Đóng các cảnh báo loại 3 **không có rule** đang mở: `trang_thai_xu_ly = 'DA_XU_LY'`, `thoi_gian_xu_ly` = lúc nhận, `ma_nguoi_dung = NULL`, `ghi_chu_xu_ly = 'Thiết bị đã gửi dữ liệu trở lại'`.
- Phát `device.status_changed`.

Việc đóng cảnh báo **không có người xử lý** chỉ hợp lệ từ **migration V6**. V6 nới CHECK `NhatKiCanhBao_chk_DaXuLy_NguoiXuLy`:

- Cảnh báo có rule vẫn bắt buộc có người xử lý như V2.
- Cảnh báo không có rule (do hệ thống tạo) được đóng mà không có người xử lý.
- Mọi cảnh báo đã xử lý vẫn phải có `thoi_gian_xu_ly`.

Nếu CSDL chưa có V6, câu lệnh đóng cảnh báo bị MySQL từ chối (lỗi 3819). Khi đó điểm dữ liệu bị hủy, và `iot_gateway` kết nối lại liên tục.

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
| `device.status_changed` | `device_monitor.py`, `telemetry.py` | `ma_thiet_bi`, `trang_thai_hoat_dong`… | Chưa (frontend hỏi lại `/devices` mỗi 5 giây) |
| `message.created` | `messages.py` | Tin nhắn (dạng như REST) | Chưa (cần WebSocket theo người dùng, báo cho người nhận) |
| `message.confirmed` | `messages.py` | Tin nhắn (dạng như REST) | Chưa (cần WebSocket theo người dùng, báo cho người gửi) |

`realtime.py` hiện chỉ nghe `telemetry.created`. Ba sự kiện còn lại đã được phát sẵn, để phần WebSocket mở rộng sau này chỉ cần đăng ký nhận.

## Hướng dẫn cho frontend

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
| Dashboard phòng | `GET /api/storage-rooms/{room_id}/readings` (biểu đồ, giá trị hiện tại, ngưỡng) + `GET /api/storage-rooms/{room_id}/devices` (trạng thái, hỏi lại mỗi 5 giây) + WebSocket phòng |
| Chi tiết thiết bị | `GET /api/devices/{device_id}`; với cảm biến thêm `GET /api/devices/{device_id}/readings` (lọc thời gian) |
| Điều khiển (trong chi tiết thiết bị điều khiển) | `POST /api/devices/{device_id}/commands` (nhiệm vụ 10, **chưa có**, hiện trả 404) |
| Cảnh báo của phòng | `GET /api/storage-rooms/{room_id}/alerts` (**chưa có**, hiện trả 404) |
| Quản lý nhân sự (chưa có màn hình) | `GET /api/roles`, `GET/POST /api/users`, `PUT/DELETE /api/users/{id}`, `PATCH /api/users/{id}/unlock` |
| Quản lý nhà kho (chưa có màn hình) | `GET/POST /api/warehouses`, `GET/PUT/DELETE /api/warehouses/{id}` |
| Tin nhắn (chưa có màn hình) | `GET /api/messages/contacts` (chọn người nhận), `POST /api/messages`, `GET /api/messages?box=...` (hỏi lại định kỳ cho tới khi có WebSocket theo người dùng), `PATCH .../receive` khi mở tin, `PATCH .../confirm` |

Lưu ý khi làm dashboard phòng:

- **Mỗi đại lượng một biểu đồ, chung trục thời gian.** Nhiệt độ (khoảng -25 đến 5 °C), độ ẩm (85 đến 95 %), áp suất (980 đến 1040 hPa) chênh nhau quá lớn để chung một trục tung. Vẽ `nguong` thành đường ngang trên biểu đồ tương ứng.
- **Cập nhật tức thời:** mỗi tin WebSocket `telemetry.created` được nối vào cuối `ban_ghi` của đúng `ma_thiet_bi`; bỏ qua điểm đã có cùng `thoi_gian_ghi` (một điểm có thể đến bằng cả REST lẫn WebSocket trong lúc vừa mở trang); bỏ các điểm cũ hơn 24 giờ ở đầu danh sách.
- **Mất kết nối WebSocket:** kết nối lại rồi gọi lại `/readings` để lấp khoảng bị lỡ.
- **Cảm biến không có dữ liệu trong 24 giờ** (`ban_ghi` rỗng): hiện "Không có dữ liệu trong 24 giờ" kèm trạng thái lấy từ `/devices`.
- **Thời gian:** mọi giá trị là UTC dạng `...+00:00`; đổi sang giờ Việt Nam khi hiển thị, ví dụ `new Date(s).toLocaleString("vi-VN", { timeZone: "Asia/Ho_Chi_Minh" })`.
- **Cảm biến hay thiết bị điều khiển:** `don_vi_do` khác `null` là cảm biến; `null` là thiết bị điều khiển (quạt, máy nén).

## Thu nhận dữ liệu từ Adafruit IO

`iot_gateway.py` chạy theo thứ tự sau mỗi lần kết nối (tự kết nối lại sau 5 giây nếu lỗi):

1. Đọc danh sách cảm biến từ CSDL, **đăng ký** topic MQTT `{AIO_USERNAME}/feeds/{feed_key}/json` cho từng feed.
2. **Đọc bù** qua REST từng feed, từ thời điểm mới nhất đã có trong CSDL. Đăng ký trước rồi mới đọc bù để không lỡ tin trong khoảng giữa.
3. **Nhận tức thời** qua MQTT.

Quy tắc dữ liệu:

- **Định dạng khác nhau giữa hai đường.** REST trả danh sách điểm dữ liệu (`value`, `created_at` ở cấp ngoài). Topic MQTT `/json` trả **thông tin cả feed**, điểm dữ liệu nằm trong trường `data`. `created_at` ở cấp ngoài của tin MQTT là **ngày tạo feed**, không dùng.
- **`thoi_gian_ghi` = `created_at` của Adafruit, giờ UTC, cắt về đơn vị giây.** MQTT gửi kèm phần nghìn giây còn REST thì không; cắt về giây để cùng một điểm đo nhận qua hai đường có cùng thời điểm.
- **Chống trùng:** `UNIQUE(ma_thiet_bi, thoi_gian_ghi)` (migration V4) kết hợp `INSERT IGNORE`.
- **Giao dịch:** ghi trong `async with SessionLocal() as session, session.begin():`. Thiếu `session.begin()` thì dữ liệu bị hủy khi đóng phiên dù `rowcount = 1`.
- Tin hoặc điểm dữ liệu không hợp lệ (không phải số, thiếu trường) chỉ bị bỏ qua và ghi log, không làm ngắt kết nối. Lỗi CSDL (ví dụ vi phạm ràng buộc) thì **có** làm ngắt và kết nối lại.
- **Lưu trữ:** Adafruit IO (gói Free) chỉ giữ mỗi điểm 30 ngày; dữ liệu lâu dài nằm trong MySQL. Backend phải chạy ít nhất một lần trong 30 ngày kể từ khi dữ liệu được gửi để đọc bù kịp.

Log khi chạy bình thường:

| Log | Ý nghĩa |
|---|---|
| `Đã kết nối Adafruit IO, đang nghe N feed: ...` | Kết nối MQTT thành công |
| `Đọc bù a1-nhiet-do: lưu N điểm mới.` | Kết quả đọc bù của một feed |
| `Không đọc bù được feed a2-nhiet-do: ... 404 ...` | Feed có trong CSDL nhưng chưa tạo trên Adafruit IO (bình thường với dữ liệu mẫu) |
| `Đọc bù xong, bắt đầu nhận dữ liệu tức thời.` | Bắt đầu nhận tin MQTT |
| `Nhận a1-nhiet-do = -19.6 (...)` | Một điểm mới nhận qua MQTT đã được lưu |
| `Bỏ qua dữ liệu không hợp lệ từ ...` | Điểm dữ liệu lỗi bị bỏ qua |
| `Lỗi kết nối Adafruit IO (...), thử kết nối lại sau 5s...` | Lỗi bất kỳ trong vòng lặp; xem tên loại lỗi trong ngoặc |

Gửi dữ liệu thử: file `firmware/adafruit.http` (extension **REST Client**, đọc `AIO_USERNAME`/`AIO_KEY` từ `firmware/.env`) hoặc nút **Add Data** trên trang feed của io.adafruit.com. Hạn chế gửi dữ liệu thử lên feed thật: mọi điểm đều được lưu vĩnh viễn vào MySQL và hiện trên biểu đồ.

## Dữ liệu thời gian thực (WebSocket)

```
ws://<host>/api/ws/storage-rooms/{room_id}?user_id=<ma_nguoi_dung>
```

- Bị từ chối khi người dùng không tồn tại, bị khóa, thiếu `user_id`, hoặc phòng ngoài phạm vi. Backend từ chối trước khi bắt tay xong, nên trình duyệt báo mã đóng **1006** và log uvicorn ghi `403 [rejected]`.
- Chỉ nhận dữ liệu của các thiết bị **thuộc phòng đó tại lúc kết nối**. Thiết bị mới thêm vào phòng cần kết nối lại (sẽ cải thiện ở nhiệm vụ 14.2).
- Hiện chỉ gửi sự kiện `telemetry.created` (mục "Sự kiện nội bộ").
- Mỗi tin có dạng (thời gian cùng định dạng với REST):

  ```json
  {"event": "telemetry.created",
   "data": {"ma_thiet_bi": 1, "feed_key": "a1-nhiet-do",
            "gia_tri_thong_so": -19.6, "thoi_gian_ghi": "2026-11-24T19:07:11+00:00"}}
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

## Migration liên quan đến backend

Toàn bộ migration nằm ở `database/migration/` (xem README gốc). Các migration backend phụ thuộc trực tiếp:

| Migration | Nội dung | Dùng ở |
|---|---|---|
| V4 | `UNIQUE(ma_thiet_bi, thoi_gian_ghi)` trên `BangGhiDuLieu` | Chống trùng trong `telemetry.py` |
| V5 | Rule `CANH_BAO_MAT_KET_NOI` (ngưỡng mất kết nối, đơn vị giây) | `device_monitor.py` |
| V6 | Nới CHECK `NhatKiCanhBao_chk_DaXuLy_NguoiXuLy`: cảnh báo không có rule được đóng mà không có người xử lý | `telemetry.py` tự đóng cảnh báo mất kết nối |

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

Thiết bị thật đang dùng feed `a1-nhiet-do` (thiết bị 1), `a1-do-am` (2), `a1-ap-suat` (11). Các feed `a2-*`, `a3-*`, `b1-*` chỉ có trong dữ liệu mẫu.

## Hạn chế hiện tại

- **`device_monitor` xét cả thiết bị điều khiển.** Thiết bị điều khiển không gửi dữ liệu đo, nên nếu có `thoi_gian_hoat_dong_lan_cuoi` (ví dụ trong dữ liệu mẫu) sẽ bị chuyển `MAT_KET_NOI` sau khi quá ngưỡng và không tự về `HOAT_DONG`, vì chưa đọc feed `trang-thai` (nhiệm vụ 14.3). Sẽ sửa cùng nhiệm vụ 14.x: chỉ xét cảm biến cho tới khi có 14.3.
- **Thiết bị chưa từng gửi dữ liệu** (`thoi_gian_hoat_dong_lan_cuoi = NULL`) không bị `device_monitor` xét.
- **Sự kiện `device.status_changed`, `message.created`, `message.confirmed` chưa đến trình duyệt**, vì chưa có WebSocket theo người dùng; frontend phải hỏi lại định kỳ.
- **Danh sách thiết bị của WebSocket** chỉ lấy lúc kết nối (nhiệm vụ 14.2).
- **Tài khoản mới chưa gán phòng** không hiện với chủ doanh nghiệp và không nhắn tin được cho tới khi được gán phòng.
- **Xác thực tạm thời** qua `X-User-Id`/`?user_id=` (nhiệm vụ 6, 6.1).

## Việc tiếp theo

- Nhiệm vụ 14: đăng ký thiết bị mới với trạng thái ban đầu `MAT_KET_NOI`; `device_monitor` chỉ xét cảm biến tới khi có 14.3; gom việc cập nhật trạng thái thiết bị về một hàm dùng chung.
- Nhiệm vụ 14.1–14.3: nghe feed thiết bị mới không cần khởi động lại, cập nhật danh sách thiết bị cho WebSocket, đọc feed `trang-thai`.
- WebSocket: gửi đúng tên sự kiện, nghe `device.status_changed`; thêm kênh theo người dùng cho `message.created` và `message.confirmed`.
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
| Log lặp lại `Lỗi kết nối Adafruit IO (OperationalError...)` kèm `3819` / `Check constraint ... is violated` | CSDL chưa migrate V6; đóng cảnh báo mất kết nối bị từ chối | `docker compose run --rm flyway migrate`, kiểm tra `flyway info` có V6 `Success` |
| `GET /api/users/me` trả 422 | Router `users` gắn trước `auth` trong `main.py` | Gắn router `auth` trước `users` |
| Chủ doanh nghiệp không thấy tài khoản vừa tạo trong `GET /api/users` | Tài khoản chưa được gán phòng nên chưa là cấp dưới | Gán phòng (`ds_ma_phong_kho` cho nhân viên, `ma_nguoi_quan_ly` của phòng cho quản lý) |
| Gửi tin nhắn trả 404 `Recipient not found` dù người nhận tồn tại | Người nhận khác tổ chức hoặc chưa có phòng nào | Kiểm tra `GET /api/messages/contacts` của người gửi |
| Frontend nhận 404 ở `/storage-rooms/...` | Thiếu `/api` trong `VITE_API_BASE_URL` | Sửa `.env.local`, khởi động lại `npm run dev` |
| Frontend nhận 422 | Thiếu header `X-User-Id` | Kiểm tra `VITE_DEV_USER_ID` |
| Trình duyệt báo lỗi CORS | Mở frontend bằng địa chỉ không có trong `CORS_ORIGINS` | Mở `http://localhost:5173` hoặc thêm địa chỉ vào `CORS_ORIGINS` |
| Dashboard phòng không có bản ghi dù CSDL có | Dashboard chỉ lấy 24 giờ gần nhất; dữ liệu thử cũ hơn | Gửi dữ liệu mới, hoặc xem trang chi tiết thiết bị với khoảng thời gian dài hơn |
| Workbench không thấy bản ghi mới nhất | Câu `SELECT *` không có `ORDER BY` bị cắt ở "Limit to 1000 rows"; giờ trong CSDL là UTC | Dùng `ORDER BY thoi_gian_ghi DESC` và `CONVERT_TZ(thoi_gian_ghi, '+00:00', '+07:00')` |
| Thiếu một đoạn bản ghi trong CSDL | Adafruit trả `429` (vượt 30 điểm/phút trên cả tài khoản) hoặc nguồn gửi bị gián đoạn | Kiểm tra trang feed trên io.adafruit.com; nếu Adafruit có điểm mà CSDL không có, xem log đọc bù của backend |
