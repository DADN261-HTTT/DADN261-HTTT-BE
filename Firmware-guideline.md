# Firmware ↔ Backend: những gì backend cần từ bo mạch

Tài liệu dành cho người làm firmware, mô tả những gì backend (nhiệm vụ 10, 11, 14, 14.1–14.3, 16) đọc và gửi qua Adafruit IO, và firmware cần làm đúng định dạng nào. Cách cấu hình, chạy thử REST và yêu cầu kết nối MQTT chung: xem `firmware/README.md`.

**Việc chính cần làm:**

1. Gửi tin trạng thái bo mạch lên feed **`trang-thai`** mỗi 60 giây (mục 2). Đây là nguồn duy nhất để backend biết quạt, máy nén còn hoạt động.
2. In **địa chỉ MAC** của bo mạch khi khởi động, để chủ doanh nghiệp nhập đúng MAC khi đăng ký thiết bị (mục 3).
3. Dùng đúng **`feed_key`** do chủ doanh nghiệp đăng ký cho từng thiết bị; không tự tạo feed (mục 4).
4. Nhận lệnh `1`/`0` trên feed của quạt, máy nén và **trả lời lên `phan-hoi` trong 2 giây** đúng định dạng (mục 5). Không có phản hồi, backend báo lệnh hết thời gian chờ và tạo cảnh báo "Không phản hồi lệnh". Lệnh có thể đến **bất kỳ lúc nào**: người dùng bấm, rule vượt ngưỡng (nhiệm vụ 11) hoặc lịch tự động, kể cả ban đêm (nhiệm vụ 16, mục 6).
5. Gửi **dung lượng pin thật** trong tin `trang-thai` nếu bo mạch chạy pin: rule pin yếu (mẫu: dưới 20 %) tạo cảnh báo từ con số này (mục 2).

---

## 1. Backend dùng các feed như thế nào

| Feed | Firmware | Backend | Ghi chú |
|---|---|---|---|
| Feed cảm biến (`a1-nhiet-do`, `a1-do-am`, `a1-ap-suat`…) | Gửi giá trị đo mỗi 30 giây | Nghe qua MQTT, lưu vào CSDL, đưa cảm biến về **Hoạt động** | Mỗi cảm biến một feed, `feed_key` lấy theo thiết bị đã đăng ký |
| `trang-thai` | Gửi `MAC\|pin\|RSSI\|thời gian chạy` mỗi 60 giây | Nghe qua MQTT; cập nhật pin, thời gian hoạt động, trạng thái cho **mọi thiết bị cùng MAC** | Mới từ nhiệm vụ 14.3 |
| Feed thiết bị điều khiển (`a1-quat`, `a1-may-nen`…) | Subscribe để nhận lệnh `1` / `0`, QoS 1 | **Gửi lệnh** khi người dùng bấm, khi rule vượt ngưỡng (nhiệm vụ 11) và theo lịch tự động (nhiệm vụ 16) | Backend tạo feed khi đăng ký thiết bị. Mục 5 |
| `phan-hoi` | Gửi `feed\|giá trị\|kết quả` sau khi thực hiện lệnh, khi khởi động và khi trạng thái đổi tại chỗ | **Đọc**: xác nhận lệnh, cập nhật giá trị điều khiển hiện tại | Mục 5 |
| `canh-bao` | Subscribe để bật/tắt LED, còi | Chưa gửi: rule (nhiệm vụ 11) hiện chỉ tạo cảnh báo trên web | Bật LED, còi theo cảnh báo là hướng phát triển; giữ subscribe |

