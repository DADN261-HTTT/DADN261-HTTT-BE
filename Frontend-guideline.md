# Frontend ↔ Backend: thay đổi theo nhiệm vụ 14

Tài liệu dành cho người làm frontend (repo `fresh-food-storage-frontend`). Nội dung: những gì backend mới có sau nhiệm vụ 14, 14.1–14.3, và frontend cần sửa hoặc làm thêm. Cấu hình chung (`.env.local`), các API đọc đã nối và quy ước thời gian: xem mục "Hướng dẫn cho frontend" trong `backend/README.md`.

**Việc cần làm, theo thứ tự ưu tiên:**

1. **Bắt buộc:** WebSocket phòng nay gửi nhiều loại tin. Chỉ nối vào biểu đồ các tin `telemetry.created` (mục 1).
2. Cập nhật trạng thái thiết bị và danh sách thiết bị ở thanh bên theo sự kiện WebSocket, thay cho việc hỏi lại mỗi 5 giây (mục 2, 3).
3. Hiển thị trạng thái, pin, thời gian hoạt động lần cuối ở chi tiết thiết bị (mục 3).
4. Màn hình quản lý thiết bị cho chủ doanh nghiệp (mục 4).
5. Ngừng gọi API cảnh báo chưa có, đang gây hàng loạt lỗi 404 (mục 5).

---

## 1. Các loại tin WebSocket

Địa chỉ không đổi: `ws://localhost:8000/api/ws/storage-rooms/{room_id}?user_id=<VITE_DEV_USER_ID>`. Mọi tin có dạng `{"event": "...", "data": {...}}`. Thời gian là UTC dạng `...+00:00`.

| `event` | Khi nào | `data` | Frontend nên làm |
|---|---|---|---|
| `telemetry.created` | Có điểm đo mới của một cảm biến trong phòng | `ma_thiet_bi`, `feed_key`, `gia_tri_thong_so`, `thoi_gian_ghi` | Nối vào cuối `ban_ghi` của đúng thiết bị (như hiện tại) |
| `device.status_changed` | Thiết bị chuyển `HOAT_DONG` ↔ `MAT_KET_NOI` | `ma_thiet_bi`, `ma_phong_kho`, `ten_thiet_bi`, `trang_thai_hoat_dong`, `thoi_gian_cap_nhat` | Cập nhật trạng thái thiết bị đó ở thanh bên, dashboard, chi tiết |
| `device.created` | Chủ doanh nghiệp đăng ký thiết bị mới vào phòng | `ma_thiet_bi`, `feed_key`, `ma_phong_kho`, `la_cam_bien`, `trang_thai_hoat_dong` | Tải lại danh sách thiết bị; nếu là cảm biến thì tải lại `/readings` để có ô biểu đồ mới |
| `device.updated` | Sửa tên, vị trí, MAC, hoặc **chuyển phòng** | Như trên, thêm `ma_phong_kho_cu` | Tải lại danh sách thiết bị (và `/readings`). Chuyển phòng thì tin được gửi tới **cả phòng cũ và phòng mới** |
| `device.deactivated` | Thiết bị bị ngừng sử dụng | Như `device.created`, `trang_thai_hoat_dong = "NGUNG_SU_DUNG"` | Tải lại danh sách thiết bị; bỏ biểu đồ của thiết bị đó |
| `device.activated` | Thiết bị được dùng lại | Như `device.created`, `trang_thai_hoat_dong = "MAT_KET_NOI"` | Tải lại danh sách thiết bị |

Ví dụ:

```json
{"event": "telemetry.created",
 "data": {"ma_thiet_bi": 1, "feed_key": "a1-nhiet-do", "gia_tri_thong_so": -19.6,
          "thoi_gian_ghi": "2026-12-26T04:30:37+00:00"}}

{"event": "device.status_changed",
 "data": {"ma_thiet_bi": 12, "ma_phong_kho": 1, "ten_thiet_bi": "Quạt A1",
          "trang_thai_hoat_dong": "MAT_KET_NOI", "thoi_gian_cap_nhat": "2026-12-26T05:00:00+00:00"}}

{"event": "device.updated",
 "data": {"ma_thiet_bi": 20, "feed_key": "a2-thu", "ma_phong_kho": 1, "ma_phong_kho_cu": 2,
          "la_cam_bien": true, "trang_thai_hoat_dong": "HOAT_DONG"}}
```

