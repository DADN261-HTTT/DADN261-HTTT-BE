# Firmware ↔ Backend: những gì backend cần từ bo mạch

Tài liệu dành cho người làm firmware, mô tả những gì backend (nhiệm vụ 14, 14.1–14.3) đang đọc từ Adafruit IO và firmware cần gửi đúng định dạng nào. Cách cấu hình, chạy thử REST và yêu cầu kết nối MQTT chung: xem `firmware/README.md`.

**Việc chính cần làm:**

1. Gửi tin trạng thái bo mạch lên feed **`trang-thai`** mỗi 60 giây (mục 2). Đây là nguồn duy nhất để backend biết quạt, máy nén còn hoạt động.
2. In **địa chỉ MAC** của bo mạch khi khởi động, để chủ doanh nghiệp nhập đúng MAC khi đăng ký thiết bị (mục 3).
3. Dùng đúng **`feed_key`** do chủ doanh nghiệp đăng ký cho từng thiết bị; không tự tạo feed (mục 4).

---

## 1. Backend dùng các feed như thế nào

| Feed | Firmware | Backend | Ghi chú |
|---|---|---|---|
| Feed cảm biến (`a1-nhiet-do`, `a1-do-am`, `a1-ap-suat`…) | Gửi giá trị đo mỗi 30 giây | Nghe qua MQTT, lưu vào CSDL, đưa cảm biến về **Hoạt động** | Mỗi cảm biến một feed, `feed_key` lấy theo thiết bị đã đăng ký |
| `trang-thai` | Gửi `MAC\|pin\|RSSI\|thời gian chạy` mỗi 60 giây | Nghe qua MQTT; cập nhật pin, thời gian hoạt động, trạng thái cho **mọi thiết bị cùng MAC** | Mới từ nhiệm vụ 14.3 |
| Feed thiết bị điều khiển (`a1-quat`…) | Subscribe để nhận lệnh | Gửi lệnh (nhiệm vụ 10, chưa có) | Backend tạo feed khi đăng ký thiết bị |
| `canh-bao` | Subscribe để bật/tắt LED, còi | Gửi lệnh cảnh báo (chưa có) | |
| `phan-hoi` | Gửi `feed\|giá trị\|kết quả` sau khi thực hiện lệnh | Chưa đọc (nhiệm vụ 10) | |

Backend **không** nghe feed của thiết bị điều khiển, và không đọc bù feed `trang-thai` (tin trạng thái cũ không cho biết bo mạch đang sống).

---

## 2. Feed `trang-thai` (bắt buộc)

### Định dạng

```
MAC|pin|RSSI|thời gian chạy
```

Ví dụ: `30:83:98:7D:14:34|100|-61|3600`

| Phần | Kiểu | Yêu cầu | Backend dùng |
|---|---|---|---|
| MAC | Chuỗi | Dạng `AA:BB:CC:DD:EE:FF`, chữ hoa, dấu `:`; đúng kết quả `WiFi.macAddress()` | **Có**: tìm mọi thiết bị có `dia_chi_mac` trùng |
| pin | Số nguyên | 0–100 (%). Cấp nguồn USB, không có pin: gửi `100` | **Có**: ghi vào `dung_luong_pin` |
| RSSI | Số nguyên | dBm, ví dụ `-61` (`WiFi.RSSI()`) | Chưa (để chẩn đoán sau) |
| thời gian chạy | Số nguyên | Giây kể từ lúc khởi động (`millis() / 1000`) | Chưa (để chẩn đoán sau) |

- Ngăn cách bằng dấu `|`, không có khoảng trắng, không kèm đơn vị.
- Không gửi `created_at`. Backend dùng thời điểm Adafruit IO nhận tin.
- Tin sai định dạng, pin ngoài 0–100 hoặc pin không phải số đều **bị bỏ qua** (backend chỉ ghi log).

### Tần suất

