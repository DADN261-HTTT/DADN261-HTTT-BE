# Rà soát và tài liệu hóa Design Pattern (Nhiệm vụ 26)

Hệ thống theo kiến trúc **modular monolith** (FastAPI 1 worker + MySQL 8.4) và chỉ trình bày **ba design pattern** gắn trực tiếp với tiêu chí đề tài: **Adapter**, **Strategy**, **Observer**.

> **Lưu ý phạm vi:** `command-service`, lớp repository và lớp kiểm tra quyền vẫn tồn tại trong code như cách tổ chức thông thường, nhưng **không** trình bày thành design pattern theo quy ước của nhóm (mục 1.1).

---

## 1. Adapter Pattern (`iot-adapter`)

- **Mục tiêu:** Tách các module nghiệp vụ khỏi nền tảng IoT cụ thể (Adafruit IO); cho phép đổi nền tảng hoặc chạy giả lập bằng biến môi trường `IOT_PROVIDER` trong `.env`.
- **Thiết kế đích (mục 1.1 & nhiệm vụ 7.1, 14.1):**
  - Giao diện chung: `IoTAdapter` (`start`, `stop`, `on_point`, `publish`, `subscribe`, `create_feed`, và mở rộng `tao_kenh()`/`xoa_kenh()`).
  - Các lớp cài đặt:
    - `AdafruitAdapter` (chuyển từ `iot_gateway.py`: MQTT TLS 8883 + REST đọc bù + chống trùng).
    - `FakeAdapter` / `GiaLapAdapter` (sinh dữ liệu giả phục vụ demo và kiểm thử khi chưa có phần cứng).
  - Điểm chọn adapter: cấu hình `IOT_PROVIDER` trong `.env` (chỉ cần thêm một adapter mới khi chuyển sang broker tự vận hành vượt hạn mức 10 feed / 30 điểm/phút của Adafruit IO Free).
- **Trạng thái đối chiếu trong code:**
  - `TODO:` Xác nhận đường dẫn module `iot-adapter` (`backend/app/iot_adapter.py` hay vẫn đang ở `backend/app/iot_gateway.py`).
  - `TODO:` Kiểm tra `main.py` đã gọi qua factory theo `IOT_PROVIDER` hay còn import trực tiếp `iot_gateway`.
  - `TODO:` Xác nhận `create_feed` / `delete_feed` (nhiệm vụ 14.1) đã gắn vào adapter chưa.

## 2. Strategy Pattern (`rule-engine` & `scheduler`)

- **Mục tiêu:** Tùy biến luật cảnh báo và lịch trình qua dữ liệu trong CSDL (`ma_xu_ly`, giới hạn trên/dưới, gán thiết bị); DB chỉ lưu tham số, không lưu logic. Khi cần kiểu xử lý mới chỉ thêm một lớp handler trong code và đăng ký vào bảng tra cứu.
- **Thiết kế đích (mục 1.1, mục 1.3 #3, nhiệm vụ 11, 16):**
  - Bảng đăng ký (registry dictionary) ánh xạ `ma_xu_ly` → lớp/hàm chiến lược xử lý.
  - Không dùng `CHECK` constraint trong CSDL cho `ma_xu_ly` để tránh phải viết migration mỗi khi thêm kiểu mới; backend validate theo registry và trả danh sách mã xử lý cho UI chọn.
  - Ví dụ rule cấu hình bằng dữ liệu: `CANH_BAO_MAT_KET_NOI` (migration `V5__canh_bao_mat_ket_noi.sql`, giới hạn trên tính bằng giây).
- **Trạng thái đối chiếu trong code:**
  - `TODO:` Điền tên file, tên dict registry và các lớp Strategy thực tế của `rule-engine` (nhiệm vụ 11).
  - `TODO:` Điền tên file và các lớp/handler lịch trình của `scheduler` (nhiệm vụ 16).
  - `TODO:` Xác nhận API trả danh sách `ma_xu_ly` đang có endpoint nào.

## 3. Observer Pattern (`EventBus` nội bộ)

- **Mục tiêu:** Gỡ bỏ phụ thuộc cứng trong luồng thu nhận dữ liệu (`telemetry`) để có thể gắn thêm bộ xử lý mới mà không sửa code thu nhận.
- **Thiết kế đích (mục 1.1, nhiệm vụ 8, 9, 11, 14.1, 14.2, 17.1):**
  - **Publisher:** `telemetry` phát sự kiện "dữ liệu mới"; module thiết bị phát sự kiện thêm/ngừng sử dụng thiết bị (nhiệm vụ 14.1, 14.2); `device_monitor` phát sự kiện đổi trạng thái mất kết nối/khôi phục (nhiệm vụ 17.1).
  - **Subscribers:**
    - `realtime` (WebSocket đẩy số đo, cảnh báo, tin nhắn mới).
    - `rule-engine` (đánh giá ngưỡng và sinh cảnh báo/gọi `command-service`).
    - Bộ kiểm tra mất tín hiệu (`device_monitor`).
    - `iot-adapter` (đăng ký/hủy subscribe feed động khi thiết bị thay đổi).
- **Trạng thái đối chiếu trong code:**
  - `TODO:` Điền tên file, class/instance `EventBus` và danh sách tên sự kiện thực tế.
  - `TODO:` Liệt kê chính xác vị trí gọi `subscribe(...)` của từng module consumer trong `lifespan` / startup.

---

## 4. Các điểm lệch / cần hoàn thiện phát hiện khi rà soát

- `TODO:` Ghi lại mọi chỗ consumer vẫn đang gọi trực tiếp thay vì qua `EventBus`, hoặc truy vấn chéo bảng giữa các module (vi phạm nguyên tắc modular monolith).
- `TODO:` Ghi lại nếu nhiệm vụ `7.1` (`iot-adapter`), `11` (`rule-engine`), hoặc `16` (`scheduler`) chưa merge vào `main` tại thời điểm rà soát.