Backend **không** nghe feed của thiết bị điều khiển (chỉ gửi lên đó), và không đọc bù feed `trang-thai`, `phan-hoi` (tin cũ không cho biết bo mạch đang sống hay lệnh nào đang chờ).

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
| pin | Số nguyên | 0–100 (%). Cấp nguồn USB, không có pin: gửi `100` | **Có**: ghi vào `dung_luong_pin`; khi giá trị đổi, rule pin (nguồn `PIN`) gắn với thiết bị được đánh giá, xuống dưới ngưỡng thì có cảnh báo "Pin yếu" (loại 5) |
| RSSI | Số nguyên | dBm, ví dụ `-61` (`WiFi.RSSI()`) | Chưa (để chẩn đoán sau) |
| thời gian chạy | Số nguyên | Giây kể từ lúc khởi động (`millis() / 1000`) | Chưa (để chẩn đoán sau) |

- Ngăn cách bằng dấu `|`, không có khoảng trắng, không kèm đơn vị.
- Không gửi `created_at`. Backend dùng thời điểm Adafruit IO nhận tin.
- Tin sai định dạng, pin ngoài 0–100 hoặc pin không phải số đều **bị bỏ qua** (backend chỉ ghi log).
- Tin `trang-thai` **không** mang trạng thái bật/tắt của quạt, máy nén. Trạng thái đó chỉ đi qua `phan-hoi`, mỗi tin cho đúng một thiết bị (mục 5).

### Tần suất

- Gửi **một lần ngay sau khi kết nối MQTT thành công**, rồi **mỗi 60 giây**.
- Backend coi thiết bị mất kết nối nếu không có tín hiệu trong **300 giây** (rule nguồn `MAT_KET_NOI` trong CSDL). Gửi mỗi 60 giây để lỡ vài tin vẫn không bị báo mất kết nối.
- Không gửi dày hơn 60 giây: Adafruit IO gói Free chỉ cho **30 điểm mỗi phút trên cả tài khoản**. Một bo mạch có 3 cảm biến (30 giây/lần) cộng `trang-thai` (60 giây/lần) dùng 7 điểm mỗi phút.

### Backend làm gì khi nhận tin

1. Tìm mọi thiết bị **chưa ngừng sử dụng** có `dia_chi_mac` trùng MAC trong tin: các cảm biến và quạt, máy nén nối vào cùng bo mạch.
2. Ghi `dung_luong_pin` và thời gian hoạt động lần cuối cho các thiết bị đó.
3. Thiết bị nào đang **Mất kết nối** thì chuyển về **Hoạt động**, đóng cảnh báo mất kết nối, và báo lên dashboard.

Không có tin `trang-thai`, quạt và máy nén sẽ chuyển **Mất kết nối** sau 300 giây (chúng không có dữ liệu đo nào khác), và **backend chặn mọi lệnh điều khiển** tới thiết bị mất kết nối. Tin `phan-hoi` (mục 5) cũng được tính là tín hiệu còn sống của thiết bị đó.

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
- Chủ doanh nghiệp nhập **đúng chuỗi này** vào `dia_chi_mac` khi đăng ký **từng** thiết bị trên bo mạch: các cảm biến và quạt, máy nén nối vào bo mạch. Các thiết bị trên cùng bo mạch dùng chung một MAC. Từ nay backend **bắt buộc** có MAC khi đăng ký: quạt, máy nén chỉ được coi là còn sống nhờ tin `trang-thai` của bo mạch (tin `phan-hoi` chỉ có khi có lệnh).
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

## 5. Lệnh điều khiển và feed `phan-hoi` (nhiệm vụ 10)

### Backend gửi gì

- Topic `{AIO_USERNAME}/feeds/<feed_key của quạt hoặc máy nén>`, QoS 1, nội dung là chuỗi **`1`** (bật) hoặc **`0`** (tắt). Chưa có giá trị khác (quạt MOSFET 0–100 để sau).
- Mỗi thiết bị chỉ có **một lệnh chờ** tại một thời điểm: backend chờ phản hồi tối đa `COMMAND_TIMEOUT_SECONDS` (mặc định hiện tại trong `configuration.py` là **30 giây**) rồi mới cho gửi lệnh tiếp. Firmware vẫn trả lời trong 2 giây.
- Backend chỉ gửi khi thiết bị đang **Hoạt động**, tức là bo mạch có gửi `trang-thai` hoặc `phan-hoi` trong 300 giây gần nhất.