- Gửi **một lần ngay sau khi kết nối MQTT thành công**, rồi **mỗi 60 giây**.
- Backend coi thiết bị mất kết nối nếu không có tín hiệu trong **300 giây** (rule `CANH_BAO_MAT_KET_NOI`). Gửi mỗi 60 giây để lỡ vài tin vẫn không bị báo mất kết nối.
- Không gửi dày hơn 60 giây: Adafruit IO gói Free chỉ cho **30 điểm mỗi phút trên cả tài khoản**. Một bo mạch có 3 cảm biến (30 giây/lần) cộng `trang-thai` (60 giây/lần) dùng 7 điểm mỗi phút.

### Backend làm gì khi nhận tin

1. Tìm mọi thiết bị **chưa ngừng sử dụng** có `dia_chi_mac` trùng MAC trong tin: các cảm biến và quạt, máy nén nối vào cùng bo mạch.
2. Ghi `dung_luong_pin` và thời gian hoạt động lần cuối cho các thiết bị đó.
3. Thiết bị nào đang **Mất kết nối** thì chuyển về **Hoạt động**, đóng cảnh báo mất kết nối, và báo lên dashboard.

Không có tin `trang-thai`, quạt và máy nén sẽ chuyển **Mất kết nối** sau 300 giây (chúng không có dữ liệu đo nào khác). Khi có nhiệm vụ 10, backend sẽ chặn lệnh điều khiển tới thiết bị mất kết nối.

### Ví dụ mã (ESP32, Arduino)

Với thư viện Adafruit MQTT:

```cpp
#include <WiFi.h>
#include "Adafruit_MQTT.h"
#include "Adafruit_MQTT_Client.h"
#include "secrets.h"

// mqtt là đối tượng Adafruit_MQTT_Client đã kết nối io.adafruit.com:8883
Adafruit_MQTT_Publish feedTrangThai(&mqtt, AIO_USERNAME "/feeds/trang-thai");

const unsigned long CHU_KY_TRANG_THAI_MS = 60UL * 1000UL;
unsigned long lanGuiTrangThai = 0;

int docPin() {
  return 100;  // cấp nguồn USB; nếu có pin thì đọc ADC và quy đổi về 0-100
}

bool guiTrangThai() {
  String tin = WiFi.macAddress() + "|" + String(docPin()) + "|" + String(WiFi.RSSI()) + "|" +
               String(millis() / 1000UL);
  return feedTrangThai.publish(tin.c_str());
}

void loop() {
  // ... giữ kết nối MQTT, đọc và gửi cảm biến ...
  if (mqtt.connected() && (lanGuiTrangThai == 0 || millis() - lanGuiTrangThai >= CHU_KY_TRANG_THAI_MS)) {
    if (guiTrangThai()) {
      lanGuiTrangThai = millis();
    }
  }
}
```

- Đặt `lanGuiTrangThai = 0` mỗi khi kết nối lại MQTT, để tin đầu tiên được gửi ngay.
- Nếu firmware dùng PubSubClient: `client.publish(AIO_USERNAME "/feeds/trang-thai", tin.c_str());`.
- Giữ `WiFi.macAddress()` nguyên dạng (chữ hoa, dấu `:`), không tự đổi định dạng.

### Thử không cần bo mạch

Dùng mục **A7** trong `firmware/adafruit.http`, đổi `value`, ví dụ `"30:83:98:7D:14:34|100|-60|300"`. Log backend phải có:

```
Trạng thái bo mạch 30:83:98:7D:14:34|100|-60|300: cập nhật N thiết bị.
```

Nếu log là `Bỏ qua trạng thái của bo mạch chưa đăng ký`, MAC trong tin chưa trùng với MAC đã đăng ký (mục 3).

---

## 3. Địa chỉ MAC của bo mạch

