# Backend – Hệ thống kho lạnh IoT (DADN261)

Backend viết bằng **FastAPI** (Python 3.12), đọc và ghi dữ liệu trên MySQL. Cấu trúc bảng do **Flyway** quản lý (thư mục `database/` ở gốc repo); backend không tạo hay sửa bảng.

## Đã hoàn thiện

| Nhiệm vụ | Nội dung | File |
|---|---|---|
| 6 | Đăng nhập JWT: kiểm tra mật khẩu bcrypt, chặn tài khoản bị khóa, token có hạn; vai trò và quyền đọc lại từ CSDL ở mỗi yêu cầu | `auth.py`, `auth_security.py` |
| 6.1 | WebSocket xác thực bằng `?token=<JWT>` | `realtime.py`, `auth.py` |
| 8 | Thu nhận dữ liệu cảm biến từ Adafruit IO: MQTT tức thời, REST đọc bù, chống trùng, cập nhật lần hoạt động cuối | `iot_gateway.py`, `telemetry.py` |
| 9 | Đẩy dữ liệu mới lên web qua WebSocket theo từng phòng, kiểm tra phạm vi truy cập; 8 ca kiểm thử tay đều đạt | `event_bus.py`, `realtime.py` |
| 10 | Điều khiển quạt, máy nén: một đường gửi lệnh dùng chung, chờ bo mạch xác nhận trên `phan-hoi`, ghi nhật kí thao tác; nhân viên vận hành, quản lý kho phải đang trong ca; giá trị điều khiển hiện tại theo phản hồi | `command_service.py`, `device_control.py`, `iot_gateway.py`, migration V7 |
| 12 | Phạm vi phòng theo vai trò, phạm vi nhắn tin theo tổ chức | `auth.py`, `messages.py` |
| 13 | Quản lý cấu trúc kho: nhà kho và phòng kho (danh sách, chi tiết, tạo, sửa, xóa; chặn xóa khi còn thiết bị hoặc nhân viên) | `warehouses.py`, `storage_rooms.py` |
| 14 | Quản lý thiết bị: loại thiết bị, đăng ký, cập nhật (chuyển phòng, thay bo mạch), ngừng sử dụng, dùng lại. **Bổ sung:** `dia_chi_mac` bắt buộc khi đăng ký (thiết bị nào cũng nhận tín hiệu sống từ `trang-thai` của bo mạch); sửa đường dẫn `DELETE`, `PATCH .../activate` và tên sự kiện `device.activated` | `device_management.py` |
| 14.1 | Tự tạo feed trên Adafruit IO khi đăng ký thiết bị (báo lỗi khi vượt hạn mức); nghe hoặc bỏ nghe feed theo sự kiện, không cần khởi động lại | `iot_gateway.py`, `device_management.py` |
| 14.2 | WebSocket cập nhật danh sách thiết bị của phòng theo sự kiện; gửi thêm `device.status_changed` và `device.*` | `realtime.py` |
| 14.3 | Đọc feed `trang-thai` (pin, thời gian hoạt động theo MAC bo mạch); hàm cập nhật trạng thái dùng chung, chỉ cho thiết bị "sống lại" khi tín hiệu đủ mới; `device_monitor` xét cả thiết bị điều khiển | `device_status.py`, `iot_gateway.py`, `telemetry.py`, `device_monitor.py` |
| 15 | Quản lý người dùng và vai trò: danh sách cấp dưới, tạo tài khoản, sửa, khóa/mở khóa, đặt lại mật khẩu | `users.py` |
| 17 | Phát hiện mất tín hiệu: dùng lại 17.1 và 14.3 (không thêm bộ quét thứ hai), ngưỡng lấy từ rule trong CSDL, dùng chung cho cảm biến và thiết bị điều khiển (thiết bị điều khiển sống theo `trang-thai` của bo mạch, nhờ MAC bắt buộc); ghi và **thông báo** cảnh báo qua một hàm dùng chung (`alert.created`, `alert.resolved` lên WebSocket) | `alert_service.py`, `device_monitor.py`, `device_status.py` |
| 18 | Quản lý và xử lý cảnh báo: danh sách (lọc theo trạng thái, phòng, thiết bị, loại, người xử lý, thời gian), chi tiết kèm lệnh liên quan (UC08-A2), leo thang, xử lý (bắt buộc ghi chú, phải đang trong ca), **tự leo thang** sau `ALERT_ESCALATE_MINUTES` phút và **thông báo trong ứng dụng** cho mọi người xem được phòng, kể cả quản lý, chủ doanh nghiệp không mở trang phòng, qua WebSocket theo người dùng (UC08-A3); nội dung cảnh báo dựng lại từ mẫu, mọi sự kiện `alert.*` cùng dạng JSON với API | `alerts.py`, `alert_service.py`, `device_monitor.py`, `notifications.py` |
| 20 | Tra cứu nhật kí: nhật kí thao tác (lọc theo phòng, thiết bị, người thực hiện, tác nhân, loại thao tác, kết quả, thời gian); nhật kí cảnh báo là `GET /api/alerts`; nhật kí chấm công là `GET /api/attendance`. **Bổ sung:** theo dõi đủ ba loại nhật kí đang lưu trong CSDL | `audit_logs.py`, `alerts.py`, `attendance.py` |
| 11 | Rule cảnh báo: API cấu hình (mẫu chuẩn chỉ đọc, gắn nhiều thiết bị, kiểm tra đúng loại thiết bị, nhắc cấu hình); rule engine đánh giá khi có số đo, pin mới: cảnh báo loại 1, 2, 5 khi giá trị vừa vượt ngưỡng, bật/tắt quạt, máy nén cùng phòng khi giá trị điều khiển khác giá trị cần đặt | `rule_engine.py`, `rules.py`, migration V8, V9 |
| 16 | Lịch tự động: API cấu hình (giờ Việt Nam, ngày trong tuần, lịch qua đêm, chặn trùng khung giờ trên một thiết bị); bộ chạy mỗi phút, thao tác lúc bắt đầu và lúc kết thúc, `KHOI_PHUC` giá trị cũ, đọc bù mốc bị lỡ khi khởi động; mốc không cần gửi lệnh ghi `BO_QUA` kèm lý do | `schedule_engine.py`, `schedules.py`, migration V8, V9, V10 |
| – | Hiệu chuẩn trước nhiệm vụ 11, 16: ngưỡng cảnh báo lưu trong cảnh báo (`nguong_canh_bao`), mỗi (thiết bị, rule, loại cảnh báo) một cảnh báo mở, sửa WebSocket phòng không nhận `alert.*`, `device.*` | `alert_service.py`, `realtime.py`, `storage_rooms.py`, `devices.py`, `device_monitor.py` |
| 17.1 | Tự chuyển thiết bị sang `MAT_KET_NOI` và tạo cảnh báo khi quá ngưỡng không gửi dữ liệu; tự đóng cảnh báo khi thiết bị gửi lại | `device_monitor.py`, `telemetry.py`, migration V5, V6 |
| 19 | API danh sách phòng, dashboard phòng 24 giờ, danh sách thiết bị, chi tiết thiết bị, lịch sử bản ghi có lọc thời gian | `storage_rooms.py`, `devices.py` |
| 22 | Chấm công: nhận ca, giao ca (xác thực lại mật khẩu), tối đa một ca mở, lịch sử ca của mình và cấp dưới; ca đang mở mở khóa chức năng điều khiển cho nhân viên vận hành, quản lý kho | `attendance.py`, `auth.py` |
| 21 | Tin nhắn nội bộ: gửi (có thể đính kèm cảnh báo), hộp thư đến/đã gửi, đánh dấu đã nhận, xác nhận; tin mới và xác nhận được đẩy tức thời qua kênh thông báo (từ nhiệm vụ 18) | `messages.py`, `notifications.py` |
| – | Tạo tài khoản chủ doanh nghiệp đầu tiên bằng dòng lệnh | `create_owner.py` |
| – | Frontend (repo `fresh-food-storage-frontend`) đã nối các API phòng, thiết bị và WebSocket | – |

Chưa có:

- Báo cáo (nhiệm vụ 23).
- Bật LED, còi tại chỗ qua feed `canh-bao` khi rule phát cảnh báo.

Xem thêm mục "Hạn chế hiện tại" và "Việc tiếp theo". Hướng dẫn riêng cho người làm firmware: `Firmware-guideline.md`; cho người làm frontend: `Frontend-guideline.md` (cả hai ở gốc repo).

## Cấu trúc

```
backend/
├── app/
│   ├── __init__.py
│   ├── main.py            # tạo ứng dụng, CORS, gắn router, khởi động/dừng iot_gateway, device_monitor, schedule_runner, endpoint sức khỏe
│   ├── configuration.py   # đọc cấu hình từ .env
│   ├── database.py        # kết nối MySQL, cấp phiên CSDL cho mỗi request
│   ├── auth.py            # đăng nhập, người dùng hiện tại (JWT), phạm vi phòng kho theo vai trò, GET /api/users/me
│   ├── auth_security.py   # băm mật khẩu bcrypt, tạo và giải mã JWT
│   ├── storage_rooms.py   # phòng kho: danh sách, dashboard 24 giờ, chi tiết, tạo, sửa, xóa
│   ├── devices.py         # danh sách thiết bị theo phòng, chi tiết thiết bị, bản ghi của thiết bị
│   ├── device_management.py # loại thiết bị, đăng ký, cập nhật, ngừng sử dụng, dùng lại thiết bị
│   ├── device_control.py  # API gửi lệnh điều khiển (kiểm tra phạm vi, ca làm việc)
│   ├── command_service.py # đường gửi lệnh duy nhất cho người dùng, lịch, rule; ghi nhật kí thao tác
│   ├── alert_service.py   # ghi, đọc, đóng, leo thang cảnh báo; sinh nội dung từ mẫu; phát alert.*
│   ├── alerts.py          # API cảnh báo: danh sách (nhật kí cảnh báo), chi tiết, leo thang, xử lý
│   ├── audit_logs.py      # API nhật kí thao tác
│   ├── rule_engine.py     # bảng mã xử lý của rule, đánh giá rule khi có số đo, pin mới (nhiệm vụ 11)
│   ├── rules.py           # API cấu hình rule, gắn rule cho thiết bị
│   ├── schedule_engine.py # bảng mã xử lý của lịch, tính khung giờ theo giờ Việt Nam, bộ chạy lịch mỗi phút (nhiệm vụ 16)
│   ├── schedules.py       # API cấu hình lịch tự động, gắn lịch cho thiết bị
│   ├── attendance.py      # chấm công: nhận ca, giao ca, lịch sử ca
│   ├── users.py           # vai trò, người dùng cấp dưới, tạo/sửa/khóa tài khoản, đặt lại mật khẩu
│   ├── warehouses.py      # nhà kho: danh sách, chi tiết, tạo, sửa, xóa
│   ├── messages.py        # tin nhắn nội bộ, danh sách liên hệ, đính kèm cảnh báo
│   ├── event_bus.py       # EventBus nội bộ (mẫu Observer)
│   ├── telemetry.py       # lưu dữ liệu cảm biến, chống trùng, phát sự kiện
│   ├── device_status.py   # cập nhật trạng thái thiết bị dùng chung; xử lý tin feed trang-thai
│   ├── iot_gateway.py     # kết nối Adafruit IO: MQTT tức thời + REST đọc bù, tạo feed, nghe feed theo sự kiện, gửi lệnh, đọc phan-hoi
│   ├── device_monitor.py  # tác vụ định kỳ 60 giây: phát hiện thiết bị mất kết nối (17, 17.1), tự leo thang cảnh báo (18)
│   ├── realtime.py        # WebSocket đẩy dữ liệu mới lên dashboard theo từng phòng
│   ├── notifications.py   # WebSocket theo người dùng: cảnh báo, tin nhắn tới đúng người, ở mọi trang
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

ĐIỀU KHIỂN (người dùng, rule, lịch)
  Trình duyệt ─REST─► device_control (phạm vi, ca làm việc) ─► command_service ─► iot_gateway ─MQTT─► feed thiết bị ─► bo mạch
  rule_engine (tác vụ nền) ─┤
  schedule_engine (mỗi phút) ─┘
  bo mạch ─► feed phan-hoi ─► iot_gateway ─► trả kết quả cho command_service ─► NhatKiThaoTac ─► event_bus ("device.command_executed")
                                     └─► BangGhiDuLieu (giá trị 1/0 đã xác nhận) ─► event_bus ("device.state_changed")

KIỂM TRA MẤT KẾT NỐI, TỰ LEO THANG (mỗi 60 giây)
  device_monitor ─► ThietBiIot (MAT_KET_NOI) + alert_service ─► NhatKiCanhBao (loại 3) ─► event_bus ("device.status_changed", "alert.created")
                 └─► alert_service: CHUA_XU_LY quá ALERT_ESCALATE_MINUTES ─► DA_LEO_THANG ─► event_bus ("alert.escalated")

RULE (mỗi điểm đo, mỗi lần pin đổi)
  event_bus ("telemetry.created", "device.battery_changed") ─► rule_engine ─► alert_service (loại 1, 2, 5) ─► event_bus ("alert.created")
                                                                         └─► command_service (rule_id) ─► quạt, máy nén cùng phòng

LỊCH TỰ ĐỘNG (mỗi phút, giờ Việt Nam)
  schedule_engine ─► command_service (schedule_id) ─► NhatKiThaoTac; mốc không cần gửi lệnh ─► NhatKiThaoTac (BO_QUA, ghi_chu)

XỬ LÝ CẢNH BÁO (người dùng)
  Trình duyệt ─REST─► alerts (phạm vi, quyền, ca làm việc) ─► NhatKiCanhBao ─► event_bus ("alert.escalated", "alert.resolved")

THÔNG BÁO (mọi sự kiện alert.*, message.*)
  event_bus ─► realtime ─WebSocket phòng─► trình duyệt đang mở trang phòng
           └─► notifications (tính người nhận từ CSDL) ─WebSocket theo người dùng─► mọi trình duyệt của người đó

ĐỌC (khi người dùng mở màn hình)
  Trình duyệt ─REST (Bearer token)─► storage_rooms / devices / device_management / users / warehouses / messages / alerts / audit_logs / attendance / rules / schedules ─► MySQL
```

CSDL là nguồn dữ liệu chuẩn: REST trả "toàn bộ đến hiện tại", WebSocket bổ sung "phần mới từ giờ trở đi". WebSocket không ghi gì vào CSDL.

## Cài đặt và chạy

Yêu cầu: MySQL trong Docker đang chạy và đã migrate đến **V10** (`docker compose run --rm flyway migrate`, kiểm tra bằng `flyway info`). Chạy các lệnh dưới đây trong thư mục `backend/`:

```powershell
py -3.12 -m venv venv
venv\Scripts\Activate.ps1
pip install -r requirements-dev.txt
copy .env.example .env          # rồi điền DB_PASSWORD, AIO_USERNAME, AIO_KEY, JWT_SECRET_KEY
uvicorn app.main:app --reload
```

Những lần sau chỉ cần: mở terminal ở thư mục `backend/`, chạy `.\venv\Scripts\activate` (đầu dòng lệnh có `(venv)`), rồi `uvicorn app.main:app --reload`. Lệnh `uvicorn` chỉ có trong venv, nên chạy ở thư mục khác hoặc chưa kích hoạt venv sẽ báo `uvicorn is not recognized`.

Sau khi pull các module giai đoạn 2, chạy lại `pip install -r requirements-dev.txt` để cài thêm `APScheduler` (cho `device_monitor.py`), `bcrypt` (băm mật khẩu), `PyJWT` (token đăng nhập) và `httpx`.

`JWT_SECRET_KEY` bắt buộc, tối thiểu 32 ký tự; thiếu thì backend dừng ngay khi khởi động. Tạo khóa: `python -c "import secrets; print(secrets.token_urlsafe(48))"`. Mỗi máy dùng khóa riêng, không chia sẻ, không chụp màn hình.

Thứ tự khi chạy cùng frontend: MySQL (`docker compose up -d mysql` ở gốc repo) → backend → frontend (`npm run dev` trong repo frontend).

- Tài liệu API tự sinh: http://127.0.0.1:8000/docs (không hiển thị WebSocket).
- Kiểm tra code: `ruff check app --fix` và `ruff format app`.
- Chỉ chạy **một worker** (không dùng `--workers`); nhiều worker sẽ nhận trùng tin MQTT, chạy trùng `device_monitor` và gửi trùng lệnh của lịch tự động.
- Tắt backend trước khi chạy migration làm đổi bảng mà backend đang ghi (ví dụ `NhatKiThaoTac`), để backend không ghi dữ liệu theo cấu trúc mới vào giữa hai lệnh `ALTER` (mục "Xử lý sự cố").
- Python **3.12 trở lên** (`dev_server.py` cần `asyncio.run(..., loop_factory=...)`).