**Bắt buộc lọc theo `event`.** Nếu đoạn xử lý hiện tại nối **mọi** tin vào `ban_ghi`, các tin `device.*` sẽ thành điểm rỗng trên biểu đồ. Mẫu xử lý:

```js
ws.onmessage = (e) => {
  const { event, data } = JSON.parse(e.data);
  switch (event) {
    case "telemetry.created":
      appendReading(data); // như hiện tại: bỏ điểm trùng thoi_gian_ghi, bỏ điểm cũ hơn 24 giờ
      break;
    case "device.status_changed":
      setDeviceStatus(data.ma_thiet_bi, data.trang_thai_hoat_dong);
      break;
    case "device.created":
    case "device.updated":
    case "device.deactivated":
    case "device.activated":
      reloadDevices(); // GET /storage-rooms/{room_id}/devices
      if (data.la_cam_bien) reloadReadings(); // GET /storage-rooms/{room_id}/readings
      break;
    default:
      break; // loại tin chưa biết: bỏ qua, để backend thêm loại mới không làm hỏng giao diện
  }
};
```

Trên dashboard của một phòng, `device.updated` có `ma_phong_kho_cu` bằng phòng đang xem và `ma_phong_kho` khác đi nghĩa là thiết bị vừa **rời** phòng. Tải lại danh sách là đủ: thiết bị đó sẽ không còn trong kết quả.

Danh sách thiết bị phía backend **tự cập nhật**. Thiết bị mới đăng ký hoặc vừa chuyển vào phòng sẽ có `telemetry.created` ngay, **không cần đóng và mở lại** WebSocket.

**Khi WebSocket mất kết nối:** kết nối lại, rồi gọi lại cả `/readings` **và** `/devices`, vì trong lúc mất kết nối có thể đã lỡ tin trạng thái hoặc thay đổi thiết bị.

---

## 2. Danh sách thiết bị (thanh bên và dashboard)

- Nguồn dữ liệu vẫn là `GET /api/storage-rooms/{room_id}/devices` (mặc định không có thiết bị `NGUNG_SU_DUNG`):

  ```json
  [{"ma_thiet_bi": 1, "ten_thiet_bi": "Nhiệt độ A1", "ten_phan_loai": "Cảm biến nhiệt độ",
    "don_vi_do": "°C", "trang_thai_hoat_dong": "HOAT_DONG"}]
  ```

- **Đổi cách cập nhật:**
  - Tải danh sách khi mở phòng.
  - Tải lại khi có `device.created`, `device.updated`, `device.deactivated`, `device.activated`.
  - Sửa trạng thái tại chỗ khi có `device.status_changed`.

  Việc hỏi lại mỗi 5 giây có thể giãn ra (ví dụ 60 giây) làm lưới an toàn, hoặc bỏ hẳn.
- Thanh bên đang mở nhiều phòng nhưng chỉ có WebSocket của phòng đang xem: các phòng khác vẫn hỏi lại định kỳ, hoặc tải lại khi người dùng mở phòng đó.
- Số đếm ở `GET /api/storage-rooms` (`so_luong_thiet_bi_dang_hoat_dong`) cũng thay đổi theo trạng thái. Tải lại khi nhận `device.status_changed` nếu đang hiển thị số này.

---

## 3. Trạng thái thiết bị

| Giá trị | Hiển thị gợi ý | Ý nghĩa |
|---|---|---|
| `HOAT_DONG` | Hoạt động (xanh) | Có tín hiệu trong 5 phút gần nhất |
| `MAT_KET_NOI` | Mất kết nối (cam/đỏ) | Không có tín hiệu quá 5 phút, **hoặc thiết bị mới đăng ký chưa gửi tín hiệu lần nào** |
| `NGUNG_SU_DUNG` | Ngừng sử dụng (xám) | Chủ doanh nghiệp đã ngừng thiết bị |

Thay đổi so với trước:

- **Thiết bị điều khiển (quạt, máy nén) nay có trạng thái thật.** Trước đây luôn `HOAT_DONG`; nay chuyển `MAT_KET_NOI` khi bo mạch không gửi tin trạng thái quá 5 phút. Giao diện điều khiển nên **khóa nút bật/tắt** khi thiết bị `MAT_KET_NOI` hoặc `NGUNG_SU_DUNG` (UC09-E1; nhiệm vụ 10 sẽ chặn ở backend).
- **Thiết bị mới đăng ký bắt đầu ở `MAT_KET_NOI`.** Nếu `thoi_gian_hoat_dong_lan_cuoi` là `null`, nên hiện "Chưa kết nối lần nào" thay cho "Mất kết nối".
- **Pin** (`dung_luong_pin`) nay được bo mạch cập nhật mỗi phút, cho mọi thiết bị trên cùng bo mạch, kể cả quạt. Giá trị `null` nghĩa là chưa có, ví dụ vừa thay bo mạch.