### Firmware trả lời

```
feed|giá trị|kết quả
```

Ví dụ: `a1-quat|1|THANH_CONG`, `a1-may-nen|0|THAT_BAI`

| Phần | Yêu cầu |
|---|---|
| feed | Đúng `feed_key` vừa nhận lệnh |
| giá trị | **Đúng chuỗi vừa nhận** (`1` hoặc `0`). Backend so cả feed lẫn giá trị với lệnh đang chờ, nên phản hồi của lệnh trước đến muộn không bị nhận nhầm |
| kết quả | `THANH_CONG` nếu đã đặt relay theo lệnh; `THAT_BAI` nếu không làm được (ví dụ chân điều khiển lỗi, bảo vệ quá dòng) |

- Gửi lên `{AIO_USERNAME}/feeds/phan-hoi` **trong vòng 2 giây** sau khi nhận lệnh.
- Không có khoảng trắng, chữ hoa cho phần kết quả.

### Quy tắc khi thực hiện lệnh

- **Lệnh là "đặt trạng thái", không phải "đảo trạng thái".** Nhận `1` thì đặt relay = bật, kể cả khi đang bật. QoS 1 có thể giao một tin **hai lần**; xử lý theo kiểu "đặt" thì nhận hai lần vẫn đúng. Vẫn gửi `phan-hoi` cho mỗi lần nhận.
- **Không dùng `retain`** và không tự gửi lại lệnh lên feed thiết bị.
- Khi khởi động: với **từng** quạt, máy nén, lấy lệnh cuối bằng A8 (`/feeds/<feed>/data/last_value`), đặt relay theo đó, rồi gửi `phan-hoi` `feed|giá trị|THANH_CONG` để backend biết trạng thái hiện tại.
- Khi trạng thái đổi **tại chỗ** (nút bấm trên tủ, bảo vệ quá nhiệt tự ngắt): gửi `phan-hoi` với giá trị mới, ví dụ `a1-may-nen|0|THANH_CONG`.

### Backend làm gì khi nhận `phan-hoi`

| Tin | Backend |
|---|---|
| Khớp lệnh đang chờ (cùng feed và giá trị) | Trả kết quả cho người bấm, ghi nhật kí thao tác `THANH_CONG` hoặc `THAT_BAI` |
| Kết quả `THANH_CONG` (khớp lệnh hay không) | Ghi **giá trị điều khiển hiện tại** của thiết bị, báo dashboard; tính là tín hiệu còn sống; đóng cảnh báo "Không phản hồi lệnh" đang mở của thiết bị |
| Kết quả `THAT_BAI` không khớp lệnh nào | Bỏ qua |
| Sai định dạng (không đủ 3 phần) | Ghi log `Bỏ qua phản hồi sai định dạng`, bỏ qua |

Không có phản hồi khớp trong thời gian chờ (`COMMAND_TIMEOUT_SECONDS`): backend ghi nhật kí `HET_THOI_GIAN`, báo người dùng, và tạo cảnh báo **"Không phản hồi lệnh"** (loại 4). Phản hồi đến sau thời hạn vẫn cập nhật giá trị hiện tại và đóng cảnh báo đó.

### Ví dụ mã (ESP32, Adafruit MQTT)