### Tạo tài khoản chủ doanh nghiệp đầu tiên

API `POST /api/users` chỉ cho chủ doanh nghiệp tạo quản lý kho và nhân viên, nên tài khoản chủ doanh nghiệp đầu tiên của một bản triển khai mới được tạo bằng dòng lệnh. Trong thư mục `backend/`, đã kích hoạt venv:

```powershell
python -m app.create_owner
```

Chương trình hỏi họ tên, thông tin đăng nhập, mật khẩu (nhập hai lần, tối thiểu 6 ký tự, không hiện khi gõ). Mật khẩu được lưu dạng băm bcrypt, và chương trình báo lỗi nếu thông tin đăng nhập đã tồn tại. Lệnh này chỉ chạy được trên máy có `backend/.env` trỏ tới CSDL, không có endpoint tương ứng. Dữ liệu mẫu đã có sẵn hai chủ doanh nghiệp (`chu.an`, `chu.binh`, mật khẩu `Kho@12345`), nên khi phát triển không cần chạy lệnh này.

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
| `JWT_SECRET_KEY` | – (bắt buộc) | Khóa ký token đăng nhập (**bí mật**), tối thiểu 32 ký tự |
| `JWT_ALGORITHM` | `HS256` | Thuật toán ký token |
| `JWT_EXPIRE_MINUTES` | `480` | Thời hạn token (phút), khoảng một ca làm việc |
| `AUTH_VIA_HEADER` | `false` | `true`: chấp nhận thêm `X-User-Id` và `?user_id=` (chỉ khi phát triển, trong lúc frontend chuyển sang đăng nhập) |
| `AIO_USERNAME` | – | Tên tài khoản Adafruit IO. Thiếu thì backend bỏ qua phần thu nhận dữ liệu |
| `AIO_KEY` | – | Khóa Adafruit IO (**bí mật**, chỉ backend và firmware giữ) |
| `AIO_MQTT_HOST` | `io.adafruit.com` | Máy chủ MQTT |
| `AIO_MQTT_PORT` | `8883` | Cổng MQTT có mã hóa TLS |
| `AIO_FEED_CANH_BAO` | `canh-bao` | Feed bật/tắt LED và còi tại chỗ |
| `AIO_FEED_PHAN_HOI` | `phan-hoi` | Feed bo mạch xác nhận lệnh (nhiệm vụ 10) |
| `AIO_FEED_TRANG_THAI` | `trang-thai` | Feed trạng thái bo mạch (nhiệm vụ 14.3) |
| `AIO_FEED_LIMIT` | `10` | Số feed tối đa của tài khoản Adafruit IO (gói Free: 10); dùng khi tự tạo feed |
| `COMMAND_TIMEOUT_SECONDS` | `30` | Thời gian chờ bo mạch xác nhận lệnh trên `phan-hoi` (UC08-E2). Firmware hứa trả lời trong 2 giây; có thể đặt `5` trong `backend/.env` khi đã có bo mạch thật |
| `ALERT_ESCALATE_MINUTES` | `15` | Cảnh báo `CHUA_XU_LY` quá số phút này tự chuyển `DA_LEO_THANG` (UC08-A3); `0` là tắt. Khi kiểm thử có thể đặt `1` |

Ngưỡng thời gian mất kết nối không nằm trong `.env`, mà lấy từ CSDL (rule có `nguon_du_lieu = 'MAT_KET_NOI'`, xem mục "Trạng thái thiết bị và cảnh báo mất kết nối").

`backend/.env` là file duy nhất backend đọc (chạy lệnh trong `backend/`). File `.env` ở gốc repo dành cho Docker Compose (các biến `MYSQL_*`); hai file cần giữ cả hai.

## Các file trong `app/`

- **`configuration.py`**: lớp `Configuration` (pydantic-settings) đọc `.env`. Biến `config` dùng chung cho các file khác.
- **`database.py`**:
  - `engine` giữ pool kết nối; `pool_pre_ping` giúp tự kết nối lại khi MySQL khởi động lại.
  - `SessionLocal` tạo phiên. Endpoint dùng `get_session()` qua `Depends`; tác vụ nền (không có request) tự mở phiên bằng `SessionLocal()`.
- **`auth_security.py`**: `hash_password()`, `verify_password()` (bcrypt; chuỗi băm hỏng hoặc mật khẩu quá 72 byte trả `False`), `create_access_token()`, `decode_user_id()` (token sai chữ ký, hết hạn, thiếu trường trả `None`).
- **`auth.py`**:
  - Hằng số vai trò `OWNER = 1` (chủ doanh nghiệp), `MANAGER = 2` (quản lý kho), `OPERATOR = 3` (nhân viên vận hành); `ROLE_PERMISSIONS`: danh sách quyền của từng vai trò, vai trò cao gồm mọi quyền của vai trò thấp. `alerts.py` kiểm tra quyền `alert:manage` khi xử lý cảnh báo.
  - Endpoint `POST /api/auth/login`.
  - `resolve_user_id(token, dev_user_id)`: mã người dùng từ JWT; `X-User-Id` / `?user_id=` chỉ được nhận khi `AUTH_VIA_HEADER=true`.
  - `load_user(session, user_id)`: đọc vai trò từ CSDL; 401 nếu không tồn tại, 403 nếu bị khóa. Dùng chung cho REST và WebSocket.
  - `get_current_user()`: dependency cho REST, đọc header `Authorization: Bearer`.
  - `get_room_ids()`: các phòng kho người dùng được truy cập. Chủ doanh nghiệp thấy mọi phòng trong kho mình sở hữu; quản lý kho thấy các phòng mình phụ trách (`PhongKho.ma_nguoi_quan_ly`); nhân viên thấy các phòng được phân công (`NhanVienLamViec`).
  - `has_open_shift()`, `can_control_devices()`: người có chấm công (nhân viên vận hành, quản lý kho) chỉ điều khiển thiết bị và xử lý cảnh báo được khi có ca đang mở; chủ doanh nghiệp không chấm công nên luôn được. Dùng ở `device_control`, `alerts` và `/users/me`.
  - Endpoint `GET /api/users/me` (kèm `duoc_dieu_khien`).
- **`storage_rooms.py`**:
  - Endpoint danh sách phòng và dashboard phòng (nhiệm vụ 19).
  - Endpoint chi tiết, tạo, sửa, xóa phòng kho (nhiệm vụ 13, mục "Phòng kho"); `_validate_manager()` kiểm tra người phụ trách là quản lý kho đang hoạt động.
  - `to_json_row()` chuyển dòng kết quả thành `dict` và gắn múi giờ UTC cho giá trị ngày giờ (dùng chung cho `devices.py`, `messages.py`).
  - Hằng số `DASHBOARD_HOURS = 24` (khung thời gian của dashboard). Ngưỡng vẽ trên biểu đồ lấy từ các rule `nguon_du_lieu = 'SO_DO'` gắn với cảm biến.
- **`devices.py`**:
  - `get_device()`: hàm tiện ích lấy một thiết bị trong phạm vi người dùng, không có hoặc ngoài phạm vi thì trả 404.
  - `to_db_time()`: đổi thời điểm người dùng gửi lên về giờ UTC không kèm múi giờ (dạng CSDL lưu).
  - Endpoint danh sách thiết bị theo phòng, chi tiết thiết bị, bản ghi của thiết bị.
- **`device_control.py`**: endpoint `POST /api/devices/{device_id}/commands`. Kiểm tra phạm vi (`get_device`), kiểm tra ca làm việc (nhân viên vận hành, quản lý kho), rồi gọi `command_service`.
- **`command_service.py`**: `execute_command(session, device_id, value, user_id= | schedule_id= | rule_id=, original_value=None)`, đúng một tác nhân. Kiểm tra thiết bị (cảm biến 422, không `HOAT_DONG` 409), gửi qua `iot_gateway.send_command()`, ghi `NhatKiThaoTac` **chỉ khi lệnh đã được gửi**, tạo cảnh báo loại 4 khi hết thời gian chờ, phát `device.command_executed`. Lỗi trả về dạng `CommandError(status_code, detail)`. Lịch (16) và rule (11) gọi cùng hàm này. `original_value`: giá trị điều khiển ngay trước lệnh, lịch truyền vào để `KHOI_PHUC` đặt lại đúng; để `None` thì trigger V7 điền giá trị của lệnh thành công gần nhất.
- **`attendance.py`**: endpoint chấm công (mục "Chấm công"). `_check_password()` xác thực lại mật khẩu; lỗi trigger "chưa được phân công" (MySQL 1644) đổi thành 403.
- **`alert_service.py`** (dùng chung cho 11, 17, 18):
  - `ALERT_SELECT`, `alert_json()`, `load_alerts()`: đọc cảnh báo kèm tên thiết bị, phòng, rule, người xử lý; dựng `noi_dung` từ mẫu `PhanLoaiCanhBao.thong_tin_mo_ta` (CSDL không lưu nội dung). Loại 4 lấy tên thao tác từ lệnh `HET_THOI_GIAN` gần nhất của thiết bị, nên phải ghi nhật kí lệnh **trước** khi tạo cảnh báo.
  - `create_alert(..., rule_id=, value=, threshold=)`: ghi `NhatKiCanhBao` kèm ngưỡng lúc phát (`nguong_canh_bao`, V8); không tạo trùng cảnh báo cùng thiết bị, cùng rule, cùng loại đang mở.
  - `close_system_alerts()`: đóng cảnh báo không có rule; `escalate_overdue_alerts()`: tự leo thang (UC08-A3).
  - `notify_alerts(created=, resolved=, escalated=)`: phát `alert.created`, `alert.resolved`, `alert.escalated` **sau khi commit**.
- **`alerts.py`**: endpoint cảnh báo (mục "Cảnh báo"). `_get_alert_in_scope()` trả 404 cho cảnh báo ngoài phạm vi; leo thang, xử lý khóa dòng (`FOR UPDATE`) để hai người bấm cùng lúc không ghi đè nhau.
- **`audit_logs.py`**: endpoint nhật kí thao tác (mục "Nhật kí"). `OPERATION_SELECT`, `operation_json()` dùng chung với chi tiết cảnh báo; `check_room_and_device()`, `check_user_in_scope()` kiểm tra bộ lọc phòng, thiết bị, người (ngoài phạm vi 404); `to_utc()` đổi thời gian lọc về UTC.
- **`device_management.py`**: endpoint quản lý thiết bị (mục "Quản lý thiết bị"). Gọi `iot_gateway.ensure_feed()` trước khi ghi CSDL.
  - `normalize_mac()`: đưa MAC về dạng `AA:BB:CC:DD:EE:FF` để nhiệm vụ 14.3 so khớp với feed `trang-thai`.
  - `initial_status()`: trạng thái khi đăng ký hoặc dùng lại thiết bị (luôn `MAT_KET_NOI` cho tới tín hiệu đầu tiên).
  - `_publish_device_event()`: phát `device.created`, `device.updated`, `device.deactivated`, `device.activated`.
- **`users.py`**:
  - Dùng `hash_password()` của `auth_security.py` (cùng với `create_owner.py`).
  - `_get_subordinate_ids()`: cấp dưới của người gọi, xác định qua phân công phòng. Chủ doanh nghiệp: quản lý và nhân viên của các phòng trong kho mình sở hữu. Quản lý kho: nhân viên của các phòng mình phụ trách. Nhân viên: không có.
  - Endpoint vai trò và người dùng (mục "Người dùng và vai trò").
- **`warehouses.py`**: endpoint nhà kho (mục "Nhà kho"). Phạm vi nhà kho suy ra từ phòng: chủ doanh nghiệp thấy kho mình sở hữu, quản lý và nhân viên thấy kho có phòng mình phụ trách hoặc được phân công.
- **`messages.py`**:
  - `get_contact_ids()`: người cùng tổ chức với người gọi (mục "Tin nhắn nội bộ").
  - `_publish_message_event()`: phát `message.created` và `message.confirmed` lên EventBus; `notifications.py` đẩy tới người nhận, người gửi.
  - Endpoint tin nhắn.
- **`event_bus.py`**: `subscribe(ten_su_kien, ham)` và `publish(ten_su_kien, du_lieu)`. Lỗi của một bộ nhận không làm hỏng luồng thu nhận.
- **`telemetry.py`**:
  - `get_sensor_feeds()`: các **cảm biến** (loại có `don_vi_do`) chưa ngừng sử dụng và có `feed_key`.
  - `save_telemetry_point()`: `INSERT IGNORE` vào `BangGhiDuLieu`, gọi `device_status.mark_devices_alive()` để cập nhật trạng thái, rồi phát `telemetry.created` nếu là điểm mới và `device.status_changed` nếu thiết bị vừa sống lại.
- **`device_status.py`** (nhiệm vụ 14.3):
  - `mark_devices_alive(session, device_ids, seen_at)`: cập nhật `thoi_gian_hoat_dong_lan_cuoi`; chỉ khi `seen_at` trong ngưỡng mất kết nối mới đưa thiết bị `MAT_KET_NOI` về `HOAT_DONG` và đóng cảnh báo mất kết nối. Trả về dữ liệu `device.status_changed` để người gọi phát sau khi commit.
  - `save_board_status(raw_value, seen_at)`: xử lý một tin feed `trang-thai`, cập nhật pin và trạng thái cho mọi thiết bị cùng MAC; pin đổi thì phát `device.battery_changed` (rule engine đánh giá rule pin).
  - `publish_events(events)`: phát danh sách `(tên sự kiện, dữ liệu)` mà các hàm trên trả về, sau khi commit.
  - `save_control_value(feed_key, value, seen_at)`: ghi giá trị điều khiển đã xác nhận từ `phan-hoi` thành một dòng `BangGhiDuLieu` (chỉ khi đổi), tính là tín hiệu còn sống, đóng cảnh báo loại 4 đang mở.
  - `control_number()`: đổi `1.0` thành `1` cho JSON (dùng ở `devices.py`).
- **`iot_gateway.py`**: tác vụ nền chạy suốt thời gian backend hoạt động (mục "Thu nhận dữ liệu").
  - `ensure_feed(feed_key)`: tạo feed trên Adafruit IO nếu chưa có; ném `FeedLimitError` khi đã đủ hạn mức, `FeedError` với lỗi khác.
  - `on_device_enabled()` / `on_device_disabled()`: nghe `device.created`, `device.activated`, `device.deactivated` để đăng ký hoặc hủy topic MQTT khi đang chạy.
  - `send_command(feed_key, value, timeout)`: publish lệnh (QoS 1) rồi chờ phản hồi khớp **cả feed lẫn giá trị**; mỗi feed một lệnh chờ (`CommandBusy`); chưa kết nối thì `GatewayUnavailable`; quá hạn thì `TimeoutError`.
  - `_on_feedback()`: xử lý tin `phan-hoi` `feed|giá trị|kết quả`, trả kết quả cho lệnh đang chờ và cập nhật giá trị điều khiển.
- **`device_monitor.py`**: tác vụ định kỳ dùng APScheduler (mục "Trạng thái thiết bị và cảnh báo mất kết nối"), hai việc cùng chu kỳ 60 giây: `check_disconnected_devices()` và `check_overdue_alerts()` (tự leo thang, nhiệm vụ 18). `device_monitor.start()` và `stop()` là hàm thường, gọi không có `await`. `get_timeout_seconds()` đọc ngưỡng mất kết nối từ rule `nguon_du_lieu = 'MAT_KET_NOI'` (chưa thiết lập thì dùng `DEFAULT_TIMEOUT_SECONDS = 300`), dùng chung với `device_status` và `rule_engine`. Tạo cảnh báo qua `alert_service`.
- **`realtime.py`**: WebSocket theo từng phòng (mục "Dữ liệu thời gian thực"), xác thực bằng `?token=`. Danh sách thiết bị lưu theo phòng (`_room_devices`), cập nhật theo sự kiện `device.*`. Các sự kiện có `ma_phong_kho` (`device.status_changed`, `device.state_changed`, `device.command_executed`, `alert.*`) gửi tới phòng đó.
- **`notifications.py`**: WebSocket theo người dùng (mục "Kênh thông báo theo người dùng").
  - `NotificationManager`: giữ kết nối theo `ma_nguoi_dung` (một người nhiều tab), `send_to_users()` bỏ kết nối đã đóng.
  - `on_alert()`: tính người nhận bằng `ROOM_AUDIENCE_SQL` (chủ doanh nghiệp của nhà kho, quản lý phòng, nhân viên được phân công, bỏ tài khoản bị khóa), chỉ truy vấn khi có người đang kết nối.
  - `on_message()`: `message.created` tới `ma_nguoi_nhan`, `message.confirmed` tới `ma_nguoi_gui`.