Chi tiết thiết bị (`GET /api/devices/{device_id}`) đã có đủ trường để hiển thị:

```json
{"ma_thiet_bi": 12, "ten_thiet_bi": "Quạt A1", "dia_chi_mac": "30:83:98:7D:14:34", "feed_key": "a1-quat",
 "vi_tri_trong_phong": "Nắp thùng", "trang_thai_hoat_dong": "HOAT_DONG", "dung_luong_pin": 100,
 "thoi_gian_hoat_dong_lan_cuoi": "2026-12-26T05:00:00+00:00", "ma_phong_kho": 1, "ten_phong_kho": "Phòng cấp đông A1",
 "ten_phan_loai": "Quạt thông gió", "don_vi_do": null, "thiet_lap_rule": [], "ban_ghi_moi_nhat": null}
```

Gợi ý hiển thị: trạng thái, pin, "Hoạt động lần cuối: <giờ Việt Nam>" (đổi từ UTC như các trường thời gian khác). Trang chi tiết đang mở cũng nên nghe `device.status_changed` của thiết bị đó, hoặc tải lại định kỳ.

---

## 4. Màn hình quản lý thiết bị (mới, chỉ chủ doanh nghiệp)

### Ai được thấy

`GET /api/users/me` trả `ma_vai_tro`: `1` là chủ doanh nghiệp, `2` là quản lý kho, `3` là nhân viên. Chỉ hiện các nút Thêm, Sửa, Ngừng sử dụng, Dùng lại khi `ma_vai_tro === 1`. Backend vẫn tự chặn: vai trò khác nhận **403**.

### API

| Thao tác | Gọi | Kết quả |
|---|---|---|
| Danh sách loại thiết bị (ô chọn trong form) | `GET /api/device-types` | `[{"ma_phan_loai_thiet_bi", "ten_phan_loai", "don_vi_do", "la_cam_bien"}]` |
| Danh sách thiết bị của phòng, **gồm cả đã ngừng** | `GET /api/storage-rooms/{room_id}/devices?include_inactive=true` | Như mục 2 |
| Thêm thiết bị | `POST /api/devices` | 201 + chi tiết thiết bị (dạng như `GET /api/devices/{id}`) |
| Sửa | `PUT /api/devices/{id}` | 200 + chi tiết thiết bị |
| Ngừng sử dụng | `DELETE /api/devices/{id}` | 200 + chi tiết thiết bị (`NGUNG_SU_DUNG`) |
| Dùng lại | `PATCH /api/devices/{id}/activate` | 200 + chi tiết thiết bị (`MAT_KET_NOI`) |

Form **thêm**:

```json
{"ten_thiet_bi": "Nhiệt độ A2", "ma_phan_loai": 1, "ma_phong_kho": 2,
 "feed_key": "a2-nhiet-do", "dia_chi_mac": "30:83:98:7D:14:34", "vi_tri_trong_phong": "Cửa phòng"}
```

| Trường | Bắt buộc | Kiểm tra phía giao diện (backend kiểm tra lại) |
|---|---|---|
| `ten_thiet_bi` | Có | 1–100 ký tự |
| `ma_phan_loai` | Có | Chọn từ `/device-types` |
| `ma_phong_kho` | Có | Chọn từ `GET /api/storage-rooms` |
| `feed_key` | Có | Chữ thường, số, dấu `-`; ví dụ `a2-nhiet-do`. Gợi ý tự sinh từ mã phòng và loại |
| `dia_chi_mac` | Không | MAC của **bo mạch** (firmware in ra khi khởi động), dạng `AA:BB:CC:DD:EE:FF`. Các thiết bị trên cùng bo mạch dùng chung MAC |
| `vi_tri_trong_phong` | Không | Tối đa 100 ký tự |