- In MAC ra Serial khi khởi động, ví dụ `Serial.println("MAC: " + WiFi.macAddress());`. Nếu bo mạch có màn hình, hiện MAC lên màn hình.
- Chủ doanh nghiệp nhập **đúng chuỗi này** vào `dia_chi_mac` khi đăng ký **từng** thiết bị trên bo mạch: các cảm biến và quạt, máy nén nối vào bo mạch. Các thiết bị trên cùng bo mạch dùng chung một MAC.
- **Thay bo mạch hỏng:** bo mạch mới có MAC khác. Báo chủ doanh nghiệp sửa `dia_chi_mac` của mọi thiết bị trên bo mạch đó (`PUT /api/devices/{id}`). Lịch sử dữ liệu được giữ nguyên.
- Bo mạch thật phòng A1 hiện gửi MAC `30:83:98:7D:14:34`. Các thiết bị A1 trong dữ liệu mẫu vẫn mang MAC mẫu `A4:CF:12:3B:5E:01`, nên phải được sửa sang MAC thật thì tin `trang-thai` mới có tác dụng.
- Client ID MQTT nên gắn MAC, ví dụ `kho-a1-<MAC>` (`firmware/README.md`, mục 7), để hai bo mạch không trùng ID.

---

## 4. Feed key và việc tạo feed

- Từ nhiệm vụ 14.1, **backend tự tạo feed** trên Adafruit IO khi chủ doanh nghiệp đăng ký thiết bị. Firmware **không** cần và **không nên** tự tạo feed.
- Lấy `feed_key` của từng thiết bị từ chủ doanh nghiệp (hoặc `GET /api/devices/{id}`), rồi ghi vào `secrets.h`. Sai một ký tự thì dữ liệu gửi vào một feed khác, và backend không nhận.
- Feed key chỉ gồm chữ thường, số và dấu `-`, ví dụ `a2-nhiet-do`.
- Tài khoản Adafruit IO gói Free có tối đa **10 feed** (đang dùng: 3 feed cảm biến A1, `a1-quat`, `canh-bao`, `phan-hoi`, `trang-thai`). Thêm bo mạch mới cần báo trước để dọn feed thừa.
- Backend nghe feed của cảm biến mới **ngay khi đăng ký**, không cần khởi động lại. Bo mạch gửi điểm đầu tiên thì cảm biến chuyển **Hoạt động**.

---

## 5. Dữ liệu cảm biến

Giữ nguyên quy ước ở `firmware/README.md` mục 7: số dùng dấu chấm, 1 chữ số lẻ, không đơn vị, bỏ giá trị lỗi, 30 giây/lần mỗi feed, không gửi `created_at`.

**Lưu ý nếu định đệm dữ liệu khi mất mạng và gửi bù (lệnh A4, A5):**

- Điểm gửi kèm `created_at` trong quá khứ **không đến backend qua MQTT**. Backend chỉ lấy được qua đọc bù REST, và **chỉ lấy điểm mới hơn điểm mới nhất đã lưu** của feed đó.
- Vì vậy nếu bo mạch gửi điểm mới (thời gian hiện tại) **trước** rồi mới gửi bù, các điểm gửi bù sẽ cũ hơn điểm mới nhất và **không bao giờ vào CSDL**.
- Nếu làm gửi bù: gửi hết phần đệm (`/data/batch`) **trước khi** gửi điểm mới, và báo nhóm backend. Backend hiện chỉ đọc bù khi kết nối lại Adafruit IO, nên các điểm này vào CSDL ở lần kết nối lại sau đó.
- Đơn giản nhất cho demo: **không đệm**, mất mạng thì bỏ các điểm trong khoảng đó.

---

## 6. Kiểm tra nhanh sau khi nạp firmware

| Kiểm tra | Cách xem | Đạt khi |
|---|---|---|
| Dữ liệu cảm biến tới backend | Log backend | `Nhận a1-nhiet-do = ... (...)` mỗi 30 giây |
| Tin trạng thái tới backend | Log backend | `Trạng thái bo mạch <MAC>\|...: cập nhật N thiết bị.` mỗi 60 giây, N bằng số thiết bị trên bo mạch |
| MAC đã đăng ký đúng | Log backend | **Không** có `Bỏ qua trạng thái của bo mạch chưa đăng ký` |
| Quạt hiện đúng trạng thái | Trang chi tiết thiết bị trên web, hoặc `GET /api/devices/{id}` | Bo mạch bật: Quạt **Hoạt động**, có pin. Tắt bo mạch hơn 5 phút: **Mất kết nối** |
| Không vượt hạn mức | Trang Monitor của io.adafruit.com | Không có thông báo throttle hoặc 429 |