- **`rule_engine.py`** (nhiệm vụ 11, mục "Rule cảnh báo"):
  - `RULE_ACTIONS`: bảng đăng ký mã xử lý (`CANH_BAO`, `BAT_THIET_BI`, `TAT_THIET_BI`, `CANH_BAO_VA_BAT`, `CANH_BAO_VA_TAT`), mỗi mã gồm có cảnh báo không, lệnh gửi (1/0/không), nguồn dùng được. Thêm mã mới chỉ cần thêm một dòng, không cần migration.
  - `validate_rule()`, `has_command()`: kiểm tra cấu hình, dùng chung với `rules.py`.
  - `on_telemetry()` (nghe `telemetry.created`), `on_battery_changed()` (nghe `device.battery_changed`) → `evaluate_rules()`: tạo cảnh báo khi giá trị vừa vượt ngưỡng, chọn quạt, máy nén cần gửi lệnh; lệnh gửi ở tác vụ nền (`_spawn`) để vòng nhận MQTT không bị kẹt chờ `phan-hoi`.
- **`rules.py`**: endpoint rule (mục "Rule cảnh báo"). `_editable()`: mẫu chuẩn không sửa; rule dùng chung với phòng ngoài phạm vi không sửa. `_check_device()` kiểm tra đúng loại thiết bị, `_no_sensor_warning()` nhắc khi quạt chưa có cảm biến cùng phòng; lỗi trigger (MySQL 1644) đổi thành 422.
- **`schedule_engine.py`** (nhiệm vụ 16, mục "Lịch tự động"):
  - `SCHEDULE_ACTIONS` (`BAT_THIET_BI`, `TAT_THIET_BI`, `KHOI_PHUC`), `validate_schedule()`.
  - Hàm khung giờ theo giờ Việt Nam (`VN_TZ` = UTC+7 cố định): `last_start()`, `next_start()`, `current_window()`, `week_intervals()`, `overlaps()`.
  - `run_due_schedules()`: mỗi phút xét mọi lịch đang gắn thiết bị chưa ngừng; mỗi mốc của mỗi lần chạy làm một lần, suy ra từ `NhatKiThaoTac`; không cần gửi thì ghi `BO_QUA` kèm lý do (`_log_skip()`).
  - `schedule_runner`: APScheduler cron giây 0 mỗi phút, chạy thêm một lần 5 giây sau khi khởi động (đọc bù).
- **`schedules.py`**: endpoint lịch (mục "Lịch tự động"). `_check_overlap()` chặn trùng khung giờ trên một thiết bị (khóa dòng thiết bị khi kiểm tra), `_rule_warnings()`, `_window_warning()` sinh `canh_bao_cau_hinh`.
- **`create_owner.py`**: dòng lệnh tạo tài khoản chủ doanh nghiệp (mục "Tạo tài khoản chủ doanh nghiệp đầu tiên").
- **`main.py`**:
  - Tạo `app`, bật CORS.
  - Gắn router của `auth`, `storage_rooms`, `devices`, `device_management`, `device_control`, `attendance`, `alerts`, `audit_logs`, `users`, `warehouses`, `messages`, `realtime`, `notifications`, `rules` (nạp luôn `rule_engine`), `schedules`. Router `auth` phải gắn **trước** `users`, nếu không `GET /api/users/me` bị `GET /api/users/{target_id}` bắt trước và trả 422.
  - Gọi `iot_gateway`, `device_monitor`, `schedule_runner` `start()`/`stop()` trong `lifespan`.
  - Khai báo `/api/health`.

## Endpoint

Mọi endpoint REST (trừ `/api/health` và `/api/auth/login`) cần header **`Authorization: Bearer <token>`** (mục "Đăng nhập và xác thực"). Đối tượng không tồn tại **hoặc ngoài phạm vi** người dùng đều trả **404**. Đối tượng trong phạm vi nhưng vai trò không đủ quyền thao tác trả **403**.

| Endpoint | Mô tả |
|---|---|
| `GET /api/health` | Backend còn chạy và kết nối được CSDL; lỗi thì trả 503 |
| `POST /api/auth/login` | Đăng nhập, trả token |
| `GET /api/users/me` | Người dùng hiện tại: tên, vai trò, quyền, danh sách mã phòng trong phạm vi, có điều khiển được không |
| `GET /api/storage-rooms` | Các phòng trong phạm vi, kèm số thiết bị và số thiết bị đang hoạt động |
| `GET /api/storage-rooms/{room_id}/readings` | **Dashboard phòng**: thông tin phòng, mỗi cảm biến kèm ngưỡng và bản ghi thô 24 giờ gần nhất |
| `GET /api/storage-rooms/{room_id}/devices` | Danh sách thiết bị của phòng, thông tin ngắn gọn |
| `GET /api/devices/{device_id}` | Chi tiết một thiết bị: thông tin đầy đủ, rule đang gán, bản ghi mới nhất |
| `GET /api/devices/{device_id}/readings` | Bản ghi thô của một cảm biến, lọc theo khoảng thời gian |
| `POST /api/devices/{device_id}/commands` | Bật/tắt quạt, máy nén; chờ bo mạch xác nhận (mục "Điều khiển thiết bị") |
| `POST /api/attendance/check-in` | Nhận ca, nhập lại mật khẩu (mục "Chấm công") |
| `POST /api/attendance/check-out` | Giao ca đang mở, nhập lại mật khẩu |
| `GET /api/attendance` | Lịch sử ca của mình và cấp dưới, lọc theo người, ca đang mở, thời gian (nhật kí chấm công) |
| `GET /api/alerts` | Danh sách cảnh báo trong phạm vi (nhật kí cảnh báo), có lọc và phân trang (mục "Cảnh báo") |
| `GET /api/alerts/{alert_id}` | Chi tiết cảnh báo kèm lệnh liên quan |
| `PATCH /api/alerts/{alert_id}` | Leo thang hoặc xử lý cảnh báo (phải đang trong ca) |
| `GET /api/audit-logs/operations` | Nhật kí thao tác (lệnh điều khiển) trong phạm vi, có lọc và phân trang (mục "Nhật kí") |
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
| `GET /api/rule-types` | Nguồn dữ liệu, loại cảm biến, mã xử lý cho form rule (mục "Rule cảnh báo") |
| `GET /api/rules`, `GET /api/rules/{rule_id}` | Mẫu chuẩn và rule đang gắn thiết bị trong phạm vi |
| `POST /api/rules` | Tạo rule kèm thiết bị (quản lý kho, chủ doanh nghiệp) |
| `PUT /api/rules/{rule_id}`, `DELETE /api/rules/{rule_id}` | Sửa, xóa rule (không áp cho mẫu chuẩn) |
| `POST /api/rules/{rule_id}/devices`, `DELETE /api/rules/{rule_id}/devices/{device_id}` | Gắn, gỡ thiết bị |
| `GET /api/schedule-types` | Mã xử lý, ngày trong tuần, múi giờ cho form lịch (mục "Lịch tự động") |
| `GET /api/schedules`, `GET /api/schedules/{schedule_id}` | Mẫu chuẩn và lịch đang gắn thiết bị trong phạm vi |
| `POST /api/schedules` | Tạo lịch kèm thiết bị (quản lý kho, chủ doanh nghiệp) |
| `PUT /api/schedules/{schedule_id}`, `DELETE /api/schedules/{schedule_id}` | Sửa, xóa lịch (không áp cho mẫu chuẩn) |
| `POST /api/schedules/{schedule_id}/devices`, `DELETE /api/schedules/{schedule_id}/devices/{device_id}` | Gắn, gỡ quạt, máy nén |
| `WS /api/ws/storage-rooms/{room_id}?token=` | Nhận dữ liệu mới, thay đổi trạng thái và thay đổi danh sách thiết bị của phòng (mục "Dữ liệu thời gian thực") |
| `WS /api/ws/notifications?token=` | Kênh thông báo của người đăng nhập: cảnh báo của mọi phòng trong phạm vi, tin nhắn (mục "Kênh thông báo theo người dùng") |

### Đăng nhập và xác thực

`POST /api/auth/login`:

```json
{"thong_tin_dang_nhap": "chu.an", "mat_khau": "Kho@12345"}
```

```json
{"access_token": "eyJhbGciOi...", "token_type": "bearer", "expires_in": 28800,
 "user_id": 1, "role_id": 1, "permissions": ["room:read", "device:control", "..."]}
```

Phản hồi đăng nhập dùng tên trường tiếng Anh (`user_id`, `role_id`, `permissions`, theo frontend hiện tại); `GET /api/users/me` dùng tên tiếng Việt (`ma_nguoi_dung`, `ma_vai_tro`, `ds_quyen`).

- Sai mật khẩu hoặc tài khoản không tồn tại: 401 `Invalid login or password`. Tài khoản bị khóa: 403 `Account is locked`, **chỉ khi mật khẩu đúng**, để người không biết mật khẩu không dò được tài khoản nào bị khóa.
- Token (HS256) chứa `sub` (mã người dùng), `role`, `iat`, `exp`. `role` chỉ để frontend tiện đọc: backend **luôn đọc lại vai trò và trạng thái khóa từ CSDL** ở mỗi yêu cầu, nên khóa tài khoản hay đổi vai trò có hiệu lực ngay, không chờ token hết hạn.
- Không có refresh token và đăng xuất phía máy chủ: hết hạn (`JWT_EXPIRE_MINUTES`) thì đăng nhập lại; đăng xuất là frontend xóa token.
- Lỗi chung: thiếu token 401 `Not authenticated`; token sai, hết hạn hoặc ký bằng khóa khác 401 `Invalid or expired token`; người dùng không còn 401 `User not found`; bị khóa 403 `Account is locked`.
- WebSocket: `?token=<access_token>` (trình duyệt không gắn được header). Bị từ chối như trên thì backend đóng kết nối trước khi bắt tay xong (trình duyệt thấy mã 1006, mục "Dữ liệu thời gian thực").
- **Chế độ phát triển** `AUTH_VIA_HEADER=true`: chấp nhận thêm header `X-User-Id` và `?user_id=` khi không có token. Chỉ bật trong lúc frontend chưa có màn hình đăng nhập; ai cũng có thể khai mã bất kỳ.
- Thử trên `/docs`: gọi `POST /api/auth/login`, bấm **Authorize**, dán `access_token`.

Quyền (`permissions` khi đăng nhập, `ds_quyen` ở `/users/me`) theo vai trò (vai trò cao có mọi quyền của vai trò thấp; backend vẫn kiểm tra ở từng API):

| Vai trò | Quyền |
|---|---|
| Nhân viên vận hành (3) | `room:read`, `device:control`, `message:send`, `alert:manage` |
| Quản lý kho (2) | Thêm `rule:manage`, `schedule:manage` |
| Chủ doanh nghiệp (1) | Thêm `user:manage`, `warehouse:manage`, `device:manage` |

`GET /api/users/me`:

```json
{"ma_nguoi_dung": 5, "ten_nguoi_dung": "Hoàng Văn Em", "thong_tin_dang_nhap": "nv.em", "ma_vai_tro": 3,
 "ds_quyen": ["room:read", "device:control", "message:send", "alert:manage"], "ds_ma_phong_kho": [1, 2], "duoc_dieu_khien": false}
```

`duoc_dieu_khien` cũng cho biết người dùng có leo thang, xử lý cảnh báo được không (cùng điều kiện ca làm việc).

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
- `nguong` gồm các rule số đo (`nguon_du_lieu = 'SO_DO'`) gắn với cảm biến, kể cả rule chỉ gửi lệnh (ví dụ rule 5 bật quạt); `gioi_han_tren` hoặc `gioi_han_duoi` có thể là `null`.
- Trạng thái, pin của thiết bị **không** có ở đây; lấy ở `/storage-rooms/{room_id}/devices`.

### `GET /api/storage-rooms/{room_id}/devices`

| Tham số | Mặc định | Ý nghĩa |
|---|---|---|
| `include_inactive` | `false` | `true` thì hiện cả thiết bị đã ngừng sử dụng |

```json
[{"ma_thiet_bi": 1, "ten_thiet_bi": "Nhiệt độ A1", "ten_phan_loai": "Cảm biến nhiệt độ",
  "don_vi_do": "°C", "trang_thai_hoat_dong": "HOAT_DONG", "gia_tri_dieu_khien": null},
 {"ma_thiet_bi": 12, "ten_thiet_bi": "Quạt A1", "ten_phan_loai": "Quạt thông gió",
  "don_vi_do": null, "trang_thai_hoat_dong": "HOAT_DONG", "gia_tri_dieu_khien": 1}]
```

- `trang_thai_hoat_dong`: `HOAT_DONG`, `MAT_KET_NOI` hoặc `NGUNG_SU_DUNG`.
- `gia_tri_dieu_khien`: giá trị bo mạch xác nhận gần nhất của thiết bị điều khiển (`1` bật, `0` tắt), tức bản ghi mới nhất của thiết bị trong `BangGhiDuLieu`; `null` với cảm biến hoặc khi bo mạch chưa phản hồi lần nào.

### `GET /api/devices/{device_id}`

```json
{
  "ma_thiet_bi": 2, "ten_thiet_bi": "Độ ẩm A1", "dia_chi_mac": "A4:CF:12:3B:5E:01", "feed_key": "a1-do-am",
  "vi_tri_trong_phong": "Giữa phòng", "trang_thai_hoat_dong": "HOAT_DONG", "dung_luong_pin": 85,
  "thoi_gian_hoat_dong_lan_cuoi": "2026-11-24T18:53:01+00:00",
  "ma_phong_kho": 1, "ten_phong_kho": "Phòng cấp đông A1", "ten_phan_loai": "Cảm biến độ ẩm", "don_vi_do": "%",
  "gia_tri_dieu_khien": null,
  "thiet_lap_rule": [{"ma_rule": 3, "ten_rule": "Độ ẩm bảo quản", "nguon_du_lieu": "SO_DO", "ma_phan_loai_thiet_bi": 2,
                      "gioi_han_tren": 95, "ma_xu_ly_tren": "CANH_BAO", "gioi_han_duoi": 85, "ma_xu_ly_duoi": "CANH_BAO"}],
  "ban_ghi_moi_nhat": {"thoi_gian_ghi": "2026-11-24T18:53:01+00:00", "gia_tri_thong_so": 91.2}
}
```

- `thiet_lap_rule` gồm **mọi** rule đang gán (kể cả rule pin, `nguon_du_lieu = 'PIN'`). Lịch đang gắn: `GET /api/schedules?ma_thiet_bi=`.
- `ban_ghi_moi_nhat`: với cảm biến là số đo mới nhất; với thiết bị điều khiển là giá trị điều khiển đã xác nhận mới nhất (cùng giá trị với `gia_tri_dieu_khien`, kèm thời điểm). `null` khi chưa có bản ghi.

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
- Với thiết bị điều khiển, `ban_ghi` là **lịch sử giá trị điều khiển** đã được bo mạch xác nhận (`gia_tri_thong_so` là `1` hoặc `0`), mỗi lần đổi một dòng; dùng được cho báo cáo thời gian chạy.
- Lỗi: 400 khi `start` sau `end`; 422 khi `limit` ngoài khoảng hoặc thời gian sai định dạng (để trống ô thay vì gõ `null`).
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
- `dia_chi_mac` là MAC của **bo mạch**, **bắt buộc** (thiếu, rỗng hoặc sai dạng trả 422) và không cần duy nhất: các cảm biến và relay trên cùng một bo mạch dùng chung MAC (nhiệm vụ 14.3 cập nhật mọi thiết bị cùng MAC). Thiết bị không có MAC không bao giờ nhận được tín hiệu sống từ `trang-thai`, và thiết bị điều khiển sẽ bị báo mất kết nối giữa hai lần có lệnh. Nhận `AA:BB:...` hoặc `aa-bb-...`, lưu dạng chữ hoa, dấu `:`.
- `ma_phan_loai` lấy từ `GET /api/device-types`; không tồn tại thì 400.
- **Feed trên Adafruit IO được tạo tự động** trước khi ghi CSDL (nhiệm vụ 14.1), cho cả cảm biến lẫn thiết bị điều khiển. Feed đã có thì dùng lại. Đủ hạn mức (`AIO_FEED_LIMIT`, mặc định 10) thì trả **409** `Adafruit IO feed limit reached: ...` và không đăng ký; Adafruit không trả lời được thì **502**. Chưa cấu hình `AIO_USERNAME`/`AIO_KEY` thì bỏ qua bước này.
- Cảm biến mới được `iot_gateway` nghe ngay, không cần khởi động lại backend.
- Trạng thái ban đầu của mọi thiết bị là `MAT_KET_NOI`, `thoi_gian_hoat_dong_lan_cuoi` để trống. Cảm biến chuyển `HOAT_DONG` khi có gói dữ liệu đầu tiên; mọi thiết bị trên bo mạch chuyển `HOAT_DONG` khi có tin `trang-thai` đầu tiên với đúng MAC (UC13).