Form **sửa** chỉ có `ten_thiet_bi`, `vi_tri_trong_phong`, `ma_phong_kho`, `dia_chi_mac`:
- Chỉ gửi các trường có thay đổi; gửi `null` cũng nghĩa là không đổi.
- **Không** gửi `feed_key` hay `ma_phan_loai`: backend trả 422. Hiện hai trường này ở dạng chỉ đọc.
- Đổi MAC là "thay bo mạch": nên hỏi xác nhận, và ghi chú rằng pin sẽ về trống cho tới khi bo mạch mới báo.

**Ngừng sử dụng** nên có hộp xác nhận: thiết bị biến mất khỏi dashboard, lịch sử vẫn giữ, có thể dùng lại.

### Thông báo lỗi nên hiển thị

Lỗi trả về dạng `{"detail": "..."}` (thông báo tiếng Anh); lỗi 422 có `detail` là danh sách lỗi theo từng trường.

| Mã | `detail` | Hiển thị gợi ý |
|---|---|---|
| 409 | `Feed key already exists` | "Feed key đã được dùng cho thiết bị khác" |
| 409 | `Adafruit IO feed limit reached: ...` | "Tài khoản Adafruit IO đã hết số feed cho phép (10). Xóa feed không dùng rồi thử lại" |
| 502 | `Cannot create feed on Adafruit IO: ...` | "Không kết nối được Adafruit IO, thử lại sau" |
| 400 | `Device type not found` / `No fields to update` | Lỗi form |
| 404 | `Storage room not found` / `Device not found` | "Không tìm thấy phòng/thiết bị" |
| 403 | `Only business owners can manage devices` | "Chỉ chủ doanh nghiệp được quản lý thiết bị" |
| 422 | Danh sách lỗi theo trường (`feed_key`, `dia_chi_mac`...) | Đánh dấu ô bị lỗi |

Sau khi thêm, sửa, ngừng hoặc dùng lại thành công, mọi trình duyệt đang mở phòng liên quan sẽ nhận sự kiện `device.*` qua WebSocket (mục 1), nên không cần tự đồng bộ giữa các tab.

---

## 5. API cảnh báo chưa có

Frontend đang gọi `GET /api/storage-rooms/{room_id}/alerts?status=open` lặp lại, và backend trả **404** vì API này **chưa có**. Console và log backend vì vậy đầy lỗi.

Trước mắt, chọn một trong hai cách:
- Tạm tắt phần gọi API này.
- Gặp 404 thì ẩn khối cảnh báo, và **ngừng gọi lại** cho tới khi tải lại trang.

Trạng thái mất kết nối của thiết bị đã có sẵn qua `trang_thai_hoat_dong` và `device.status_changed`. Có thể dùng hai nguồn này để hiện cảnh báo "thiết bị mất kết nối" trong lúc chờ API cảnh báo.

---

## 6. Kiểm tra sau khi sửa

Chạy backend, mở dashboard phòng 1 với `VITE_DEV_USER_ID=1`, và mở `/docs` ở tab khác:

| # | Làm (ở `/docs` hoặc Adafruit) | Giao diện phải |
|---|---|---|
| 1 | Add Data vào `a1-nhiet-do` trên io.adafruit.com | Biểu đồ nhiệt độ có điểm mới; **không** có điểm rỗng nào |
| 2 | `POST /api/devices` một cảm biến mới vào phòng 1 | Thanh bên có thiết bị mới, trạng thái "Chưa kết nối" / "Mất kết nối", không cần tải lại trang |
| 3 | Add Data vào feed của thiết bị mới | Thiết bị chuyển **Hoạt động**; dashboard có biểu đồ và điểm mới |
| 4 | `PUT /api/devices/{id}` chuyển sang phòng 2 | Thiết bị biến khỏi phòng 1; mở phòng 2 thấy thiết bị |
| 5 | `DELETE /api/devices/{id}` | Thiết bị biến khỏi danh sách; màn hình quản lý (có `include_inactive=true`) hiện "Ngừng sử dụng" |
| 6 | Tắt bo mạch (hoặc ngừng gửi `trang-thai`) hơn 5 phút | Quạt A1 chuyển **Mất kết nối**, nút điều khiển bị khóa |
| 7 | Tắt rồi bật lại backend khi dashboard đang mở | WebSocket kết nối lại, dữ liệu và trạng thái được tải lại |
| 8 | Đăng nhập bằng `VITE_DEV_USER_ID=3` (quản lý kho) | Không thấy các nút quản lý thiết bị |