```cpp
Adafruit_MQTT_Subscribe feedQuat(&mqtt, AIO_USERNAME "/feeds/a1-quat", MQTT_QOS_1);
Adafruit_MQTT_Publish feedPhanHoi(&mqtt, AIO_USERNAME "/feeds/phan-hoi");

void guiPhanHoi(const char* feed, const String& giaTri, bool thanhCong) {
  String tin = String(feed) + "|" + giaTri + "|" + (thanhCong ? "THANH_CONG" : "THAT_BAI");
  feedPhanHoi.publish(tin.c_str());
}

void xuLyLenhQuat(char* data, uint16_t len) {
  String giaTri = String(data).substring(0, len);
  giaTri.trim();
  if (giaTri != "1" && giaTri != "0") {
    guiPhanHoi("a1-quat", giaTri, false);
    return;
  }
  digitalWrite(CHAN_QUAT, giaTri == "1" ? HIGH : LOW);  // "đặt", không đảo
  guiPhanHoi("a1-quat", giaTri, digitalRead(CHAN_QUAT) == (giaTri == "1" ? HIGH : LOW));
}

// setup(): feedQuat.setCallback(xuLyLenhQuat); mqtt.subscribe(&feedQuat);
// loop():  mqtt.processPackets(100);
```

### Thử không cần backend hoặc không cần bo mạch