`PUT /api/devices/{device_id}` nhận `ten_thiet_bi`, `vi_tri_trong_phong`, `ma_phong_kho`, `dia_chi_mac`:

- Không gửi hoặc gửi `null` là không đổi; không có trường nào thì 400.
- `feed_key` và `ma_phan_loai` không sửa được (gửi lên bị 422), vì lịch sử bản ghi gắn với feed và loại thiết bị.
- Đổi `dia_chi_mac` là thay bo mạch hỏng (UC01-A1): giữ nguyên lịch sử, `dung_luong_pin` về `null` cho tới khi bo mạch mới báo pin.
- Chuyển phòng: phòng mới phải trong phạm vi; lịch sử bản ghi đi theo thiết bị.

Thiết bị đăng ký trước khi MAC bắt buộc có thể còn `dia_chi_mac = NULL`: tìm bằng `SELECT ma_thiet_bi, ten_thiet_bi FROM ThietBiIot WHERE dia_chi_mac IS NULL;` và sửa bằng `PUT /api/devices/{id}`. `PATCH .../activate` một thiết bị như vậy trả 409 `Set dia_chi_mac before activating this device`.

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
- Xác nhận tin nhắn **không** đóng cảnh báo đính kèm. Việc xử lý cảnh báo (người xử lý, ghi chú) ghi ở `NhatKiCanhBao`, qua `PATCH /api/alerts/{alert_id}`.

## Điều khiển thiết bị (nhiệm vụ 10)

`POST /api/devices/{device_id}/commands` với `{"gia_tri": 1}` (bật) hoặc `{"gia_tri": 0}` (tắt). Mọi vai trò điều khiển được thiết bị trong phạm vi của mình; **nhân viên vận hành và quản lý kho phải đang trong ca** (UC09-E5: có dòng `NhatKiChamCong` của mình chưa có `thoi_gian_giao_ca`). Chủ doanh nghiệp không chấm công nên không bị kiểm tra. Lệnh do lịch (16) và rule (11) gửi không cần ca, vì kiểm tra ca nằm ở API của người dùng, không nằm trong `command_service` (mục "Rule cảnh báo", "Lịch tự động").

Mọi lệnh, dù đến từ người dùng, lịch hay rule, đi qua `command_service.execute_command()`:

```
1. device_control: phạm vi (404), ca làm việc (403)             ┐
2. command_service: cảm biến (422), không HOAT_DONG (409)       ├─ bị chặn: KHÔNG ghi nhật kí
3. iot_gateway: chưa kết nối MQTT (503), đang có lệnh chờ (409)  ┘
4. publish "1"/"0" lên {AIO_USERNAME}/feeds/<feed_key>, QoS 1
5. chờ tin phan-hoi "<feed_key>|<giá trị>|<kết quả>" khớp cả feed và giá trị, tối đa COMMAND_TIMEOUT_SECONDS
6. ghi NhatKiThaoTac (đúng một tác nhân), phát device.command_executed
7. hết thời gian chờ: tạo cảnh báo loại 4 "Không phản hồi lệnh"
```

| Kết quả | `ket_qua_thao_tac` | HTTP |
|---|---|---|
| Bo mạch trả `THANH_CONG` | `THANH_CONG` | 200 `{"ma_thiet_bi", "gia_tri", "ket_qua": "THANH_CONG"}` |
| Bo mạch trả `THAT_BAI` | `THAT_BAI` | 502 `Device reported a failure` |
| Không có phản hồi khớp | `HET_THOI_GIAN` (+ cảnh báo loại 4) | 504 `Device did not respond in time` |
| Nhân viên vận hành, quản lý kho chưa nhận ca | không ghi | 403 `Check in before controlling devices` |
| Ngoài phạm vi, không tồn tại | không ghi | 404 `Device not found` |
| Thiết bị `MAT_KET_NOI` / `NGUNG_SU_DUNG` | không ghi | 409 `Device is MAT_KET_NOI` |
| Đang có lệnh khác chờ trên thiết bị | không ghi | 409 `Another command for this device is in progress` |
| Cảm biến, `gia_tri` khác 0/1, trường lạ | không ghi | 422 |
| Backend chưa kết nối Adafruit IO | không ghi | 503 `Not connected to Adafruit IO` |

- `ma_thao_tac`: 1 (Bật) hoặc 2 (Tắt) theo `PhanLoaiThaoTac` (V3). `thong_so_moi` là giá trị gửi; `thong_so_goc` để trigger điền, bằng giá trị của **lệnh thành công gần nhất** (V7).
- **Giá trị điều khiển hiện tại** không có cột riêng: lưu thành một dòng `BangGhiDuLieu` của thiết bị điều khiển (`gia_tri_thong_so` = 1/0, `thoi_gian_ghi` = lúc Adafruit nhận phản hồi), **chỉ khi giá trị khác bản ghi mới nhất**. Giá trị chỉ đổi theo bo mạch, qua **từng tin `phan-hoi`** có kết quả `THANH_CONG` (kể cả tin không gắn với lệnh nào, ví dụ bo mạch khởi động lại, nút bấm tại chỗ). Không dùng trạng thái gộp của cả bo mạch. Khi đổi, phát `device.state_changed`. Tin `phan-hoi` cũng được tính là tín hiệu còn sống của thiết bị và đóng cảnh báo loại 4 đang mở.
- Phản hồi đến sau thời hạn không đổi kết quả đã ghi (`HET_THOI_GIAN`), nhưng vẫn cập nhật giá trị hiện tại và đóng cảnh báo loại 4.
- Thử khi chưa có bo mạch: với thời gian chờ mặc định 30 giây, gửi lệnh từ `/docs`, rồi chạy **A6** trong `firmware/adafruit.http` với `"<feed_key>|1|THANH_CONG"`. Thử với nhân viên, quản lý kho: nhận ca bằng `POST /api/attendance/check-in` trước (mục "Chấm công").
- Mỗi lệnh tốn 2 điểm Adafruit (lệnh + phản hồi) trong hạn mức 30 điểm/phút của cả tài khoản.

Định dạng firmware cần làm: `Firmware-guideline.md`, mục 5.

## Chấm công (nhiệm vụ 22)

| Endpoint | Ai | Ghi chú |
|---|---|---|
| `POST /api/attendance/check-in` `{"mat_khau": "..."}` | Nhân viên có phân công phòng, quản lý đang phụ trách phòng (trigger V2) | 201 + ca vừa mở |
| `POST /api/attendance/check-out` `{"mat_khau": "..."}` | Người đang có ca mở | 200 + ca vừa đóng |
| `GET /api/attendance` | Mọi vai trò | Ca của chính mình và của cấp dưới (cùng phạm vi với `GET /api/users`) |

Mỗi ca có dạng:

```json
{"ma_nhat_ki_cham_cong": 7, "ma_nguoi_dung": 5, "ten_nguoi_dung": "Hoàng Văn Em",
 "thoi_gian_nhan_ca": "2026-12-27T01:00:00+00:00", "thoi_gian_giao_ca": null, "dang_mo": true}
```

| Trường hợp | Mã |
|---|---|
| Sai mật khẩu (UC12) | 400 `Incorrect password` (không dùng 401, để frontend không tự đăng xuất) |
| Đã có ca mở khi nhận ca (UC12-E3, kể cả hai yêu cầu cùng lúc nhờ `NhatKiChamCong_uq_mot_ca_mo`) | 409 `A shift is already open` |
| Không có ca mở khi giao ca | 409 `No open shift` |
| Chủ doanh nghiệp, hoặc chưa được phân công phòng nào | 403 `Only assigned staff or room managers can check in` |

- `GET /api/attendance`: tham số `ma_nguoi_dung` (người ngoài phạm vi trả 404 `User not found`), `chi_ca_mo=true`, `start`, `end` (lọc theo `thoi_gian_nhan_ca`, gồm cả hai mốc), `limit` (1–200, mặc định 50), `offset`. Trả `{"items", "total", "limit", "offset"}`, ca mới trước.
- Nhận ca, giao ca phát `attendance.checked_in`, `attendance.checked_out` lên EventBus (chưa đẩy lên trình duyệt). Frontend gọi lại `GET /api/users/me` sau khi nhận hoặc giao ca để cập nhật `duoc_dieu_khien`.
- Giờ lưu UTC như mọi bảng khác.

## Cảnh báo (nhiệm vụ 18)

| Thao tác | Ai | Ghi chú |
|---|---|---|
| Xem danh sách, chi tiết | Mọi vai trò, cảnh báo của các phòng trong phạm vi | Không cần đang trong ca |
| Leo thang (`DA_LEO_THANG`) | Mọi vai trò | Nhân viên vận hành, quản lý kho phải **đang trong ca** |
| Xử lý (`DA_XU_LY`) | Người có quyền `alert:manage` (hiện là mọi vai trò) | Phải đang trong ca (trừ chủ doanh nghiệp); **bắt buộc** `ghi_chu_xu_ly` |

Mỗi cảnh báo có dạng (cùng dạng ở REST và mọi sự kiện `alert.*`):

```json
{"ma_nhat_ki_canh_bao": 5, "ma_canh_bao": 1, "ten_phan_loai_canh_bao": "Vượt ngưỡng trên",
 "noi_dung": "Độ ẩm A1 đo được 97%, cao hơn ngưỡng trên 95%",
 "ma_thiet_bi": 2, "ten_thiet_bi": "Độ ẩm A1", "ma_phong_kho": 1, "ten_phong_kho": "Phòng cấp đông A1",
 "ma_rule": 3, "ten_rule": "Độ ẩm bảo quản", "gia_tri_canh_bao": 97.0, "nguong_canh_bao": 95.0, "don_vi_do": "%",
 "thoi_gian_phat": "2026-12-28T11:57:27+00:00", "trang_thai_xu_ly": "CHUA_XU_LY",
 "ma_nguoi_xu_ly": null, "ten_nguoi_xu_ly": null, "thoi_gian_xu_ly": null, "ghi_chu_xu_ly": null}
```

- `noi_dung` dựng lại từ mẫu `PhanLoaiCanhBao.thong_tin_mo_ta` mỗi lần đọc; thời gian trong câu là giờ Việt Nam. Ngưỡng trong câu là `nguong_canh_bao` (ngưỡng lúc phát, V8), không đổi khi rule bị sửa sau đó.
- `GET /api/alerts`: tham số `trang_thai`, `chi_dang_mo=true` (chưa `DA_XU_LY`), `ma_phong_kho`, `ma_thiet_bi`, `ma_canh_bao` (1–5), `ma_nguoi_xu_ly` (chính mình hoặc cấp dưới), `start`, `end` (theo `thoi_gian_phat`), `limit` (1–200, mặc định 50), `offset`. Trả `{"items", "total", "limit", "offset"}`, mới trước. Phòng, thiết bị, người ngoài phạm vi trả 404.
- `GET /api/alerts/{alert_id}` thêm `lenh_lien_quan` (dạng như nhật kí thao tác), mới trước (UC08-A2):
  - Cảnh báo theo rule: lệnh do **các rule gắn cùng thiết bị phát cảnh báo** (`ThietLapRule`) gửi tới thiết bị cùng phòng, từ 1 phút trước lúc phát đến lúc xử lý (tối đa 20). Ví dụ cảnh báo 2 (rule 2, Nhiệt độ A2) kèm lệnh bật Quạt A2 của rule 5.
  - Cảnh báo loại 4: lệnh `HET_THOI_GIAN` đã gây ra cảnh báo.
  - Cảnh báo loại 3: rỗng.
- `PATCH /api/alerts/{alert_id}`: `{"trang_thai_xu_ly": "DA_LEO_THANG" | "DA_XU_LY", "ghi_chu_xu_ly": "..."}`.
  - Trạng thái chỉ đi tới: `CHUA_XU_LY → DA_LEO_THANG → DA_XU_LY`, hoặc thẳng `DA_XU_LY`.
  - Người xử lý (`ma_nguoi_dung`) chỉ ghi khi chuyển `DA_XU_LY`, cùng `thoi_gian_xu_ly`; leo thang không ghi người (trigger V2 tự đóng cảnh báo khi gán người).
  - Thành công trả cảnh báo sau khi đổi, phát `alert.escalated` hoặc `alert.resolved` (`tu_dong: false`).
  - Cảnh báo hệ thống (loại 3, 4) cũng xử lý tay được; khi thiết bị gửi lại tín hiệu, cảnh báo còn mở vẫn tự đóng như trước.

| Trường hợp | Mã |
|---|---|
| Cảnh báo không tồn tại hoặc ngoài phạm vi | 404 `Alert not found` |
| Không có quyền `alert:manage` khi xử lý | 403 `Only managers or owners can resolve alerts` |
| Nhân viên vận hành, quản lý kho chưa nhận ca | 403 `Check in before handling alerts` |
| Đã xử lý | 409 `Alert is already resolved` |
| Leo thang cảnh báo đã leo thang | 409 `Alert is already escalated` |
| Xử lý thiếu ghi chú (hoặc chỉ có khoảng trắng), trạng thái khác hai giá trị trên, trường lạ | 422 |

**Tự leo thang (UC08-A3):** mỗi 60 giây, `device_monitor` chuyển mọi cảnh báo `CHUA_XU_LY` có `thoi_gian_phat` cũ hơn `ALERT_ESCALATE_MINUTES` phút (mặc định 15) sang `DA_LEO_THANG`, rồi phát `alert.escalated` với `tu_dong: true`. Không đổi ghi chú, không ghi người. Quản lý, chủ doanh nghiệp nhận ngay qua kênh thông báo, dù đang ở trang nào (mục "Kênh thông báo theo người dùng").

## Nhật kí (nhiệm vụ 20)

| Nhật kí | Bảng | API | Phạm vi |
|---|---|---|---|
| Chấm công | `NhatKiChamCong` | `GET /api/attendance` (mục "Chấm công") | Chính mình và cấp dưới |
| Thao tác (lệnh điều khiển) | `NhatKiThaoTac` | `GET /api/audit-logs/operations` | Thiết bị thuộc các phòng trong phạm vi |
| Cảnh báo | `NhatKiCanhBao` | `GET /api/alerts` (mục "Cảnh báo") | Thiết bị thuộc các phòng trong phạm vi |

`GET /api/audit-logs/operations`:

| Tham số | Ý nghĩa |
|---|---|
| `ma_phong_kho`, `ma_thiet_bi` | Lọc theo khu vực, thiết bị; ngoài phạm vi 404 |
| `ma_nguoi_dung` | Người thực hiện (UC07): chính mình hoặc cấp dưới, người khác 404 |
| `tac_nhan` | `NGUOI_DUNG`, `LICH_TRINH` hoặc `RULE` |
| `ma_thao_tac` | 1 Bật, 2 Tắt, 3 Đặt giá trị (`PhanLoaiThaoTac`) |
| `ket_qua` | `THANH_CONG`, `THAT_BAI`, `HET_THOI_GIAN`, `BO_QUA` (V10) |
| `start`, `end` | Theo `thoi_gian_ghi`, gồm cả hai mốc; `start` sau `end` thì 400 |
| `limit`, `offset` | 1–200 (mặc định 50), phân trang |

```json
{"items": [{"ma_nhat_ki_thao_tac": 5, "thoi_gian_ghi": "2026-12-28T10:27:27+00:00",
            "ma_thiet_bi": 6, "ten_thiet_bi": "Quạt A2", "ma_phong_kho": 2, "ten_phong_kho": "Phòng mát A2",
            "tac_nhan": "NGUOI_DUNG", "ten_tac_nhan": "Hoàng Văn Em",
            "ma_nguoi_dung": 5, "ma_lich_trinh": null, "ma_rule": null,
            "ma_thao_tac": 2, "ten_thao_tac": "Tắt", "thong_so_goc": "1", "thong_so_moi": "0",
            "ket_qua_thao_tac": "THANH_CONG", "ghi_chu": null}],
 "total": 5, "limit": 50, "offset": 0}
```

- Mới trước. `ten_tac_nhan` là tên người dùng, lịch trình hoặc rule tùy `tac_nhan`.
- Nhật kí thao tác có lệnh **thật sự gửi tới bo mạch** (mục "Điều khiển thiết bị"); lệnh bị chặn không có ở đây. Ngoài ra, lịch tự động ghi dòng `BO_QUA` cho mốc không cần gửi lệnh, lý do trong `ghi_chu` (mục "Lịch tự động").
- Phạm vi theo phòng: nhân viên thấy mọi lệnh trên thiết bị ở phòng được phân công, kể cả lệnh của quản lý, lịch và rule. Nhật kí đi theo phòng **hiện tại** của thiết bị.

## Rule cảnh báo (nhiệm vụ 11)

Rule là bộ ngưỡng gắn cho thiết bị qua `ThietLapRule`. Mỗi ngưỡng (trên, dưới) có một **mã xử lý** riêng (V8); mã là khóa trong bảng `RULE_ACTIONS` của `rule_engine.py`, không có CHECK trong CSDL, nên thêm kiểu xử lý mới không cần migration.

| Mã xử lý | Cảnh báo | Lệnh | Dùng với nguồn |
|---|---|---|---|
| `CANH_BAO` | Có | – | `SO_DO`, `PIN` |
| `BAT_THIET_BI` | – | Bật (1) | `SO_DO` |
| `TAT_THIET_BI` | – | Tắt (0) | `SO_DO` |
| `CANH_BAO_VA_BAT` | Có | Bật (1) | `SO_DO` |
| `CANH_BAO_VA_TAT` | Có | Tắt (0) | `SO_DO` |

| Nguồn (`nguon_du_lieu`) | Ngưỡng áp lên | Loại cảnh báo |
|---|---|---|
| `SO_DO` | Số đo của cảm biến cùng loại `ma_phan_loai_thiet_bi` | 1 (vượt trên), 2 (dưới ngưỡng dưới) |
| `PIN` | Dung lượng pin (%) từ `trang-thai`; chỉ ngưỡng dưới, 0–100 | 5 (pin yếu) |
| `MAT_KET_NOI` | Số giây không có tín hiệu (`device_monitor`) | 3; cấu hình hệ thống, không hiện ở API rule, không gắn cho thiết bị |

**Đánh giá** (`rule_engine.py`, đọc lại cấu hình từ CSDL ở mỗi lần, sửa rule có hiệu lực ngay):

1. `telemetry.created` (số đo mới) hoặc `device.battery_changed` (pin đổi). Điểm đo cũ hơn ngưỡng mất kết nối (đọc bù) hoặc cũ hơn điểm mới nhất đã lưu thì bỏ qua.
2. Với mỗi rule cùng nguồn gắn thiết bị: giá trị vượt phía nào thì lấy mã xử lý của phía đó.
3. **Cảnh báo** chỉ tạo khi giá trị **vừa** vượt qua ngưỡng (so với điểm đo trước, pin trước), kèm `nguong_canh_bao`; mỗi (thiết bị, rule, loại) tối đa một cảnh báo mở (V8). Cảnh báo theo rule không tự đóng: người dùng xử lý.
4. **Lệnh** gửi tới quạt, máy nén **gắn cùng rule, cùng phòng** với cảm biến, đang `HOAT_DONG`, có giá trị điều khiển hiện tại khác giá trị cần đặt; xét ở mọi điểm đo còn vượt ngưỡng. Gửi ở tác vụ nền qua `command_service` (`rule_id`); hai rule cùng muốn bật một quạt chỉ gửi một lệnh. Ghi cảnh báo trước rồi mới gửi lệnh, nên chi tiết cảnh báo có `lenh_lien_quan`.

**API** (phạm vi suy ra từ thiết bị đang gắn, vì rule không có cột nhà kho):

- **Mẫu chuẩn** (`la_mau`, V9: rule 1–7 và rule mất kết nối): mọi người thấy và gắn được cho thiết bị của mình; không ai sửa, xóa được (403).
- Rule người dùng tạo hiện khi có ít nhất một thiết bị đang gắn trong phạm vi; `ds_thiet_bi` chỉ gồm thiết bị trong phạm vi. Sửa, xóa khi **mọi** thiết bị đang gắn đều trong phạm vi (`duoc_sua`).
- Ghi cần quyền `rule:manage` (quản lý kho, chủ doanh nghiệp), nhân viên 403.
- `POST /api/rules` bắt buộc `ds_ma_thiet_bi` (ít nhất một), để rule mới không lơ lửng ngoài mọi phạm vi. Cảm biến phải cùng loại với rule; quạt, máy nén chỉ gắn được rule có lệnh (`co_lenh_dieu_khien`). Trigger V8 chặn thêm ở CSDL (lỗi 1644 → 422).
- Phản hồi tạo, gắn có `canh_bao_cau_hinh` (câu nhắc, không phải lỗi): thiết bị đang có lịch tự động; quạt chưa có cảm biến cùng phòng gắn rule.
- `PUT`: `null` là không đổi; bỏ hẳn một ngưỡng bằng `bo_nguong_tren` / `bo_nguong_duoi`; không đổi nguồn, loại cảm biến. Bỏ hết mã gửi lệnh khi rule còn gắn quạt, máy nén: 409.
- `DELETE /api/rules/{id}`: 204 khi chưa có cảnh báo, nhật kí thao tác nào tham chiếu; ngược lại 409 (gỡ thiết bị thay vì xóa).
- `DELETE /api/rules/{id}/devices/{device_id}`: trả `{"da_xoa_rule", "rule"}`. Rule người dùng tạo không còn thiết bị: tự xóa nếu chưa có lịch sử, ngược lại bị ẩn.

Ví dụ `POST /api/rules`:

```json
{"ten_rule": "Thử quạt A1", "ma_phan_loai_thiet_bi": 1, "gioi_han_tren": -25, "ma_xu_ly_tren": "CANH_BAO_VA_BAT",
 "gioi_han_duoi": -40, "ma_xu_ly_duoi": "CANH_BAO", "ds_ma_thiet_bi": [1, 12]}
```

Dạng trả về, lỗi và gợi ý giao diện: `Frontend-guideline.md`, mục 10.

## Lịch tự động (nhiệm vụ 16)

Lịch gắn cho quạt, máy nén qua `ThietLapLich` (trigger V8 chặn cảm biến). Mỗi lịch có khung giờ **giờ Việt Nam** (`TIME`, UTC+7 cố định), ngày trong tuần (`SET('T2'…'CN')`), mã xử lý lúc bắt đầu và lúc kết thúc:

| Mã | Giá trị | Mốc |
|---|---|---|
| `BAT_THIET_BI` | 1 | Bắt đầu, kết thúc |
| `TAT_THIET_BI` | 0 | Bắt đầu, kết thúc |
| `KHOI_PHUC` | Giá trị trước lúc bắt đầu | Chỉ kết thúc |

- Giờ kết thúc nhỏ hơn giờ bắt đầu là **lịch qua đêm**; ngày trong tuần tính theo **ngày của giờ bắt đầu** (lịch T2 22:00–06:00 chạy tối thứ Hai tới sáng thứ Ba).
- Một thiết bị không có hai lịch **trùng khung giờ** (409, so theo cả tuần, tính lịch qua đêm và lịch Chủ nhật sang thứ Hai); hai lịch liền kề được phép.
- Mẫu chuẩn (lịch 1, 2), phạm vi, `duoc_sua`, xóa, gỡ thiết bị: như rule; quyền `schedule:manage`.

**Bộ chạy** (`schedule_runner`, mỗi phút ở giây 0, thêm một lần 5 giây sau khi khởi động):

1. Với mỗi (lịch, thiết bị chưa ngừng): tìm lần bắt đầu gần nhất; đang trong khung giờ thì xét mốc bắt đầu, đã qua thì xét mốc kết thúc của lần đó.
2. Mốc đã xong khi `NhatKiThaoTac` đã có dòng của lịch cho thiết bị trong lần chạy đó, nên khởi động lại backend vẫn chạy bù đúng mốc bị lỡ, không chạy lại mốc đã xong.
3. Lệnh chỉ gửi khi giá trị điều khiển hiện tại khác giá trị cần đặt. Không cần gửi thì ghi dòng **`BO_QUA`** (V10) với `thong_so_goc` = giá trị hiện tại, `thong_so_moi` = giá trị muốn đặt, lý do trong `ghi_chu`:
   - "Thiết bị đã ở trạng thái cần đặt"
   - "Lịch không đổi giá trị lúc bắt đầu, không có gì để khôi phục"
   - "Lệnh lúc bắt đầu không thành công (HET_THOI_GIAN), không khôi phục"
   - "Giá trị đã bị đổi giữa khung giờ (hiện tại …), không khôi phục"
   - "Thiết bị đã ở giá trị trước khi lịch bắt đầu" / "Chưa biết giá trị trước khi lịch bắt đầu, không khôi phục"
4. `KHOI_PHUC` đặt lại `thong_so_goc` của lệnh bắt đầu, chỉ khi lệnh đó `THANH_CONG` và giá trị hiện tại vẫn là giá trị lịch đã đặt. Người dùng, rule đổi giữa khung giờ thì giữ nguyên.
5. Lệnh bị chặn trước khi gửi (thiết bị `MAT_KET_NOI`, chưa nối Adafruit IO, đang có lệnh chờ) chưa ghi nhật kí, thử lại ở phút sau cho tới hết mốc. Lệnh đã gửi mà `HET_THOI_GIAN` / `THAT_BAI` không gửi lại (giữ một lần gửi như QoS 1).
6. Mốc bắt đầu của một lần chạy không có dòng nhật kí nào (backend tắt hoặc thiết bị mất kết nối suốt khung giờ, lịch tạo sau khung giờ) thì bỏ qua mốc kết thúc của lần đó.

Phản hồi của `GET /api/schedules` có `thoi_gian_bat_dau`, `thoi_gian_ket_thuc` dạng `HH:MM` (giờ Việt Nam), `qua_dem`, `thoi_gian_trong_tuan` (danh sách), `dang_trong_khung_gio`, `lan_bat_dau_tiep_theo` (kèm `+07:00`). `canh_bao_cau_hinh` nhắc khi thiết bị đang gắn rule điều khiển, khi lịch đang trong khung giờ (thao tác bắt đầu chạy trong vòng một phút), hoặc khi gỡ thiết bị giữa khung giờ (mốc kết thúc không chạy cho thiết bị đó).

Ví dụ `POST /api/schedules`:

```json
{"ten_lich_trinh": "Thử quạt A1", "thoi_gian_bat_dau": "20:12", "thoi_gian_ket_thuc": "20:15",
 "thoi_gian_trong_tuan": ["T3"], "ma_xu_ly_bat_dau": "BAT_THIET_BI", "ma_xu_ly_ket_thuc": "KHOI_PHUC",
 "ds_ma_thiet_bi": [12]}
```

Kiểm thử đã chạy (quạt A1 thật, tạm gỡ khỏi rule 5): bật đúng giờ rồi khôi phục; đổi tay giữa khung giờ thì không khôi phục; tắt backend qua giờ bắt đầu rồi bật lại thì chạy bù trong 5 giây; lệnh bắt đầu không có phản hồi ghi `HET_THOI_GIAN`, mốc kết thúc ghi `BO_QUA`; thiết bị đã đúng trạng thái thì cả hai mốc ghi `BO_QUA`.

## Trạng thái thiết bị và cảnh báo mất kết nối

`device_monitor.py` chạy mỗi **60 giây**:

1. Đọc ngưỡng từ `RuleEngine.gioi_han_tren` của rule `nguon_du_lieu = 'MAT_KET_NOI'` (thêm ở V5, đổi cột ở V8), tính bằng **giây**. Dùng đúng giá trị trong CSDL; chỉ khi chưa thiết lập (không có rule, giá trị trống hoặc không dương) mới dùng `DEFAULT_TIMEOUT_SECONDS = 300`. Ngưỡng nên lớn hơn chu kỳ gửi thực tế (`trang-thai` 60 giây, nên từ 120 giây); rule này là cấu hình hệ thống: không hiện ở API rule, không gắn được cho thiết bị (trigger V8); đổi ngưỡng bằng SQL.
2. Tìm thiết bị (cảm biến lẫn thiết bị điều khiển) đang `HOAT_DONG`, có `thoi_gian_hoat_dong_lan_cuoi` khác `NULL` và cũ hơn ngưỡng.
3. Với mỗi thiết bị:
   - Chuyển sang `MAT_KET_NOI`.
   - Gọi `alert_service.create_alert()`: tạo một dòng `NhatKiCanhBao` loại `ma_canh_bao = 3`, `ma_rule = NULL`, nếu thiết bị chưa có cảnh báo loại này đang mở. Ràng buộc `UNIQUE` của bảng chỉ áp cho cảnh báo có rule, nên backend tự kiểm tra trùng.
   - Sau khi commit: phát `device.status_changed` và `alert.created` (kèm `noi_dung`, ví dụ "Quạt A1 không gửi dữ liệu từ 27/12/2026 21:55").

Nhiệm vụ 17 dùng lại cơ chế này (17.1, 14.3), không chạy thêm bộ quét thứ hai: hai bộ quét với hai ngưỡng khác nhau sẽ tranh nhau đổi trạng thái, và bộ nào đổi trước mà không ghi cảnh báo thì cảnh báo bị mất.

Thiết bị được coi là còn sống khi có một trong hai tín hiệu:

| Tín hiệu | Áp dụng cho | Nơi xử lý |
|---|---|---|
| Điểm dữ liệu đo trên feed của thiết bị | Cảm biến đó | `telemetry.save_telemetry_point()` |
| Tin `MAC\|pin\|RSSI\|thời gian chạy` trên feed `trang-thai` (firmware gửi mỗi 60 giây) | **Mọi thiết bị có `dia_chi_mac` trùng MAC**, kể cả quạt, máy nén; cập nhật thêm `dung_luong_pin` | `device_status.save_board_status()` |
| Tin `feed\|giá trị\|THANH_CONG` trên feed `phan-hoi` | Thiết bị điều khiển có `feed_key` đó | `device_status.save_control_value()` |

Cả hai cùng gọi `device_status.mark_devices_alive()`:

- Luôn cập nhật `thoi_gian_hoat_dong_lan_cuoi` (giữ giá trị mới hơn).
- Chỉ khi thời điểm tín hiệu **trong ngưỡng mất kết nối** mới đưa thiết bị `MAT_KET_NOI` về `HOAT_DONG`, đóng các cảnh báo loại 3 **không có rule** đang mở (`trang_thai_xu_ly = 'DA_XU_LY'`, `ma_nguoi_dung = NULL`, `ghi_chu_xu_ly = 'Thiết bị đã gửi dữ liệu trở lại'`) qua `alert_service`, rồi phát `device.status_changed` và `alert.resolved`. Điểm cũ lấy về khi đọc bù chỉ cập nhật thời gian, không làm thiết bị "sống lại" rồi bị đánh dấu mất kết nối ngay sau đó.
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
| `message.created` | `messages.py` | Tin nhắn (dạng như REST) | Có, qua kênh thông báo của người nhận |
| `message.confirmed` | `messages.py` | Tin nhắn (dạng như REST) | Có, qua kênh thông báo của người gửi |
| `device.created`, `device.updated`, `device.deactivated`, `device.activated` | `device_management.py` | `ma_thiet_bi`, `feed_key`, `ma_phong_kho`, `la_cam_bien`, `trang_thai_hoat_dong` (`device.updated` thêm `ma_phong_kho_cu`) | Có, qua WebSocket của phòng (cả phòng cũ khi chuyển phòng); `iot_gateway` cũng nghe |
| `device.command_executed` | `command_service.py` | `ma_thiet_bi`, `ma_phong_kho`, `gia_tri`, `ket_qua`, `ma_nguoi_dung`, `ma_lich_trinh`, `ma_rule` (đúng một khác `null`) | Có, qua WebSocket phòng |
| `device.state_changed` | `device_status.py` | `ma_thiet_bi`, `ma_phong_kho`, `gia_tri_dieu_khien`, `thoi_gian_cap_nhat` | Có, qua WebSocket phòng |
| `alert.created` | `alert_service.py` (gọi từ `device_monitor`, `command_service`, `rule_engine`) | Cảnh báo (dạng như `GET /api/alerts`, mục "Cảnh báo") | Có, qua WebSocket phòng và kênh thông báo |
| `alert.resolved` | `alert_service.py` (gọi từ `device_status`; `alerts.py` khi xử lý tay) | Cảnh báo, thêm `tu_dong` (`true`: hệ thống tự đóng) | Có, qua WebSocket phòng và kênh thông báo |
| `alert.escalated` | `alert_service.py` (gọi từ `device_monitor` khi tự leo thang; `alerts.py` khi leo thang tay) | Cảnh báo, thêm `tu_dong` | Có, qua WebSocket phòng và kênh thông báo |
| `device.battery_changed` | `device_status.py` | `ma_thiet_bi`, `pin_cu`, `pin_moi`, `thoi_gian_cap_nhat` | Chưa; `rule_engine` nghe để đánh giá rule pin |