- **Không có bo mạch:** gửi lệnh từ web (hoặc `/docs`), rồi chạy **A6** trong `firmware/adafruit.http` với `"a1-quat|1|THANH_CONG"` trong thời gian chờ. Thời gian chờ đặt bằng `COMMAND_TIMEOUT_SECONDS` trong `backend/.env` (mặc định 30 giây).
- **Không có backend:** chạy **B2**/**B3** (gửi `1`/`0` lên `a1-quat`), xem bo mạch đổi relay và feed `phan-hoi` trên io.adafruit.com có tin đúng định dạng.

### Hạn mức

Mỗi lệnh tốn 2 điểm (lệnh + phản hồi) trong 30 điểm/phút của cả tài khoản. Không gửi `phan-hoi` định kỳ: chỉ gửi khi nhận lệnh, khi khởi động và khi trạng thái đổi tại chỗ. Mỗi tin `phan-hoi` chỉ cho **một** thiết bị; bo mạch có hai relay thì khi khởi động gửi hai tin, cách nhau ít nhất một giây.

---

## 6. Lệnh từ rule và lịch tự động (nhiệm vụ 11, 16)

Rule và lịch gửi lệnh **cùng đường, cùng định dạng** với lệnh người dùng bấm (mục 5); firmware không cần biết lệnh đến từ đâu và không cần lưu rule hay lịch. Những điểm khác:

- **Rule** (nhiệm vụ 11): khi số đo của cảm biến vượt ngưỡng, backend gửi lệnh tới quạt, máy nén **gắn cùng rule, cùng phòng** (ví dụ rule mẫu 5: nhiệt độ trên 6 °C thì bật quạt). Backend chỉ gửi khi giá trị điều khiển hiện tại (giá trị cuối cùng bo mạch xác nhận qua `phan-hoi`) khác giá trị cần đặt, và xét lại ở **mỗi điểm đo** (30 giây). Bo mạch không trả lời hoặc trả `THAT_BAI` thì lệnh sẽ được gửi lại ở điểm đo sau, nên trả lời đúng và đủ là cách duy nhất để không bị gửi lặp.
- **Lịch** (nhiệm vụ 16): lệnh gửi ở đầu phút theo **giờ Việt Nam**, lúc vào và lúc ra khỏi khung giờ. Mẫu: lịch 1 tắt máy nén lúc 02:00, 02:30 khôi phục giá trị trước đó; lịch 2 bật quạt lúc 22:00, tắt lúc 06:00. Bo mạch cần giữ kết nối MQTT cả ban đêm.
- Lịch chỉ gửi lệnh khi thiết bị chưa ở đúng giá trị; mốc "khôi phục" chỉ chạy khi giá trị hiện tại vẫn là giá trị lịch đã đặt. Vì vậy, mọi lần đổi trạng thái **tại chỗ** (nút bấm, bảo vệ tự ngắt) và trạng thái lúc khởi động đều phải gửi `phan-hoi` (mục 5); thiếu tin này, backend dựa trên giá trị cũ và có thể quyết định sai.
- Lệnh của lịch bị hết thời gian chờ hoặc `THAT_BAI` **không được gửi lại** (giống QoS 1); chỉ có cảnh báo "Không phản hồi lệnh".
- Thiết bị đang **Mất kết nối** thì lịch không gửi được; backend thử lại mỗi phút cho tới hết mốc đó.
- Mỗi lệnh của rule, lịch cũng tốn 2 điểm Adafruit như lệnh tay.

---

## 7. Dữ liệu cảm biến

Giữ nguyên quy ước ở `firmware/README.md` mục 7: số dùng dấu chấm, 1 chữ số lẻ, không đơn vị, bỏ giá trị lỗi, 30 giây/lần mỗi feed, không gửi `created_at`.

**Lưu ý nếu định đệm dữ liệu khi mất mạng và gửi bù (lệnh A4, A5):**

- Điểm gửi kèm `created_at` trong quá khứ **không đến backend qua MQTT**. Backend chỉ lấy được qua đọc bù REST, và **chỉ lấy điểm mới hơn điểm mới nhất đã lưu** của feed đó.
- Vì vậy nếu bo mạch gửi điểm mới (thời gian hiện tại) **trước** rồi mới gửi bù, các điểm gửi bù sẽ cũ hơn điểm mới nhất và **không bao giờ vào CSDL**.
- Nếu làm gửi bù: gửi hết phần đệm (`/data/batch`) **trước khi** gửi điểm mới, và báo nhóm backend. Backend hiện chỉ đọc bù khi kết nối lại Adafruit IO, nên các điểm này vào CSDL ở lần kết nối lại sau đó.
- Đơn giản nhất cho demo: **không đệm**, mất mạng thì bỏ các điểm trong khoảng đó.

---

## 8. Kiểm tra nhanh sau khi nạp firmware

| Kiểm tra | Cách xem | Đạt khi |
|---|---|---|
| Dữ liệu cảm biến tới backend | Log backend | `Nhận a1-nhiet-do = ... (...)` mỗi 30 giây |
| Tin trạng thái tới backend | Log backend | `Trạng thái bo mạch <MAC>\|...: cập nhật N thiết bị.` mỗi 60 giây, N bằng số thiết bị trên bo mạch |
| MAC đã đăng ký đúng | Log backend | **Không** có `Bỏ qua trạng thái của bo mạch chưa đăng ký` |
| Quạt hiện đúng trạng thái | Trang chi tiết thiết bị trên web, hoặc `GET /api/devices/{id}` | Bo mạch bật: Quạt **Hoạt động**, có pin. Tắt bo mạch hơn 5 phút: **Mất kết nối** |
| Lệnh bật/tắt quạt | Bấm bật/tắt trên web | Relay đổi; web báo "Thành công" trong vòng 2 giây; log backend **không** có `HET_THOI_GIAN` |
| Phản hồi đúng định dạng | Trang feed `phan-hoi` trên io.adafruit.com | Mỗi lệnh có đúng một tin `a1-quat\|1\|THANH_CONG`; log backend không có `Bỏ qua phản hồi sai định dạng` |
| Khôi phục sau khởi động | Bật quạt, rút điện bo mạch, cắm lại | Relay về đúng trạng thái trước; có tin `phan-hoi` ngay sau khi kết nối |
| Không vượt hạn mức | Trang Monitor của io.adafruit.com | Không có thông báo throttle hoặc 429 |
| Rule bật quạt | Gắn rule có `BAT_THIET_BI` cho cảm biến và quạt cùng phòng, đặt ngưỡng thấp hơn số đo hiện tại | Quạt bật trong vòng một chu kỳ đo; nhật kí thao tác có dòng tác nhân `RULE`, kết quả `THANH_CONG` |
| Lịch tự động | Tạo lịch cho quạt bắt đầu sau 2 phút, kết thúc sau 5 phút | Quạt đổi đúng giờ; nhật kí có dòng tác nhân `LICH_TRINH` (dòng `BO_QUA` khi quạt đã ở đúng trạng thái) |