`attendance.checked_in`, `attendance.checked_out` vẫn chỉ có trên EventBus, chưa đến trình duyệt.

## Hướng dẫn cho frontend

Chi tiết các thay đổi frontend cần làm theo nhiệm vụ 6, 10, 11, 14, 16, 17, 18, 20, 22 (đăng nhập, điều khiển, chấm công, sự kiện WebSocket mới, cảnh báo, nhật kí, màn hình quản lý thiết bị, rule, lịch tự động): `Frontend-guideline.md`.

Repo `fresh-food-storage-frontend` đã nối các API phòng, thiết bị và WebSocket. Cấu hình phía frontend (file `.env.local`, không commit):

```
VITE_API_BASE_URL=http://localhost:8000/api
VITE_WS_URL=ws://localhost:8000/api/ws/storage-rooms/{room_id}
VITE_WS_NOTIFICATIONS_URL=ws://localhost:8000/api/ws/notifications
```

- `VITE_API_BASE_URL` phải có `/api` ở cuối; thiếu thì mọi lệnh gọi trả 404.
- Đăng nhập bằng `POST /api/auth/login`, gửi `Authorization: Bearer <token>` ở mọi yêu cầu REST và `?token=` ở WebSocket. `VITE_DEV_USER_ID` (header `X-User-Id`) chỉ còn chạy khi backend đặt `AUTH_VIA_HEADER=true`.
- Mở frontend đúng địa chỉ có trong `CORS_ORIGINS` (`http://localhost:5173`, không dùng `127.0.0.1:5173`). CORS của backend cho phép mọi header (`allow_headers=["*"]`) nên header `Authorization` đi qua được.
- Sửa `.env.local` xong phải khởi động lại `npm run dev`.

Luồng màn hình và endpoint tương ứng:

| Màn hình (frontend) | Gọi |
|---|---|
| Đăng nhập | `POST /api/auth/login`, rồi `GET /api/users/me` |
| Thanh bên: danh sách phòng | `GET /api/storage-rooms` |
| Thanh bên: mở một phòng để xem thiết bị | `GET /api/storage-rooms/{room_id}/devices` |
| Dashboard phòng | `GET /api/storage-rooms/{room_id}/readings` (biểu đồ, giá trị hiện tại, ngưỡng) + `GET /api/storage-rooms/{room_id}/devices` (trạng thái) + WebSocket phòng (dữ liệu mới, trạng thái, thay đổi danh sách thiết bị) |
| Chi tiết thiết bị | `GET /api/devices/{device_id}`; với cảm biến thêm `GET /api/devices/{device_id}/readings` (lọc thời gian) |
| Điều khiển (trong chi tiết thiết bị điều khiển) | `POST /api/devices/{device_id}/commands`; trạng thái nút gạt từ `gia_tri_dieu_khien` và `device.state_changed`; khóa nút theo `duoc_dieu_khien` của `/users/me` |
| Cảnh báo của phòng | `GET /api/alerts?ma_phong_kho=&chi_dang_mo=true`; thông báo tức thời qua WebSocket (`alert.created`, `alert.escalated`, `alert.resolved`); chi tiết `GET /api/alerts/{id}`; leo thang, xử lý `PATCH /api/alerts/{id}`. Đường cũ `/storage-rooms/{room_id}/alerts` **không có** |
| Nhật kí (thao tác, cảnh báo, chấm công) | `GET /api/audit-logs/operations`, `GET /api/alerts`, `GET /api/attendance` |
| Quản lý nhân sự (chưa có màn hình) | `GET /api/roles`, `GET/POST /api/users`, `PUT/DELETE /api/users/{id}`, `PATCH /api/users/{id}/unlock` |
| Quản lý nhà kho, phòng kho (chưa có màn hình) | `GET/POST /api/warehouses`, `GET/PUT/DELETE /api/warehouses/{id}`, `POST /api/storage-rooms`, `GET/PUT/DELETE /api/storage-rooms/{id}` |
| Quản lý thiết bị (chưa có màn hình) | `GET /api/device-types` (chọn loại), `POST /api/devices`, `PUT /api/devices/{id}`, `DELETE /api/devices/{id}`, `PATCH /api/devices/{id}/activate`; danh sách có cả thiết bị đã ngừng: `GET /api/storage-rooms/{room_id}/devices?include_inactive=true` |
| Rule cảnh báo (chưa có màn hình) | `GET /api/rule-types`, `GET/POST /api/rules`, `GET/PUT/DELETE /api/rules/{id}`, `POST/DELETE /api/rules/{id}/devices[/{device_id}]` |
| Lịch tự động (chưa có màn hình) | `GET /api/schedule-types`, `GET/POST /api/schedules`, `GET/PUT/DELETE /api/schedules/{id}`, `POST/DELETE /api/schedules/{id}/devices[/{device_id}]` |
| Tin nhắn (chưa có màn hình) | `GET /api/messages/contacts` (chọn người nhận), `POST /api/messages`, `GET /api/messages?box=...` (tải lại khi nhận `message.created`, `message.confirmed` trên kênh thông báo), `PATCH .../receive` khi mở tin, `PATCH .../confirm` |
| Mọi trang sau khi đăng nhập | `WS /api/ws/notifications?token=` mở một lần: thông báo nổi (toast) cảnh báo, số cảnh báo, tin nhắn mới |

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

1. Đọc danh sách cảm biến từ CSDL, **đăng ký** topic MQTT `{AIO_USERNAME}/feeds/{feed_key}/json` cho từng feed, và topic của feed `trang-thai`, `phan-hoi`. Vẫn kết nối khi chưa có cảm biến nào.
2. **Đọc bù** qua REST từng feed, từ thời điểm mới nhất đã có trong CSDL. Đăng ký trước rồi mới đọc bù để không lỡ tin trong khoảng giữa.
3. **Nhận tức thời** qua MQTT. Tin của feed cảm biến đi vào `telemetry`, tin của feed `trang-thai` đi vào `device_status`, tin của feed `phan-hoi` đi vào `_on_feedback` (hai feed này không đọc bù, vì tin cũ không cho biết thiết bị đang sống hay lệnh nào đang chờ).

Khi đang chạy, sự kiện `device.created` / `device.activated` của một cảm biến làm `iot_gateway` đăng ký thêm topic và đọc bù feed đó (chạy nền); `device.deactivated` làm `iot_gateway` hủy topic. Thiết bị điều khiển không được nghe feed (không có dữ liệu đo); backend chỉ **gửi** lệnh lên feed của chúng (mục "Điều khiển thiết bị").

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
| `Bỏ qua phản hồi sai định dạng: ...` | Tin `phan-hoi` không đủ 3 phần `feed\|giá trị\|kết quả` |
| `Lỗi kết nối Adafruit IO (...), thử kết nối lại sau 5s...` | Lỗi bất kỳ trong vòng lặp; xem tên loại lỗi trong ngoặc |

Gửi dữ liệu thử: file `firmware/adafruit.http` (extension **REST Client**, đọc `AIO_USERNAME`/`AIO_KEY` từ `firmware/.env`) hoặc nút **Add Data** trên trang feed của io.adafruit.com. Hạn chế gửi dữ liệu thử lên feed thật: mọi điểm đều được lưu vĩnh viễn vào MySQL và hiện trên biểu đồ.

## Dữ liệu thời gian thực (WebSocket)

```
ws://<host>/api/ws/storage-rooms/{room_id}?token=<access_token>
```

- Bị từ chối khi thiếu token, token sai hoặc hết hạn, người dùng không tồn tại hoặc bị khóa, hoặc phòng ngoài phạm vi. `?user_id=` chỉ được nhận khi `AUTH_VIA_HEADER=true`. Backend từ chối trước khi bắt tay xong, nên trình duyệt báo mã đóng **1006** và log uvicorn ghi `403 [rejected]`.
- Danh sách thiết bị của phòng lấy từ CSDL lúc có người mở phòng (bỏ thiết bị `NGUNG_SU_DUNG`), sau đó **tự cập nhật** theo sự kiện `device.*`: thiết bị mới đăng ký, chuyển vào hoặc chuyển ra, ngừng hoặc dùng lại có hiệu lực ngay, không cần kết nối lại (nhiệm vụ 14.2).
- Các loại tin gửi xuống: `telemetry.created`, `device.status_changed`, `device.state_changed`, `device.command_executed`, `device.created`, `device.updated`, `device.deactivated`, `device.activated`, `alert.created`, `alert.escalated`, `alert.resolved`. Sự kiện `device.updated` khi chuyển phòng được gửi tới **cả phòng cũ và phòng mới**.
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

### Kênh thông báo theo người dùng (nhiệm vụ 18, UC08-A3)

```
ws://<host>/api/ws/notifications?token=<access_token>
```

WebSocket phòng chỉ tới người đang mở trang của phòng. Kênh này gắn với **người dùng**: frontend mở một lần sau khi đăng nhập và giữ suốt phiên, nên quản lý, chủ doanh nghiệp nhận cảnh báo dù đang ở trang nào.

| Sự kiện | Người nhận |
|---|---|
| `alert.created`, `alert.escalated`, `alert.resolved` | Mọi người đang xem được phòng của cảnh báo: chủ doanh nghiệp sở hữu nhà kho, quản lý phòng, nhân viên được phân công (cùng quy tắc với `get_room_ids()`) |
| `message.created` | Người nhận tin |
| `message.confirmed` | Người gửi tin |

- Xác thực, mã từ chối giống WebSocket phòng (thiếu token, token sai, tài khoản bị khóa: đóng trước khi bắt tay, trình duyệt báo 1006). Không có tham số phòng.
- Tin cùng dạng `{"event": ..., "data": {...}}`, dữ liệu giống hệt tin trên WebSocket phòng.
- Người nhận cảnh báo được tính lại từ CSDL ở **mỗi** sự kiện: đổi phân công, đổi người quản lý phòng hay khóa tài khoản có hiệu lực ngay với tin tiếp theo.
- Một người mở nhiều tab: tab nào cũng nhận.
- Người đang mở trang phòng nhận một cảnh báo qua **cả hai** kênh. Frontend chỉ hiện thông báo nổi từ kênh này; WebSocket phòng dùng để cập nhật dữ liệu của trang phòng (`Frontend-guideline.md`, mục 2).
- Chỉ trong ứng dụng; SMS, email, push là hướng phát triển.

### Kịch bản kiểm thử (đã chạy tay, đều đạt)

Mở `http://127.0.0.1:8000/docs`, F12 → Console, dán hàm trợ giúp:

```js
async function dangNhap(tk) {
  const r = await fetch("/api/auth/login", { method: "POST", headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ thong_tin_dang_nhap: tk, mat_khau: "Kho@12345" }) });
  return (await r.json()).access_token; // tài khoản bị khóa: undefined
}
function ketNoi(roomId, token, ten) {
  const url = `ws://127.0.0.1:8000/api/ws/storage-rooms/${roomId}` + (token ? `?token=${encodeURIComponent(token)}` : "");
  const ws = new WebSocket(url);
  ws.onopen = () => console.log(`[${ten}] ĐÃ KẾT NỐI`);
  ws.onmessage = (e) => console.log(`[${ten}] NHẬN:`, JSON.parse(e.data));
  ws.onclose = (e) => console.log(`[${ten}] ĐÓNG, code = ${e.code}`);
  return ws;
}
function thongBao(token, ten) {
  const ws = new WebSocket(`ws://127.0.0.1:8000/api/ws/notifications?token=${encodeURIComponent(token)}`);
  ws.onopen = () => console.log(`[${ten}] ĐÃ KẾT NỐI`);
  ws.onmessage = (e) => console.log(`[${ten}] NHẬN:`, JSON.parse(e.data));
  ws.onclose = (e) => console.log(`[${ten}] ĐÓNG, code = ${e.code}`);
  return ws;
}
```

| Ca | Lệnh | Gửi lên | Mong đợi |
|---|---|---|---|
| T1 | `t1 = ketNoi(1, await dangNhap("chu.an"), "T1")` | `a1-nhiet-do` | Kết nối được; nhận sự kiện của thiết bị 1 |
| T2 | `t2 = ketNoi(2, await dangNhap("chu.an"), "T2")` | `a1-nhiet-do` | Kết nối được; **không** nhận (thiết bị 1 thuộc phòng 1) |
| T3 | `ketNoi(1, await dangNhap("chu.binh"), "T3")` | – | Bị từ chối (phòng của chủ doanh nghiệp khác) |
| T4 | `ketNoi(3, await dangNhap("ql.cuong"), "T4")` | – | Bị từ chối (quản lý không phụ trách phòng 3) |
| T5 | `t5 = ketNoi(1, await dangNhap("nv.em"), "T5")` | `a1-ap-suat` | Nhân viên được phân công: nhận sự kiện của thiết bị 11 |
| T6 | `ketNoi(1, await dangNhap("nv.khoa"), ...)`, `ketNoi(1, "abc", ...)`, `ketNoi(1, null, ...)` | – | Cả ba bị từ chối (bị khóa, token sai, thiếu token) |
| T7 | `tk = await dangNhap("chu.an")`, `t7a = ketNoi(1, tk, "T7a")`, `t7b = ketNoi(1, tk, "T7b")` | `a1-do-am` | Cả hai cùng nhận |
| T8 | `t7a.close()` | `a1-do-am` | T7a đóng (mã 1005); T7b vẫn nhận; log uvicorn không lỗi |

Kịch bản nhiệm vụ 14.1–14.3 (ca 1–7, đã chạy) và 10, 17 (ca 8–11, chạy sau khi hoàn thiện), với `tk = await dangNhap("chu.an")`, `p1 = ketNoi(1, tk, "P1")`, `p2 = ketNoi(2, tk, "P2")`:

| # | Làm | Mong đợi |
|---|---|---|
| 1 | Đăng ký cảm biến vào phòng 2 | Log `Đã tạo feed`, `Bắt đầu nghe feed`; P2 nhận `device.created` |
| 2 | Add Data vào feed đó | P2 nhận `device.status_changed` (`HOAT_DONG`) và `telemetry.created` |
| 3 | `PUT /api/devices/{id}` chuyển sang phòng 1 | P1 và P2 cùng nhận `device.updated`; dữ liệu sau đó chỉ đến P1 |
| 4 | `DELETE` rồi `PATCH .../activate` | `Ngừng nghe feed` / `Bắt đầu nghe feed`; điểm gửi lúc bị ngừng được đọc bù khi dùng lại |
| 5 | Gửi `MAC\|pin\|RSSI\|thời gian chạy` lên `trang-thai` (mục A7 `firmware/adafruit.http`) | Mọi thiết bị cùng MAC có pin mới, `HOAT_DONG`; MAC lạ hoặc tin sai chỉ ghi log |
| 6 | Ngừng gửi `trang-thai` quá ngưỡng | Quạt (thiết bị điều khiển) chuyển `MAT_KET_NOI`, có cảnh báo loại 3 |
| 7 | Tắt backend, gửi điểm, chờ quá ngưỡng, bật lại | Điểm được đọc bù nhưng thiết bị vẫn `MAT_KET_NOI` |
| 8 | Ca 6, xem P1 | P1 nhận `alert.created` (`ma_canh_bao` 3, có `noi_dung`); gửi lại `trang-thai` thì nhận `alert.resolved` |
| 9 | `POST /api/devices/{quạt}/commands` `{"gia_tri": 1}`, rồi chạy A6 `"<feed>\|1\|THANH_CONG"` | API trả 200; P1 nhận `device.state_changed` (`gia_tri_dieu_khien: 1`) và `device.command_executed`; `NhatKiThaoTac` có một dòng `THANH_CONG` |
| 10 | Như ca 9 nhưng không chạy A6 | 504; nhật kí `HET_THOI_GIAN`; P1 nhận `alert.created` loại 4. Chạy A6 sau đó: `device.state_changed` và `alert.resolved` |
| 11 | Nhân viên `nv.em` giao ca rồi gửi lệnh | 403; **không** có dòng nhật kí mới; `/users/me` có `duoc_dieu_khien: false`. Nhận ca lại thì gửi được |

Kịch bản nhiệm vụ 18, 20 (nạp lại dữ liệu mẫu trước):

| # | Làm | Mong đợi |
|---|---|---|
| 12 | `nv.em`: `GET /api/audit-logs/operations`; `?tac_nhan=RULE` | `total` 5, chỉ phòng 1, 2; 1 dòng, `ten_tac_nhan` "Bật quạt khi quá nóng" |
| 13 | `ql.cuong`: `?ma_nguoi_dung=5`; `?ma_nguoi_dung=4` | 1 dòng; 404 |
| 14 | `ql.dung`: `GET /api/alerts/4` | `noi_dung` "Máy nén A3 không phản hồi lệnh Đặt giá trị…", `lenh_lien_quan` có lệnh `HET_THOI_GIAN` |
| 15 | `ql.cuong`: `GET /api/alerts/2` | `lenh_lien_quan` là lệnh bật Quạt A2 của rule 5 |
| 16 | `ql.dung` (chưa nhận ca): `PATCH /api/alerts/3` xử lý | 403 `Check in before handling alerts`; nhận ca rồi gửi lại thì 200 |
| 17 | `nv.em`: `PATCH /api/alerts/5` `{"trang_thai_xu_ly":"DA_LEO_THANG"}` hai lần | 200 rồi 409; P1 nhận `alert.escalated` (`tu_dong: false`) |
| 18 | `ql.cuong`: xử lý cảnh báo 5 không ghi chú; có ghi chú | 422; 200, `ma_nguoi_xu_ly` 3, P1 nhận `alert.resolved` |
| 19 | Đặt `ALERT_ESCALATE_MINUTES=1`, khởi động lại backend, chờ 1–2 phút | Cảnh báo `CHUA_XU_LY` thành `DA_LEO_THANG`, có `alert.escalated` (`tu_dong: true`) |

Kịch bản kênh thông báo, sau khi mở:

```js
an = thongBao(await dangNhap("chu.an"), "chu.an");
cuong = thongBao(await dangNhap("ql.cuong"), "ql.cuong");
dung = thongBao(await dangNhap("ql.dung"), "ql.dung");
binh = thongBao(await dangNhap("chu.binh"), "chu.binh");
```

| # | Làm | Mong đợi |
|---|---|---|
| 20 | `thongBao("abc", "x")`, `thongBao(await dangNhap("nv.khoa"), "khoa")` | Cả hai bị từ chối (1006) |
| 21 | `nv.em` (đang trong ca) leo thang cảnh báo 5 (phòng 1) | `chu.an`, `ql.cuong` nhận `alert.escalated`; `ql.dung`, `chu.binh` **không** nhận |
| 22 | Ca 19 (tự leo thang) | `chu.an` nhận mọi cảnh báo phòng 1–3 (`tu_dong: true`); `ql.dung` chỉ nhận cảnh báo phòng 3 |
| 23 | `chu.an` gửi tin cho `ql.dung` (`POST /api/messages`, `ma_nguoi_nhan: 4`); `ql.dung` xác nhận | `ql.dung` nhận `message.created`; `chu.an` nhận `message.confirmed` |
| 24 | Mở thêm `cuong2 = thongBao(...)` cùng tài khoản `ql.cuong`, lặp ca 21 với cảnh báo khác | Cả hai tab nhận |

Để thử nhanh ca 6, 7, 8, tạm hạ ngưỡng: `UPDATE RuleEngine SET gioi_han_tren = 60 WHERE nguon_du_lieu = 'MAT_KET_NOI';`, thử xong trả về `300`.

## Migration liên quan đến backend

Toàn bộ migration nằm ở `database/migration/` (xem README gốc). Các migration backend phụ thuộc trực tiếp:

| Migration | Nội dung | Dùng ở |
|---|---|---|
| V4 | `UNIQUE(ma_thiet_bi, thoi_gian_ghi)` trên `BangGhiDuLieu` | Chống trùng trong `telemetry.py` |
| V5 | Rule mất kết nối (ngưỡng mất kết nối, đơn vị giây, mặc định 300; từ V8 nhận biết bằng `nguon_du_lieu = 'MAT_KET_NOI'`); nới CHECK cho cảnh báo loại 3 | `device_monitor.py`, `telemetry.py` |
| V6 | Định nghĩa lại CHECK `NhatKiCanhBao_chk_DaXuLy_NguoiXuLy` theo `ma_rule`: cảnh báo không có rule được đóng mà không có người xử lý | `telemetry.py` tự đóng cảnh báo mất kết nối, `device_status` đóng cảnh báo loại 4 |
| V7 | Trigger `NhatKiThaoTac_BI_luu_vet_du_lieu` chỉ lấy `thong_so_goc` từ lệnh `THANH_CONG` gần nhất (không thêm cột: giá trị điều khiển hiện tại nằm trong `BangGhiDuLieu`) | `command_service.py` |
| V8 | `RuleEngine`: `nguon_du_lieu`, `ma_phan_loai_thiet_bi` (FK), `ma_xu_ly_tren`, `ma_xu_ly_duoi` thay `ma_xu_ly`; `LichTrinhTuDong`: giờ `TIME` (giờ Việt Nam), `thoi_gian_trong_tuan`, `ma_xu_ly_bat_dau`, `ma_xu_ly_ket_thuc` thay `ma_xu_ly`; `NhatKiCanhBao`: `nguong_canh_bao`, UNIQUE theo (thiết bị, rule, loại, đang mở); trigger gắn đúng loại thiết bị | `rule_engine.py`, `rules.py`, `schedule_engine.py`, `schedules.py`, `alert_service.py`, `device_monitor.py`, `storage_rooms.py`, `devices.py` |
| V9 | `la_mau` cho `RuleEngine`, `LichTrinhTuDong` (rule 1–7, rule mất kết nối, lịch 1–2 là mẫu chuẩn) | `rules.py`, `schedules.py` |
| V10 | `NhatKiThaoTac`: giá trị `BO_QUA` cho `ket_qua_thao_tac`, cột `ghi_chu`; CHECK: `BO_QUA` phải có `ghi_chu` và chỉ do lịch ghi | `schedule_engine.py`, `audit_logs.py` |

Không sửa migration đã chạy; thay đổi cấu trúc mới luôn thêm file `V<n>__...sql` mới, tên có **hai** dấu gạch dưới sau số phiên bản (`V10__ghi_...sql`); một dấu thì Flyway bỏ qua file. Kiểm thử ràng buộc: `database/tests/kiem_thu_rang_buoc.sql` (98 ca, chạy trên `DADN261_test` bằng tài khoản migration, mục "Xử lý sự cố" có lệnh). Sau V6, ca kiểm thử ràng buộc nào mong đợi lỗi 3819 cho cảnh báo **không có rule** đã xử lý mà thiếu người xử lý cần đổi sang cảnh báo có rule.

## Quy ước

- **Tiếng Anh:** đường dẫn (chữ thường, nối bằng `-`), tên file, hàm, lớp, tag, thông báo lỗi.
- **Tiếng Việt:** trường JSON, trùng tên cột CSDL (`ma_phong_kho`, `gia_tri_thong_so`…). Trường tính toán đặt cùng kiểu (`so_luong_thiet_bi`, `ds_ma_phong_kho`).
- **Mỗi file nghiệp vụ** có một router với `prefix="/api"` và một tag riêng.
- **Thời gian:** CSDL lưu UTC; REST và WebSocket đều trả dạng `...+00:00`, frontend tự đổi sang giờ Việt Nam. Xem giờ Việt Nam trong Workbench: `CONVERT_TZ(thoi_gian_ghi, '+00:00', '+07:00')`.
- **Khoảng thời gian:** `start <= thoi_gian_ghi <= end` (gồm cả hai mốc) ở mọi endpoint bản ghi.
- **Cảm biến và thiết bị điều khiển:** thiết bị có `don_vi_do` khác `null` là cảm biến; `null` là thiết bị điều khiển. `BangGhiDuLieu` chứa **số đo** của cảm biến và **giá trị điều khiển đã được bo mạch xác nhận** (1/0) của thiết bị điều khiển. Truy vấn nào cần "dữ liệu đo" (biểu đồ, rule, báo cáo môi trường) phải lọc theo cảm biến, như dashboard phòng đang làm; không phát `telemetry.created` cho giá trị điều khiển.
- **SQL:** giá trị luôn truyền qua tham số `:ten`, không ghép chuỗi (chống SQL injection). Chỉ ghép thêm các đoạn SQL cố định viết sẵn trong code (kể cả tên cột trong `UPDATE`, lấy từ trường của model). Danh sách cho `IN` dùng `bindparam(..., expanding=True)`. Kiểm tra rỗng bằng `IS NULL`/`IS NOT NULL`, so sánh giá trị bằng `=`/`<>`.
- **Phạm vi:** mọi endpoint lọc dữ liệu qua `get_room_ids()` (hoặc hàm suy ra từ đó: cấp dưới, nhà kho, liên hệ). Ngoài phạm vi trả 404, không trả 403, để không lộ dữ liệu của tổ chức khác. 403 chỉ dùng khi đối tượng nằm trong phạm vi nhưng vai trò không được thao tác.
- **Cập nhật một phần (`PUT`):** trường không gửi hoặc gửi `null` nghĩa là không đổi.
- **Sự kiện EventBus** đặt tên `<đối tượng>.<hành động>` (`telemetry.created`, `message.confirmed`), dữ liệu cùng dạng JSON với REST.
- **Bắt lỗi chung `Exception`** chỉ ở nơi cố ý (vòng kết nối lại, EventBus, gửi WebSocket), kèm `# noqa: BLE001` và lý do.

## Kiểm tra nhanh (dữ liệu mẫu)

Mọi tài khoản mẫu có mật khẩu `Kho@12345`. Đăng nhập trên `/docs` rồi bấm **Authorize** (mục "Đăng nhập và xác thực").

| Mã | Tài khoản | Vai trò | Phòng truy cập được |
|---|---|---|---|
| 1 | chu.an | Chủ doanh nghiệp | 1, 2, 3 |
| 2 | chu.binh | Chủ doanh nghiệp | 4 |
| 3 | ql.cuong | Quản lý kho | 1, 2 |
| 5 | nv.em | Nhân viên vận hành | 1, 2 |
| 10 | nv.khoa | Bị khóa | – (đăng nhập 403) |

Ví dụ (cột đầu là mã người dùng đăng nhập):

| Người gọi | Gọi | Mong đợi |
|---|---|---|
| 1 | `GET /api/storage-rooms/1/readings` | Cảm biến 1, 2, 11 của phòng 1, mỗi cảm biến có `nguong` và `ban_ghi` 24 giờ |
| 1 | `GET /api/storage-rooms/1/devices` | Thiết bị 1, 2, 3, 11, 12 (không có thiết bị 10 đã ngừng sử dụng) |
| 1 | `GET /api/devices/12` | Quạt A1: `don_vi_do: null`; `gia_tri_dieu_khien`, `ban_ghi_moi_nhat` là `null` cho tới khi bo mạch phản hồi lần đầu |
| 1 | `GET /api/devices/3/readings` | Lịch sử bật/tắt của máy nén (rỗng nếu bo mạch chưa phản hồi lần nào) |
| 1 | `GET /api/storage-rooms/4/readings` | 404 (phòng của chủ doanh nghiệp khác) |
| 1 | `GET /api/messages/contacts` | Người của tổ chức `chu.an`, không có 1 và không có 2 |
| 5 | `GET /api/messages/contacts` | Có 1 và 3; không có 2 |
| 5 | `POST /api/messages` gửi cho 2 | 404 `Recipient not found` |
| 3 | `POST /api/users/5/reset-password` | 403 (quản lý không đặt lại mật khẩu cho người khác) |
| 1 | `GET /api/warehouses` | Chỉ các kho của `chu.an` |
| 5 | `GET /api/users` | 403 |
| 1 | `GET /api/device-types` | Danh sách loại, có `la_cam_bien` |
| 1 | `POST /api/devices` với `feed_key` `a1-nhiet-do` | 409 (đã có) |
| 1 | `POST /api/devices` không có `dia_chi_mac` | 422 |
| 3 | `POST /api/devices` | 403 (chỉ chủ doanh nghiệp) |
| 1 | `DELETE /api/storage-rooms/1` | 409 (phòng còn thiết bị) |
| – | `GET /api/users/me` không có token | 401 `Not authenticated` |
| 1 | `POST /api/devices/1/commands` (cảm biến) | 422 |
| 5 | `POST /api/devices/{quạt A1}/commands` khi chưa nhận ca | 403 `Check in before controlling devices` |
| 5 | `POST /api/attendance/check-in` hai lần | 201 rồi 409 |
| 1 | `POST /api/attendance/check-in` | 403 (chủ doanh nghiệp không chấm công) |
| 3 | `POST /api/devices/{quạt A1}/commands` sau khi giao ca | 403 (quản lý kho cũng cần đang trong ca) |
| 3 | `GET /api/attendance?ma_nguoi_dung=9` | 404 (nhân viên của tổ chức khác) |
| 5 | `GET /api/alerts?chi_dang_mo=true` | Cảnh báo chưa xử lý của phòng 1, 2 |
| 5 | `GET /api/alerts/4` | 404 (phòng 3) |
| 5 | `GET /api/audit-logs/operations?ma_nguoi_dung=3` | 404 (quản lý không phải cấp dưới) |
| 3 | `PATCH /api/alerts/5` `{"trang_thai_xu_ly":"DA_XU_LY"}` | 422 (thiếu `ghi_chu_xu_ly`) |
| 5 | `GET /api/rules` | Rule mẫu 1–7 (`la_mau: true`, `duoc_sua: false`), không có rule mất kết nối |
| 5 | `POST /api/rules` | 403 (nhân viên không quản lý rule) |
| 3 | `PUT /api/rules/1` | 403 (mẫu chuẩn chỉ đọc) |
| 3 | `POST /api/rules/3/devices` `{"ma_thiet_bi": 1}` (rule độ ẩm cho cảm biến nhiệt độ) | 422 |
| 1 | `GET /api/schedules/2` | Lịch 2: `22:00`–`06:00`, `qua_dem: true`, cả tuần, Quạt A2 |
| 3 | `POST /api/schedules` cho thiết bị 6, `05:00`–`07:00` | 409 (trùng lịch 2) |
| 3 | `POST /api/schedules` cho thiết bị 1 (cảm biến) | 422 |

Thiết bị thật đang dùng feed `a1-nhiet-do` (thiết bị 1), `a1-do-am` (2), `a1-ap-suat` (11). Các feed `a2-*`, `a3-*`, `b1-*` chỉ có trong dữ liệu mẫu.

## Hạn chế hiện tại

- **Trạng thái thiết bị điều khiển phụ thuộc feed `trang-thai`** (và `phan-hoi`): bo mạch phải gửi tin đều đặn (ít nhất một lần trong ngưỡng 300 giây) và `dia_chi_mac` phải trùng MAC bo mạch gửi lên; nếu không, quạt, máy nén sẽ hiện `MAT_KET_NOI` và không nhận lệnh.
- **Thiết bị chưa từng có tín hiệu** (`thoi_gian_hoat_dong_lan_cuoi = NULL`) ở `MAT_KET_NOI` và không bị `device_monitor` tạo cảnh báo.
- **Điểm gửi lùi giờ trước điểm mới nhất đã lưu không vào CSDL** (mục "Thu nhận dữ liệu").
- **Một lỗi CSDL khi lưu một điểm làm ngắt và kết nối lại toàn bộ phần thu nhận** (thiết kế từ nhiệm vụ 8), ví dụ khi chưa migrate V5, V6.
- **Ngừng sử dụng thiết bị không xóa feed trên Adafruit IO**; feed vẫn tính vào hạn mức 10 feed.
- **Thông báo lỗi của API phòng kho** (`storage_rooms.py`, phần tạo, sửa, xóa) còn tiếng Việt, chưa theo quy ước tiếng Anh.
- **Tài khoản mới chưa gán phòng** không hiện với chủ doanh nghiệp và không nhắn tin được cho tới khi được gán phòng.
- **Token trong địa chỉ WebSocket** (`?token=`) xuất hiện trong log truy cập của uvicorn.
- **Kết nối WebSocket đang mở không bị đóng** khi token hết hạn hoặc tài khoản vừa bị khóa, cho tới khi kết nối lại. Riêng cảnh báo trên kênh thông báo thì không còn gửi tới tài khoản vừa bị khóa (người nhận tính lại ở mỗi sự kiện).
- **Chưa có refresh token, chưa giới hạn số lần đăng nhập sai** (điểm cần quyết định 8).
- **Xác nhận lệnh là lời bo mạch tự báo**: backend không đo được quạt có quay thật. Hết thời gian chờ không có nghĩa là thiết bị chưa đổi (bo mạch có thể đã làm nhưng phản hồi trễ).
- **Lệnh đang chờ nằm trong bộ nhớ**: khởi động lại backend giữa lúc chờ làm yêu cầu đó lỗi; phản hồi đến sau chỉ cập nhật giá trị hiện tại.
- **Mỗi thiết bị chỉ một lệnh chờ**; chỉ nhận giá trị 0/1 (quạt MOSFET 0–100 để sau).
- **Hai phản hồi khác giá trị trong cùng một giây** của một thiết bị chỉ giữ giá trị sau (`UNIQUE(ma_thiet_bi, thoi_gian_ghi)` của V4); giá trị hiện tại vẫn đúng, lịch sử thiếu một lần đổi.
- **Thông báo chỉ tới người đang mở ứng dụng** (kênh thông báo không lưu tin chờ): người đăng nhập sau đó xem cảnh báo, tin nhắn bằng REST. Cảnh báo chỉ hiện trong ứng dụng; SMS, email, push là hướng phát triển.
- **Kênh thông báo gửi mọi `alert.*` cho cả nhân viên được phân công**, không riêng quản lý, chủ doanh nghiệp; frontend tự chọn cách hiện theo vai trò (ví dụ `alert.escalated` nổi bật với quản lý).
- **Nội dung cảnh báo dựng lại khi đọc**: cảnh báo mất kết nối đã đóng (thiết bị đã gửi lại) hiện "không gửi dữ liệu từ chưa rõ", vì thời gian hoạt động lần cuối đã đổi.
- **Nhật kí thao tác, cảnh báo đi theo phòng hiện tại của thiết bị**: chuyển thiết bị sang phòng khác thì lịch sử hiện ở phòng mới.
- **Lệnh liên quan của cảnh báo theo rule** dựa vào quy ước với rule engine: lệnh ghi `ma_rule`, rule gắn với cảm biến qua `ThietLapRule`, lệnh gửi trong vòng 1 phút trước lúc phát cảnh báo hoặc sau đó.
- **Rule và lịch không phân xử với nhau:** hai rule gửi lệnh ngược nhau tới một thiết bị thì cả hai lệnh đều được gửi; rule và lịch cùng điều khiển một thiết bị chỉ được nhắc trong `canh_bao_cau_hinh` khi cấu hình.
- **Rule gửi lại lệnh ở mỗi điểm đo** khi thiết bị không phản hồi mà số đo vẫn vượt ngưỡng (chưa có thời gian chờ giữa hai lần gửi).
- **Rule không đánh giá điểm đo đọc bù** khi backend tắt; chỉ xét điểm đo còn mới.
- **Lịch: lệnh `HET_THOI_GIAN` / `THAT_BAI` không gửi lại** (mốc bắt đầu cũng như kết thúc, giống QoS 1); sau lệnh bắt đầu không thành công, `KHOI_PHUC` ghi `BO_QUA`.
- **Lịch: mốc bắt đầu không chạy được suốt khung giờ** (backend tắt, thiết bị mất kết nối) thì cả hai mốc của lần đó bị bỏ, không có dòng nhật kí nào; lần thử bị chặn chỉ in ra log.
- **Lịch: gỡ thiết bị giữa khung giờ** thì mốc kết thúc không chạy cho thiết bị đó.
- **Lịch theo UTC+7 cố định**, chưa có múi giờ khác; chỉ lịch ghi `BO_QUA` (rule không ghi lần bỏ qua, để nhật kí không phình nhanh).
- **Mật khẩu dài hơn 72 byte** làm tạo tài khoản (`users.py`) trả 500 (giới hạn của bcrypt); đăng nhập không bị ảnh hưởng.

## Việc tiếp theo

- Nhiệm vụ 12.1: gom kiểm tra phạm vi, quyền đang rải ở từng file (`get_room_ids`, `_require_manage`, `_editable`…) vào một module `access.py`.
- Gộp migration V1–V10 thành V1 (bảng), V2 (trigger), V3 (danh mục, mẫu chuẩn) khi CSDL chỉ còn dữ liệu thử; mọi máy chạy lại `docker compose down -v`, migrate, nạp dữ liệu mẫu; sửa bộ kiểm thử ràng buộc.
- Bật LED, còi qua feed `canh-bao` khi rule phát cảnh báo.
- Frontend: đăng nhập, điều khiển, cảnh báo, kênh thông báo, nhật kí, trang rule, trang lịch (`Frontend-guideline.md`).
- Firmware: phản hồi lệnh trên `phan-hoi` (`Firmware-guideline.md`, mục 5).
- Nhiệm vụ 7.1: tái cấu trúc `iot_gateway.py` thành `app/iot/` theo mẫu Adapter (`IoTAdapter`, `AdafruitAdapter`, `FakeAdapter`, chọn qua `IOT_PROVIDER`).
- Nhiệm vụ 23.1: API tổng kết dữ liệu theo khoảng (series) cho báo cáo của chủ doanh nghiệp và quản lý kho.
- Nhiệm vụ 27.1: kiểm thử tự động phần thu nhận và thời gian thực.
- Nhiệm vụ 30.1: chuẩn bị dữ liệu demo (xóa bản ghi kiểm thử, thống nhất rule phòng 1 với môi trường thật).

## Xử lý sự cố

| Triệu chứng | Nguyên nhân | Cách xử lý |
|---|---|---|
| `uvicorn is not recognized` | Chạy ở sai thư mục hoặc chưa kích hoạt venv | `cd backend`, `.\venv\Scripts\activate`, chạy lại |
| `Fatal error in launcher: Unable to create process using ...\venv\Scripts\python.exe` | Đã đổi tên hoặc di chuyển thư mục dự án; file `.exe` trong venv lưu đường dẫn cũ | Tạm thời: `python -m uvicorn app.main:app --reload`. Triệt để: xóa `venv`, tạo lại bằng `py -3.12 -m venv venv`, cài lại `requirements-dev.txt` |
| `ModuleNotFoundError: No module named 'apscheduler'` (hoặc `'bcrypt'`) | Chưa cài lại thư viện sau khi pull module giai đoạn 2 | `pip install -r requirements-dev.txt`; nếu `requirements.txt` chưa có thì thêm `apscheduler>=3.10,<4` và `bcrypt` |
| `ValidationError ... jwt_secret_key Field required` khi khởi động | `backend/.env` thiếu `JWT_SECRET_KEY`, hoặc chưa lưu file | Thêm khóa (mục "Cài đặt và chạy"), lưu file, chạy lại trong `backend/` |
| `jwt_secret_key String should have at least 32 characters` | Khóa quá ngắn | Tạo lại bằng `secrets.token_urlsafe(48)` |
| Đăng nhập tài khoản mẫu trả 401 dù đúng `Kho@12345` | CSDL nạp `du_lieu_mau.sql` bản cũ có chuỗi băm sai | `UPDATE NguoiDung SET mat_khau = '<chuỗi băm trong du_lieu_mau.sql hiện tại>' WHERE ma_nguoi_dung BETWEEN 1 AND 10;` |
| Mọi API trả 401 `Not authenticated` | Không gửi `Authorization: Bearer`, hoặc frontend còn dùng `X-User-Id` khi `AUTH_VIA_HEADER=false` | Đăng nhập lấy token; tạm đặt `AUTH_VIA_HEADER=true` trong lúc chuyển đổi |
| 401 `Invalid or expired token` | Token hết hạn, hoặc khóa `JWT_SECRET_KEY` vừa đổi | Đăng nhập lại |
| Gửi lệnh trả 504 | Bo mạch không gửi `phan-hoi`, sai định dạng, hoặc sai giá trị | Xem feed `phan-hoi` trên io.adafruit.com; log `Bỏ qua phản hồi sai định dạng`; định dạng ở `Firmware-guideline.md` mục 5 |
| Gửi lệnh trả 503 | Backend chưa kết nối Adafruit IO | Xem log `Đã kết nối Adafruit IO`; kiểm tra `AIO_USERNAME`, `AIO_KEY` |
| Gửi lệnh trả 409 `Device is MAT_KET_NOI` | Bo mạch không gửi `trang-thai` hoặc sai MAC | Như dòng "Quạt, máy nén hiện `MAT_KET_NOI`" |
| Nhân viên vận hành, quản lý kho gửi lệnh trả 403 `Check in before ...` (hoặc xử lý cảnh báo trả `Check in before handling alerts`) | Chưa có ca đang mở | `POST /api/attendance/check-in` |
| Xử lý cảnh báo trả 422 | Thiếu `ghi_chu_xu_ly`, hoặc gửi trạng thái `CHUA_XU_LY` | Gửi ghi chú; chỉ dùng `DA_LEO_THANG` hoặc `DA_XU_LY` |
| Quản lý, chủ doanh nghiệp không nhận thông báo cảnh báo | Frontend chưa mở `/api/ws/notifications`, hoặc người đó không xem được phòng của cảnh báo | Kiểm tra tab Network → WS; kiểm tra `ds_ma_phong_kho` ở `/users/me` |
| Cảnh báo không tự leo thang | `ALERT_ESCALATE_MINUTES=0`, hoặc chưa đủ số phút | Kiểm tra `backend/.env`; khởi động lại backend sau khi đổi |
| Giao ca trả 500, log có `3819` `NhatKiChamCong_chk_ThoiGianGiaoCa_ThoiGianNhanCa` | Giờ nhận ca trong CSDL ở tương lai so với giờ UTC: MySQL không chạy UTC mà `du_lieu_mau.sql` dùng `NOW()` | Chạy MySQL bằng Docker Compose (mặc định UTC), hoặc đổi `SET @t0 = NOW();` thành `UTC_TIMESTAMP()` trong file dữ liệu mẫu rồi nạp lại |
| `NotImplementedError` (`add_reader`) ở phần Adafruit | Windows, chạy uvicorn không có `--reload` | Thêm `--reload` hoặc dùng `python dev_server.py` |
| Log lặp lại `Lỗi kết nối Adafruit IO (OperationalError...)` kèm `3819` / `Check constraint ... is violated` | CSDL chưa migrate V5, V6; đóng cảnh báo mất kết nối bị từ chối | `docker compose run --rm flyway migrate`, kiểm tra `flyway info` có V5, V6 `Success` |
| Thiết bị vừa đăng ký ở `MAT_KET_NOI` mãi, không có bản ghi | Bo mạch chưa gửi lên đúng `feed_key`; hoặc phần thu nhận đang kết nối lại liên tục vì lỗi khác | Xem log có `Bắt đầu nghe feed ...` và `Nhận ...`; kiểm tra trang feed trên Adafruit có điểm mới |
| Quạt, máy nén hiện `MAT_KET_NOI` dù bo mạch đang chạy | Bo mạch không gửi `trang-thai`, `dia_chi_mac` để trống, hoặc không trùng MAC bo mạch gửi lên. Khi kiểm thử không có bo mạch, chạy A7 định kỳ | Xem log `Trạng thái bo mạch ...` hay `Bỏ qua trạng thái của bo mạch chưa đăng ký`; sửa MAC bằng `PUT /api/devices/{id}` |
| Đăng ký thiết bị trả 409 `Adafruit IO feed limit reached` | Tài khoản đã đủ hạn mức feed | Xóa feed thử hoặc feed của thiết bị đã ngừng trên io.adafruit.com |
| Đăng ký thiết bị trả 502 | Backend không gọi được Adafruit IO (mạng, khóa sai) | Kiểm tra `AIO_USERNAME`, `AIO_KEY`, kết nối mạng |
| Uvicorn báo `ModuleNotFoundError: No module named 'app'` | Chạy uvicorn ngoài thư mục `backend/` | `cd backend` rồi chạy lại, hoặc thêm `--app-dir backend` |
| Xóa phòng kho trả 409 | Phòng còn thiết bị (kể cả đã ngừng sử dụng) hoặc nhân viên được phân công | Chuyển thiết bị sang phòng khác (`PUT /api/devices/{id}`), gỡ phân công nhân viên |
| `GET /api/users/me` trả 422 | Router `users` gắn trước `auth` trong `main.py` | Gắn router `auth` trước `users` |
| Chủ doanh nghiệp không thấy tài khoản vừa tạo trong `GET /api/users` | Tài khoản chưa được gán phòng nên chưa là cấp dưới | Gán phòng (`ds_ma_phong_kho` cho nhân viên, `ma_nguoi_quan_ly` của phòng cho quản lý) |
| Gửi tin nhắn trả 404 `Recipient not found` dù người nhận tồn tại | Người nhận khác tổ chức hoặc chưa có phòng nào | Kiểm tra `GET /api/messages/contacts` của người gửi |
| Frontend nhận 404 ở `/storage-rooms/...` | Thiếu `/api` trong `VITE_API_BASE_URL` | Sửa `.env.local`, khởi động lại `npm run dev` |
| Frontend nhận 401 ở mọi API | Chưa đăng nhập hoặc token hết hạn | Đăng nhập lại (`Frontend-guideline.md`, mục 1) |
| Trình duyệt báo lỗi CORS | Mở frontend bằng địa chỉ không có trong `CORS_ORIGINS` | Mở `http://localhost:5173` hoặc thêm địa chỉ vào `CORS_ORIGINS` |
| Dashboard phòng không có bản ghi dù CSDL có | Dashboard chỉ lấy 24 giờ gần nhất; dữ liệu thử cũ hơn | Gửi dữ liệu mới, hoặc xem trang chi tiết thiết bị với khoảng thời gian dài hơn |
| `flyway info` không có migration vừa thêm, kèm gợi ý `validateMigrationNaming` | Tên file chỉ có một dấu `_` sau số phiên bản | Đổi tên thành `V<n>__...sql` (hai dấu `_`), chạy lại `migrate` |
| `/api/rules` hoặc `/api/schedules` trả 500, log có `Unknown column 'la_mau'` (hoặc `ghi_chu`) | CSDL chưa migrate V9 (V10) | `docker compose run --rm flyway migrate`, kiểm tra `flyway info` |
| `flyway migrate` báo `Validate failed: Detected failed migration to version N` | Lần chạy trước lỗi giữa chừng; MySQL không hoàn tác `ALTER TABLE` nên phần đã chạy vẫn còn | Xem bảng bằng `SHOW CREATE TABLE`, gỡ phần đã chạy (hoặc chạy nốt phần còn lại nếu backend đã ghi dữ liệu theo cấu trúc mới), rồi `flyway repair` và `migrate`. Tắt backend trước khi migrate |
| Chạy `docker compose exec mysql sh -c 'mysql ... -e "SQL có dấu cách"'` trong PowerShell báo `ERROR 1064 ... near ''` | Windows PowerShell 5.1 làm rơi dấu `"` bên trong chuỗi `'...'` | Mở dấu nhắc `mysql>` bằng `docker compose exec mysql sh -c 'mysql -u"$MYSQL_MIGRATION_USER" -p"$MYSQL_MIGRATION_PASSWORD" "$MYSQL_DATABASE"'` rồi gõ SQL ở đó |
| Chạy kiểm thử ràng buộc | – | `docker compose run --rm -e FLYWAY_URL="jdbc:mysql://mysql:3306/DADN261_test?allowPublicKeyRetrieval=true" flyway migrate`, rồi `docker compose cp database/tests/kiem_thu_rang_buoc.sql mysql:/tmp/kt.sql` và `docker compose exec mysql sh -c 'mysql --default-character-set=utf8mb4 -t -u"$MYSQL_MIGRATION_USER" -p"$MYSQL_MIGRATION_PASSWORD" < /tmp/kt.sql \| head -12'`; mong đợi `ĐẠT \| 98` |
| Lịch không chạy đúng giờ | Giờ lịch là giờ Việt Nam, ngày tính theo giờ bắt đầu; hoặc thiết bị `MAT_KET_NOI` (log `Lịch …: thiết bị … chưa nhận lệnh`) | Kiểm tra `lan_bat_dau_tiep_theo` ở `GET /api/schedules/{id}`, trạng thái thiết bị; xem nhật kí thao tác lọc `tac_nhan=LICH_TRINH` |
| Rule không bật quạt dù vượt ngưỡng | Quạt không gắn cùng rule, khác phòng cảm biến, đang `MAT_KET_NOI`, hoặc đã ở đúng giá trị | Xem `canh_bao_cau_hinh` khi gắn, `GET /api/rules/{id}`; log `Rule …: lệnh … không thành công` |
| Workbench không thấy bản ghi mới nhất | Câu `SELECT *` không có `ORDER BY` bị cắt ở "Limit to 1000 rows"; giờ trong CSDL là UTC | Dùng `ORDER BY thoi_gian_ghi DESC` và `CONVERT_TZ(thoi_gian_ghi, '+00:00', '+07:00')` |
| Thiếu một đoạn bản ghi trong CSDL | Adafruit trả `429` (vượt 30 điểm/phút trên cả tài khoản) hoặc nguồn gửi bị gián đoạn | Kiểm tra trang feed trên io.adafruit.com; nếu Adafruit có điểm mà CSDL không có, xem log đọc bù của backend |
