# Frontend ↔ Backend: thay đổi theo nhiệm vụ 6, 10, 11, 14, 16, 17, 18, 20, 22

Tài liệu dành cho người làm frontend (repo `fresh-food-storage-frontend`). Nội dung: những gì backend mới có sau các nhiệm vụ 6, 6.1 (đăng nhập JWT), 10 (điều khiển thiết bị), 14, 14.1–14.3 (quản lý thiết bị, trạng thái), 17 (thông báo cảnh báo), 18 (xem, leo thang, xử lý cảnh báo, kênh thông báo theo người dùng), 20 (nhật kí), 22 (chấm công), 11 (rule cảnh báo, rule engine), 16 (lịch tự động), và frontend cần sửa hoặc làm thêm. Các API đọc đã nối và quy ước thời gian: xem mục "Hướng dẫn cho frontend" trong `README.md`.

**Việc cần làm, theo thứ tự ưu tiên:**

1. **Bắt buộc:** đăng nhập bằng JWT và gửi token ở mọi yêu cầu REST và WebSocket (mục 1). Khi frontend xong phần này, backend tắt `X-User-Id` và `?user_id=`; frontend chưa đổi sẽ nhận 401 ở mọi API.
2. **Bắt buộc:** WebSocket phòng gửi nhiều loại tin. Chỉ nối vào biểu đồ các tin `telemetry.created` (mục 2.1).
3. Mở **kênh thông báo** `/api/ws/notifications` một lần sau khi đăng nhập: thông báo nổi cảnh báo, số cảnh báo, tin nhắn mới ở mọi trang (mục 2.2).
4. Nút nhận ca, giao ca (mục 5) và nút điều khiển quạt, máy nén: gọi API mới, khóa nút theo trạng thái và ca làm việc, hiển thị kết quả (mục 6).
5. Cảnh báo (mục 7): đổi đường gọi cũ `/storage-rooms/{room_id}/alerts` (đang trả 404 hàng loạt) sang `GET /api/alerts`; hiện thông báo tức thời từ WebSocket; nút leo thang, xử lý.
6. Cập nhật trạng thái thiết bị và danh sách thiết bị theo sự kiện WebSocket, thay cho việc hỏi lại mỗi 5 giây (mục 3, 4).
7. Màn hình quản lý thiết bị cho chủ doanh nghiệp (mục 8).
8. Màn hình nhật kí: thao tác, cảnh báo, chấm công (mục 9); thêm kết quả "Bỏ qua" và cột ghi chú của lịch tự động.
9. **Mới:** trang Rule cảnh báo (mục 10) và trang Lịch tự động (mục 11) cho quản lý kho, chủ doanh nghiệp; nhân viên chỉ xem.
10. **Sửa:** chi tiết thiết bị hiện rule, lịch đang áp dụng; `thiet_lap_rule` đổi trường (mục 12). Cảnh báo có thêm `nguong_canh_bao` và có thật cảnh báo loại 1, 2, 5 (mục 7).

---

## 1. Đăng nhập (nhiệm vụ 6, 6.1)

### Luồng

1. Màn hình đăng nhập gọi `POST /api/auth/login`:

   ```json
   {"thong_tin_dang_nhap": "chu.an", "mat_khau": "Kho@12345"}
   ```

   Trả về:

   ```json
   {"access_token": "eyJhbGciOi...", "token_type": "bearer", "expires_in": 28800,
    "user_id": 1, "role_id": 1,
    "permissions": ["room:read", "device:control", "message:send", "alert:manage", "rule:manage",
                    "schedule:manage", "user:manage", "warehouse:manage", "device:manage"]}
   ```

   Lưu ý: phản hồi đăng nhập dùng tên trường tiếng Anh (`user_id`, `role_id`, `permissions`), còn `GET /api/users/me` dùng `ma_nguoi_dung`, `ma_vai_tro`, `ds_quyen`. Nên lấy thông tin người dùng từ `/users/me` để chỉ phụ thuộc một dạng.

2. Lưu `access_token` (ví dụ `localStorage`, để tải lại trang không phải đăng nhập lại). Token sống `expires_in` giây (mặc định 8 giờ). Chưa có refresh token: hết hạn thì đăng nhập lại.
3. Gọi `GET /api/users/me` để lấy thông tin hiển thị:

   ```json
   {"ma_nguoi_dung": 5, "ten_nguoi_dung": "Hoàng Văn Em", "thong_tin_dang_nhap": "nv.em",
    "ma_vai_tro": 3, "ds_quyen": ["room:read", "device:control", "message:send", "alert:manage"],
    "ds_ma_phong_kho": [1, 2], "duoc_dieu_khien": false}
   ```

   `duoc_dieu_khien`: với nhân viên vận hành và quản lý kho, `true` khi **đang trong ca**, `false` khi chưa nhận ca; với chủ doanh nghiệp (không chấm công) luôn `true`. Dùng để khóa nút điều khiển (mục 6) **và** nút leo thang, xử lý cảnh báo (mục 7).
4. Đăng xuất: xóa token phía frontend (backend không lưu phiên).

### Gửi token

- **REST:** header `Authorization: Bearer <access_token>` ở **mọi** yêu cầu, trừ `/api/auth/login` và `/api/health`.
- **WebSocket:** trình duyệt không gắn được header, nên token đi trong tham số (dùng `encodeURIComponent`), ở cả hai kênh: `ws://localhost:8000/api/ws/storage-rooms/{room_id}?token=<access_token>` và `ws://localhost:8000/api/ws/notifications?token=<access_token>`.

Mẫu một hàm gọi API dùng chung:

```js
const API = import.meta.env.VITE_API_BASE_URL;

export async function api(path, options = {}) {
  const token = localStorage.getItem("access_token");
  const res = await fetch(API + path, {
    ...options,
    headers: { "Content-Type": "application/json", ...(token && { Authorization: `Bearer ${token}` }), ...options.headers },
  });
  if (res.status === 401) {
    localStorage.removeItem("access_token");
    window.location.assign("/login"); // token thiếu, sai hoặc hết hạn
  }
  return res;
}
```

### Lỗi đăng nhập và xác thực

| Mã | `detail` | Hiển thị gợi ý |
|---|---|---|
| 401 (đăng nhập) | `Invalid login or password` | "Sai tên đăng nhập hoặc mật khẩu" |
| 403 (đăng nhập) | `Account is locked` | "Tài khoản đã bị khóa, liên hệ chủ doanh nghiệp" |
| 401 (API khác) | `Not authenticated`, `Invalid or expired token`, `User not found` | Xóa token, về màn hình đăng nhập |
| 403 (API khác) | `Account is locked` | Tài khoản vừa bị khóa trong lúc dùng: xóa token, báo như trên |
| 422 | Danh sách lỗi theo trường | Ô trống hoặc quá dài |

Backend không tiết lộ tài khoản nào tồn tại hay bị khóa với người nhập sai mật khẩu: sai mật khẩu luôn là 401.

### Hiện chức năng theo vai trò

Dùng `ma_vai_tro` hoặc `ds_quyen` để ẩn/hiện mục menu (xem bản thiết kế 3 màn hình theo vai trò). Backend vẫn tự kiểm tra từng API, nên ẩn nút chỉ để giao diện gọn.

| Quyền | Vai trò có | Chức năng |
|---|---|---|
| `room:read`, `device:control`, `message:send`, `alert:manage` | Cả ba | Phòng, dashboard, điều khiển, tin nhắn, xử lý cảnh báo |
| `rule:manage`, `schedule:manage` | Quản lý kho, chủ doanh nghiệp | Tạo, sửa, xóa, gắn rule (mục 10) và lịch tự động (mục 11). Nhân viên vẫn **xem** được hai trang này |
| `user:manage`, `warehouse:manage`, `device:manage` | Chủ doanh nghiệp | Người dùng, cấu trúc kho, thiết bị |

### Cấu hình (`.env.local`)

```
VITE_API_BASE_URL=http://localhost:8000/api
VITE_WS_URL=ws://localhost:8000/api/ws/storage-rooms/{room_id}
VITE_WS_NOTIFICATIONS_URL=ws://localhost:8000/api/ws/notifications
```

Bỏ `VITE_DEV_USER_ID` và phần gắn `X-User-Id` / `?user_id=`. Trong lúc chuyển đổi, backend còn chấp nhận hai cách cũ khi đặt `AUTH_VIA_HEADER=true`; tài khoản mẫu đều có mật khẩu `Kho@12345`.

---

## 2. WebSocket

Có hai kênh, cùng cách xác thực và cùng dạng tin:

| Kênh | Mở khi | Dùng để |
|---|---|---|
| Phòng `/api/ws/storage-rooms/{room_id}` | Mở trang của một phòng, đóng khi rời trang | Cập nhật dữ liệu của trang phòng: biểu đồ, trạng thái, nút gạt, danh sách cảnh báo của phòng (mục 2.1) |
| Thông báo `/api/ws/notifications` | **Một lần** sau khi đăng nhập, giữ suốt phiên, đóng khi đăng xuất | Thông báo nổi (toast), số cảnh báo, tin nhắn mới, ở mọi trang (mục 2.2) |

### 2.1. Kênh phòng

Địa chỉ: `ws://localhost:8000/api/ws/storage-rooms/{room_id}?token=<access_token>` (mục 1). Token sai, hết hạn, tài khoản bị khóa hoặc phòng ngoài phạm vi thì kết nối bị từ chối ngay (trình duyệt báo mã 1006); khi đó gọi `GET /api/users/me` để biết có phải do token. Mọi tin có dạng `{"event": "...", "data": {...}}`. Thời gian là UTC dạng `...+00:00`.

| `event` | Khi nào | `data` | Frontend nên làm |
|---|---|---|---|
| `telemetry.created` | Có điểm đo mới của một cảm biến trong phòng | `ma_thiet_bi`, `feed_key`, `gia_tri_thong_so`, `thoi_gian_ghi` | Nối vào cuối `ban_ghi` của đúng thiết bị (như hiện tại) |
| `device.status_changed` | Thiết bị chuyển `HOAT_DONG` ↔ `MAT_KET_NOI` | `ma_thiet_bi`, `ma_phong_kho`, `ten_thiet_bi`, `trang_thai_hoat_dong`, `thoi_gian_cap_nhat` | Cập nhật trạng thái thiết bị đó ở thanh bên, dashboard, chi tiết |
| `device.created` | Chủ doanh nghiệp đăng ký thiết bị mới vào phòng | `ma_thiet_bi`, `feed_key`, `ma_phong_kho`, `la_cam_bien`, `trang_thai_hoat_dong` | Tải lại danh sách thiết bị; nếu là cảm biến thì tải lại `/readings` để có ô biểu đồ mới |
| `device.updated` | Sửa tên, vị trí, MAC, hoặc **chuyển phòng** | Như trên, thêm `ma_phong_kho_cu` | Tải lại danh sách thiết bị (và `/readings`). Chuyển phòng thì tin được gửi tới **cả phòng cũ và phòng mới** |
| `device.deactivated` | Thiết bị bị ngừng sử dụng | Như `device.created`, `trang_thai_hoat_dong = "NGUNG_SU_DUNG"` | Tải lại danh sách thiết bị; bỏ biểu đồ của thiết bị đó |
| `device.activated` | Thiết bị được dùng lại | Như `device.created`, `trang_thai_hoat_dong = "MAT_KET_NOI"` | Tải lại danh sách thiết bị |
| `device.state_changed` | Giá trị điều khiển hiện tại của quạt, máy nén đổi (theo phản hồi của bo mạch) | `ma_thiet_bi`, `ma_phong_kho`, `gia_tri_dieu_khien` (`1`, `0`), `thoi_gian_cap_nhat` | Đổi nút gạt của thiết bị đó (mục 6) |
| `device.command_executed` | Người dùng, rule hoặc lịch tự động gửi lệnh tới thiết bị trong phòng (đúng một trong ba mã khác `null`) | `ma_thiet_bi`, `ma_phong_kho`, `gia_tri`, `ket_qua`, `ma_nguoi_dung`, `ma_lich_trinh`, `ma_rule` | Không bắt buộc: hiện dòng "Quạt A1 vừa được bật theo rule" / "… theo lịch" để người xem biết vì sao nút gạt tự đổi |
| `alert.created` | Có cảnh báo mới trong phòng | Cảnh báo (mục 7) | Hiện thông báo, tăng số cảnh báo |
| `alert.escalated` | Cảnh báo được leo thang (bằng tay hoặc tự động sau 15 phút) | Cảnh báo, thêm `tu_dong` | Đổi nhãn trạng thái; quản lý, chủ doanh nghiệp: hiện thông báo nổi bật |
| `alert.resolved` | Cảnh báo được xử lý, hoặc hệ thống tự đóng (thiết bị kết nối lại) | Cảnh báo, thêm `tu_dong` | Bỏ thông báo, giảm số cảnh báo |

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
    case "device.state_changed":
      setControlValue(data.ma_thiet_bi, data.gia_tri_dieu_khien); // mục 6
      break;
    case "alert.created":
    case "alert.escalated":
      upsertAlert(data); // mục 7: thêm mới hoặc thay cảnh báo cùng ma_nhat_ki_canh_bao
      break;
    case "alert.resolved":
      hideAlert(data.ma_nhat_ki_canh_bao);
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

Tin `device.command_executed` có thể bỏ qua (rơi vào `default`). Danh sách thiết bị phía backend **tự cập nhật**. Thiết bị mới đăng ký hoặc vừa chuyển vào phòng sẽ có `telemetry.created` ngay, **không cần đóng và mở lại** WebSocket.

**Khi WebSocket mất kết nối:** kết nối lại, rồi gọi lại cả `/readings` **và** `/devices`, vì trong lúc mất kết nối có thể đã lỡ tin trạng thái hoặc thay đổi thiết bị.

Trên kênh phòng, các tin `alert.*` chỉ dùng để cập nhật danh sách cảnh báo của trang phòng (`upsertAlert`, `hideAlert`), **không** hiện thông báo nổi: thông báo nổi lấy từ kênh thông báo, nếu không người đang mở phòng sẽ thấy hai lần.

### 2.2. Kênh thông báo theo người dùng (nhiệm vụ 18)

```
ws://localhost:8000/api/ws/notifications?token=<access_token>
```

| `event` | Ai nhận | Frontend nên làm |
|---|---|---|
| `alert.created` | Mọi người xem được phòng của cảnh báo (chủ doanh nghiệp, quản lý phòng, nhân viên được phân công) | Thông báo nổi với `noi_dung` và `ten_phong_kho`; tải lại số cảnh báo |
| `alert.escalated` | Như trên | Quản lý, chủ doanh nghiệp (`ma_vai_tro` 1, 2): thông báo nổi bật "Cảnh báo đã leo thang: ..."; mọi vai trò: tải lại số cảnh báo |
| `alert.resolved` | Như trên | Tải lại số cảnh báo; có thể hiện "Đã xử lý: ..." nếu `tu_dong` là `false` và người xử lý không phải mình |
| `message.created` | Người nhận | Tăng số tin chưa đọc, thông báo nổi "Tin nhắn mới từ `ten_nguoi_gui`"; đang mở hộp thư thì tải lại |
| `message.confirmed` | Người gửi | Đổi trạng thái tin đã gửi thành "Đã xác nhận" |

Dữ liệu cảnh báo cùng dạng mục 7, tin nhắn cùng dạng `GET /api/messages`. Tin nhắn không còn cần hỏi lại định kỳ.

```js
let notifyWs, retry = 1000;
export function openNotifications(me) {
  const token = localStorage.getItem("access_token");
  notifyWs = new WebSocket(`${import.meta.env.VITE_WS_NOTIFICATIONS_URL}?token=${encodeURIComponent(token)}`);
  notifyWs.onopen = () => { retry = 1000; refreshAlertBadge(); refreshUnreadMessages(); }; // bù phần lỡ khi mất kết nối
  notifyWs.onmessage = (e) => {
    const { event, data } = JSON.parse(e.data);
    switch (event) {
      case "alert.created":
        toast(`${data.ten_phong_kho}: ${data.noi_dung}`);
        refreshAlertBadge(); // GET /api/alerts?chi_dang_mo=true&limit=1
        break;
      case "alert.escalated":
        if ([1, 2].includes(me.ma_vai_tro)) toast(`Cảnh báo đã leo thang: ${data.noi_dung}`, "warning");
        refreshAlertBadge();
        break;
      case "alert.resolved":
        refreshAlertBadge();
        break;
      case "message.created":
        toast(`Tin nhắn mới từ ${data.ten_nguoi_gui}`);
        refreshUnreadMessages();
        break;
      case "message.confirmed":
        markMessageConfirmed(data.ma_tin_nhan);
        break;
      default:
        break;
    }
  };
  notifyWs.onclose = (e) => {
    if (!localStorage.getItem("access_token")) return; // đã đăng xuất
    setTimeout(() => openNotifications(me), retry);     // mất mạng, backend khởi động lại: mở lại, giãn dần
    retry = Math.min(retry * 2, 30000);
  };
}
// Đăng xuất: xóa token rồi notifyWs.close()
```

- Bị từ chối (1006) thì gọi `GET /api/users/me`: 401 nghĩa là token hết hạn, về màn hình đăng nhập.
- Kênh không lưu tin chờ: tin phát ra khi người dùng chưa mở ứng dụng hoặc đang mất kết nối sẽ không gửi lại. Vì vậy luôn tải lại số cảnh báo, tin chưa đọc bằng REST khi kênh vừa mở.

---

## 3. Danh sách thiết bị (thanh bên và dashboard)

- Nguồn dữ liệu vẫn là `GET /api/storage-rooms/{room_id}/devices` (mặc định không có thiết bị `NGUNG_SU_DUNG`):

  ```json
  [{"ma_thiet_bi": 1, "ten_thiet_bi": "Nhiệt độ A1", "ten_phan_loai": "Cảm biến nhiệt độ",
    "don_vi_do": "°C", "trang_thai_hoat_dong": "HOAT_DONG", "gia_tri_dieu_khien": null},
   {"ma_thiet_bi": 12, "ten_thiet_bi": "Quạt A1", "ten_phan_loai": "Quạt thông gió",
    "don_vi_do": null, "trang_thai_hoat_dong": "HOAT_DONG", "gia_tri_dieu_khien": 1}]
  ```

- **Đổi cách cập nhật:**
  - Tải danh sách khi mở phòng.
  - Tải lại khi có `device.created`, `device.updated`, `device.deactivated`, `device.activated`.
  - Sửa trạng thái tại chỗ khi có `device.status_changed`.

  Việc hỏi lại mỗi 5 giây có thể giãn ra (ví dụ 60 giây) làm lưới an toàn, hoặc bỏ hẳn.
- Thanh bên đang mở nhiều phòng nhưng chỉ có WebSocket của phòng đang xem: các phòng khác vẫn hỏi lại định kỳ, hoặc tải lại khi người dùng mở phòng đó.
- Số đếm ở `GET /api/storage-rooms` (`so_luong_thiet_bi_dang_hoat_dong`) cũng thay đổi theo trạng thái. Tải lại khi nhận `device.status_changed` nếu đang hiển thị số này.

---

## 4. Trạng thái thiết bị

| Giá trị | Hiển thị gợi ý | Ý nghĩa |
|---|---|---|
| `HOAT_DONG` | Hoạt động (xanh) | Có tín hiệu trong 5 phút gần nhất |
| `MAT_KET_NOI` | Mất kết nối (cam/đỏ) | Không có tín hiệu quá 5 phút, **hoặc thiết bị mới đăng ký chưa gửi tín hiệu lần nào** |
| `NGUNG_SU_DUNG` | Ngừng sử dụng (xám) | Chủ doanh nghiệp đã ngừng thiết bị |

Thay đổi so với trước:

- **Thiết bị điều khiển (quạt, máy nén) nay có trạng thái thật.** Trước đây luôn `HOAT_DONG`; nay chuyển `MAT_KET_NOI` khi bo mạch không gửi tin trạng thái quá 5 phút. Giao diện điều khiển nên **khóa nút bật/tắt** khi thiết bị `MAT_KET_NOI` hoặc `NGUNG_SU_DUNG` (UC09-E1); backend cũng chặn và trả 409 (mục 6).
- **Thiết bị mới đăng ký bắt đầu ở `MAT_KET_NOI`.** Nếu `thoi_gian_hoat_dong_lan_cuoi` là `null`, nên hiện "Chưa kết nối lần nào" thay cho "Mất kết nối".
- **Pin** (`dung_luong_pin`) nay được bo mạch cập nhật mỗi phút, cho mọi thiết bị trên cùng bo mạch, kể cả quạt. Giá trị `null` nghĩa là chưa có, ví dụ vừa thay bo mạch.

Chi tiết thiết bị (`GET /api/devices/{device_id}`) đã có đủ trường để hiển thị:

```json
{"ma_thiet_bi": 12, "ten_thiet_bi": "Quạt A1", "dia_chi_mac": "30:83:98:7D:14:34", "feed_key": "a1-quat",
 "vi_tri_trong_phong": "Nắp thùng", "trang_thai_hoat_dong": "HOAT_DONG", "dung_luong_pin": 100,
 "thoi_gian_hoat_dong_lan_cuoi": "2026-12-26T05:00:00+00:00", "ma_phong_kho": 1, "ten_phong_kho": "Phòng cấp đông A1",
 "ten_phan_loai": "Quạt thông gió", "don_vi_do": null, "gia_tri_dieu_khien": 1,
 "thiet_lap_rule": [{"ma_rule": 5, "ten_rule": "Bật quạt khi quá nóng", "nguon_du_lieu": "SO_DO",
                     "ma_phan_loai_thiet_bi": 1, "gioi_han_tren": 6.0, "ma_xu_ly_tren": "BAT_THIET_BI",
                     "gioi_han_duoi": null, "ma_xu_ly_duoi": null}],
 "ban_ghi_moi_nhat": {"thoi_gian_ghi": "2026-12-26T04:58:12+00:00", "gia_tri_thong_so": 1}}
```

`thiet_lap_rule` **không còn** trường `ma_xu_ly`: mỗi ngưỡng có mã xử lý riêng (`ma_xu_ly_tren`, `ma_xu_ly_duoi`), kèm `nguon_du_lieu` (`SO_DO` số đo, `PIN` dung lượng pin). Hiển thị đầy đủ hơn và lịch đang áp dụng: mục 12.

`gia_tri_dieu_khien` là giá trị bo mạch **xác nhận** gần nhất của quạt, máy nén (số): `1` đang bật, `0` đang tắt, `null` chưa biết (bo mạch chưa phản hồi lần nào). Cảm biến luôn `null`.

Với quạt, máy nén, `ban_ghi_moi_nhat` là lần xác nhận gần nhất (giá trị kèm thời điểm), và `GET /api/devices/{device_id}/readings` trả **lịch sử bật/tắt** (`gia_tri_thong_so` 1/0, mới trước) thay vì lỗi 400 như trước. Có thể dùng để vẽ dải "đang chạy" theo thời gian; không vẽ chung với biểu đồ số đo.

Gợi ý hiển thị: trạng thái, pin, "Hoạt động lần cuối: <giờ Việt Nam>" (đổi từ UTC như các trường thời gian khác). Trang chi tiết đang mở cũng nên nghe `device.status_changed` của thiết bị đó, hoặc tải lại định kỳ.

---

## 5. Nhận ca, giao ca (nhiệm vụ 22)

Nhân viên vận hành và quản lý kho phải **nhận ca** trước khi điều khiển thiết bị. Chủ doanh nghiệp không chấm công (ẩn nút với `ma_vai_tro === 1`).

| Thao tác | Gọi | Kết quả |
|---|---|---|
| Nhận ca | `POST /api/attendance/check-in` `{"mat_khau": "..."}` | 201 + ca vừa mở |
| Giao ca | `POST /api/attendance/check-out` `{"mat_khau": "..."}` | 200 + ca vừa đóng |
| Ca đang mở của mình | `GET /api/attendance?chi_ca_mo=true` | `items` rỗng hoặc một ca |
| Lịch sử ca (mình; quản lý, chủ doanh nghiệp xem cả cấp dưới) | `GET /api/attendance?ma_nguoi_dung=&start=&end=&limit=&offset=` | `{"items", "total", "limit", "offset"}` |

```json
{"ma_nhat_ki_cham_cong": 7, "ma_nguoi_dung": 5, "ten_nguoi_dung": "Hoàng Văn Em",
 "thoi_gian_nhan_ca": "2026-12-27T01:00:00+00:00", "thoi_gian_giao_ca": null, "dang_mo": true}
```

- Cả hai nút đều **hỏi lại mật khẩu** (hộp thoại nhập mật khẩu), theo UC12.
- Sau khi nhận hoặc giao ca thành công, gọi lại `GET /api/users/me` để cập nhật `duoc_dieu_khien` và mở/khóa nút điều khiển, nút leo thang, xử lý cảnh báo.
- Gợi ý vị trí: đầu trang Tổng quan của nhân viên và quản lý kho ("Đang trong ca từ 08:00" + nút Giao ca, hoặc nút Nhận ca).

| Mã | `detail` | Hiển thị gợi ý |
|---|---|---|
| 400 | `Incorrect password` | "Mật khẩu không đúng" (**không** đăng xuất) |
| 409 | `A shift is already open` | "Bạn đang trong ca" (tải lại trạng thái ca) |
| 409 | `No open shift` | "Bạn chưa nhận ca" |
| 403 | `Only assigned staff or room managers can check in` | "Tài khoản chưa được phân công phòng nào" |
| 404 | `User not found` (lịch sử ca) | Người đó không thuộc quyền quản lý |

---

## 6. Điều khiển quạt, máy nén (nhiệm vụ 10)

### Khi nào hiện và khi nào khóa nút

- Chỉ hiện với thiết bị điều khiển (`don_vi_do === null`), ở chi tiết thiết bị và (nếu muốn) ở dashboard phòng.
- Vị trí nút gạt theo `gia_tri_dieu_khien` (mục 4); `null` thì hiện "Chưa rõ trạng thái". Giá trị này chỉ đổi khi bo mạch phản hồi qua feed `phan-hoi`, cho từng thiết bị.
- **Khóa nút** khi:

| Điều kiện | Lý do | Gợi ý hiển thị |
|---|---|---|
| `trang_thai_hoat_dong` khác `HOAT_DONG` | Thiết bị mất kết nối hoặc đã ngừng (UC09-E1) | "Thiết bị mất kết nối" |
| `duoc_dieu_khien === false` (từ `/users/me`) | Nhân viên vận hành, quản lý kho chưa nhận ca (UC09-E5) | "Nhận ca để điều khiển thiết bị" |
| Đang chờ kết quả lệnh trước | Mỗi thiết bị chỉ một lệnh chờ | Vòng xoay trên nút |

Khóa nút chỉ để giao diện rõ ràng; backend vẫn kiểm tra lại và trả lỗi như bảng dưới, vì API có thể được gọi thẳng và token còn hạn sau khi giao ca. Khi nhận ca hoặc giao ca (mục 5), gọi lại `GET /api/users/me` để cập nhật `duoc_dieu_khien`.

### Gửi lệnh

```
POST /api/devices/{device_id}/commands
{"gia_tri": 1}        // 1 = bật, 0 = tắt
```

Backend gửi lệnh tới bo mạch và **giữ yêu cầu cho tới khi bo mạch xác nhận** (thường dưới 2 giây, tối đa `COMMAND_TIMEOUT_SECONDS` của backend, mặc định hiện tại 30 giây). Đặt thời gian chờ của `fetch` lớn hơn giá trị này, ví dụ 35 giây, và hiện trạng thái "Đang gửi lệnh…".

Thành công:

```json
{"ma_thiet_bi": 12, "gia_tri": 1, "ket_qua": "THANH_CONG"}
```

| Mã | `detail` | Ý nghĩa | Hiển thị gợi ý |
|---|---|---|---|
| 200 | – | Bo mạch đã xác nhận | Đổi nút gạt; "Đã bật quạt" |
| 403 | `Check in before controlling devices` | Chưa nhận ca | "Nhận ca để điều khiển thiết bị" |
| 404 | `Device not found` | Thiết bị không tồn tại hoặc ngoài phạm vi | "Không tìm thấy thiết bị" |
| 409 | `Device is MAT_KET_NOI` / `Device is NGUNG_SU_DUNG` | Thiết bị không hoạt động | "Thiết bị mất kết nối, không gửi được lệnh" |
| 409 | `Another command for this device is in progress` | Có người khác vừa gửi lệnh | "Thiết bị đang xử lý lệnh khác, thử lại sau vài giây" |
| 422 | `Sensors cannot receive commands` hoặc lỗi trường | Gửi tới cảm biến, `gia_tri` khác 0/1 | Lỗi giao diện, không nên xảy ra |
| 502 | `Device reported a failure` | Bo mạch báo không làm được | "Thiết bị báo lỗi khi thực hiện lệnh" |
| 503 | `Not connected to Adafruit IO` | Backend mất kết nối tới Adafruit | "Hệ thống tạm thời không gửi được lệnh" |
| 504 | `Device did not respond in time` | Bo mạch không phản hồi trong thời gian chờ | "Thiết bị không phản hồi. Trạng thái chưa rõ", **không** đổi nút gạt |

- Chỉ lệnh thật sự gửi tới bo mạch mới được ghi vào nhật kí thao tác (200, 502, 504). Lệnh bị chặn (403, 404, 409, 422, 503) không được ghi.
- 504 không có nghĩa là thiết bị chưa đổi: bo mạch có thể đã làm nhưng phản hồi bị trễ. Backend tạo cảnh báo "Không phản hồi lệnh" (mục 7); nếu sau đó bo mạch phản hồi, `device.state_changed` cập nhật nút gạt và `alert.resolved` đóng cảnh báo.
- **Nguồn đúng của nút gạt là `gia_tri_dieu_khien` và sự kiện `device.state_changed`**, không phải lần bấm của người dùng. Trạng thái có thể đổi do người khác, do rule, do lịch tự động, do bo mạch khởi động lại hoặc do nút bấm tại chỗ.
- Người dùng tắt quạt mà rule vẫn thấy nhiệt độ vượt ngưỡng thì rule bật lại ở lần đo sau; lịch tự động thì không ép lại giữa khung giờ. Nên hiện dòng nhắc "Thiết bị đang gắn rule/lịch tự động" cạnh nút gạt (lấy từ mục 12).

---

## 7. Cảnh báo (nhiệm vụ 17, 18)

### Dạng một cảnh báo

REST và mọi sự kiện `alert.*` dùng cùng một dạng:

```json
{"ma_nhat_ki_canh_bao": 5, "ma_canh_bao": 1, "ten_phan_loai_canh_bao": "Vượt ngưỡng trên",
 "noi_dung": "Độ ẩm A1 đo được 97%, cao hơn ngưỡng trên 95%",
 "ma_thiet_bi": 2, "ten_thiet_bi": "Độ ẩm A1", "ma_phong_kho": 1, "ten_phong_kho": "Phòng cấp đông A1",
 "ma_rule": 3, "ten_rule": "Độ ẩm bảo quản", "gia_tri_canh_bao": 97.0, "nguong_canh_bao": 95.0, "don_vi_do": "%",
 "thoi_gian_phat": "2026-12-28T11:57:27+00:00", "trang_thai_xu_ly": "CHUA_XU_LY",
 "ma_nguoi_xu_ly": null, "ten_nguoi_xu_ly": null, "thoi_gian_xu_ly": null, "ghi_chu_xu_ly": null}
```

- `noi_dung` là câu hoàn chỉnh, hiện thẳng lên giao diện; thời gian trong câu đã là giờ Việt Nam, các trường thời gian khác vẫn là UTC.
- `nguong_canh_bao`: ngưỡng của rule **tại lúc phát** cảnh báo (rule sửa sau đó không đổi giá trị này); `null` với cảnh báo loại 3, 4. Gợi ý hiển thị "97 % (ngưỡng 95 %)".
- Sự kiện `alert.escalated`, `alert.resolved` có thêm `tu_dong`: `true` khi hệ thống tự làm (tự leo thang, thiết bị kết nối lại), `false` khi có người bấm.

| `ma_canh_bao` | Loại | Hiện có |
|---|---|---|
| 1, 2 | Vượt ngưỡng trên, dưới ngưỡng dưới | **Có** (rule engine, nhiệm vụ 11): tạo khi số đo **vừa** vượt qua ngưỡng, không lặp ở mỗi điểm đo. Không tự đóng: người dùng xử lý |
| 3 | Mất kết nối | **Có** (tự đóng khi thiết bị gửi lại) |
| 4 | Không phản hồi lệnh | **Có** (tự đóng khi bo mạch phản hồi lại) |
| 5 | Pin yếu | **Có** (rule nguồn `PIN`): tạo khi pin vừa xuống dưới ngưỡng |

Một rule có thể cùng lúc mở một cảnh báo loại 1 và một cảnh báo loại 2 trên cùng thiết bị; mỗi loại tối đa một cảnh báo đang mở.

| `trang_thai_xu_ly` | Hiển thị gợi ý |
|---|---|
| `CHUA_XU_LY` | Chưa xử lý (đỏ) |
| `DA_LEO_THANG` | Đã báo lên quản lý (cam) |
| `DA_XU_LY` | Đã xử lý (xám), kèm người, giờ và ghi chú xử lý |

### Danh sách cảnh báo

Thay đường cũ `GET /api/storage-rooms/{room_id}/alerts?status=open` (không tồn tại, đang trả 404) bằng:

```
GET /api/alerts?ma_phong_kho=1&chi_dang_mo=true
```

| Tham số | Ý nghĩa |
|---|---|
| `chi_dang_mo=true` | Chỉ cảnh báo chưa xử lý xong (`CHUA_XU_LY`, `DA_LEO_THANG`) |
| `trang_thai` | Một trạng thái cụ thể |
| `ma_phong_kho`, `ma_thiet_bi`, `ma_canh_bao` | Lọc theo phòng, thiết bị, loại |
| `ma_nguoi_xu_ly` | Người đã xử lý: chính mình hoặc cấp dưới |
| `start`, `end` | Theo thời gian phát (UTC, hoặc kèm múi giờ `+07:00`, viết `%2B` khi tự ghép URL) |
| `limit`, `offset` | 1–200 (mặc định 50), phân trang |

Trả `{"items": [...], "total": 12, "limit": 50, "offset": 0}`, mới trước. Bỏ trống `ma_phong_kho` là mọi phòng trong phạm vi: dùng cho trang "Cảnh báo" chung và số cảnh báo trên thanh bên.

- **Số cảnh báo đang mở:** `GET /api/alerts?chi_dang_mo=true&limit=1`, đọc `total`. Quản lý, chủ doanh nghiệp: thêm huy hiệu riêng `GET /api/alerts?trang_thai=DA_LEO_THANG&limit=1`.
- Gọi khi mở trang, khi kênh thông báo vừa mở, và sau mỗi tin `alert.*` trên kênh thông báo (mục 2.2). Không cần hỏi lại định kỳ.

### Chi tiết cảnh báo

`GET /api/alerts/{id}` trả cảnh báo kèm `lenh_lien_quan` (dạng như nhật kí thao tác, mục 9), mới trước:

- Cảnh báo theo rule: lệnh rule đã gửi tới thiết bị cùng phòng trong lúc cảnh báo còn mở, ví dụ "Rule *Bật quạt khi quá nóng* đã bật Quạt A2".
- Cảnh báo "Không phản hồi lệnh": lệnh hết thời gian chờ đã gây ra cảnh báo.
- Cảnh báo mất kết nối: rỗng.

### Leo thang, xử lý

```
PATCH /api/alerts/{id}
{"trang_thai_xu_ly": "DA_LEO_THANG", "ghi_chu_xu_ly": "Cần quản lý kiểm tra máy hút ẩm"}   // ghi chú không bắt buộc
{"trang_thai_xu_ly": "DA_XU_LY", "ghi_chu_xu_ly": "Đã chỉnh máy hút ẩm"}                  // ghi chú bắt buộc
```

- Mọi vai trò leo thang, xử lý được cảnh báo trong phạm vi; nhân viên vận hành, quản lý kho phải **đang trong ca**. Hiện nút theo `ds_quyen` có `alert:manage`, khóa nút khi `duoc_dieu_khien === false` với dòng "Nhận ca để xử lý cảnh báo". Xem cảnh báo thì không cần ca.
- Nút "Leo thang" chỉ hiện ở `CHUA_XU_LY`; nút "Xử lý" ở `CHUA_XU_LY` và `DA_LEO_THANG`; `DA_XU_LY` thì không còn nút. Xử lý mở hộp thoại nhập ghi chú (bắt buộc).
- Thành công trả cảnh báo sau khi đổi; mọi người xem được phòng nhận `alert.escalated` / `alert.resolved` qua kênh thông báo (và kênh phòng nếu đang mở phòng).
- Cảnh báo chưa xử lý quá 15 phút (`ALERT_ESCALATE_MINUTES` phía backend) **tự leo thang**: nhận `alert.escalated` với `tu_dong: true`.

| Mã | `detail` | Hiển thị gợi ý |
|---|---|---|
| 403 | `Check in before handling alerts` | "Nhận ca để xử lý cảnh báo" (gọi lại `/users/me`) |
| 403 | `Only managers or owners can resolve alerts` | Không xảy ra với quyền hiện tại; ẩn nút nếu `ds_quyen` thiếu `alert:manage` |
| 404 | `Alert not found` | "Không tìm thấy cảnh báo" |
| 409 | `Alert is already resolved` / `Alert is already escalated` | Người khác vừa xử lý: tải lại cảnh báo |
| 422 | Lỗi trường (thiếu ghi chú khi xử lý) | Đánh dấu ô ghi chú |

### Thông báo tức thời

- **Thông báo nổi và số cảnh báo:** từ kênh thông báo (mục 2.2), ở mọi trang.
- **Danh sách cảnh báo của trang phòng:** từ kênh phòng (mục 2.1): `alert.created`, `alert.escalated` thì thêm hoặc thay theo `ma_nhat_ki_canh_bao`; `alert.resolved` thì bỏ khỏi danh sách đang mở, hoặc đổi nhãn "Đã xử lý" kèm người và ghi chú nếu đang mở chi tiết.
- Trang "Cảnh báo" chung (mọi phòng): dùng tin `alert.*` của kênh thông báo để cập nhật danh sách.
- Cảnh báo chỉ hiện trong ứng dụng; chưa có email, SMS, push.

---

## 8. Màn hình quản lý thiết bị (mới, chỉ chủ doanh nghiệp)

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
| `dia_chi_mac` | **Có** | MAC của **bo mạch** (firmware in ra khi khởi động), dạng `AA:BB:CC:DD:EE:FF`. Các thiết bị trên cùng bo mạch dùng chung MAC; nên cho chọn lại MAC đã dùng trong phòng để tránh gõ sai |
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
| 422 | Danh sách lỗi theo trường (`feed_key`, `dia_chi_mac`...); thiếu `dia_chi_mac` cũng là 422 | Đánh dấu ô bị lỗi |
| 409 | `Set dia_chi_mac before activating this device` | "Nhập địa chỉ MAC trước khi dùng lại thiết bị" (thiết bị cũ chưa có MAC) |

Sau khi thêm, sửa, ngừng hoặc dùng lại thành công, mọi trình duyệt đang mở phòng liên quan sẽ nhận sự kiện `device.*` qua WebSocket (mục 2), nên không cần tự đồng bộ giữa các tab.

---

## 9. Màn hình nhật kí (nhiệm vụ 20)

Ba loại nhật kí, mỗi loại một API, cùng kiểu trả `{"items", "total", "limit", "offset"}` (mới trước) và cùng tham số `start`, `end`, `limit`, `offset`:

| Tab | Gọi | Ai thấy gì |
|---|---|---|
| Thao tác (lệnh bật/tắt) | `GET /api/audit-logs/operations` | Mọi lệnh trên thiết bị của các phòng trong phạm vi, kể cả của lịch, rule |
| Cảnh báo | `GET /api/alerts` (mục 7) | Cảnh báo của các phòng trong phạm vi |
| Chấm công | `GET /api/attendance` (mục 5) | Nhân viên: ca của mình; quản lý, chủ doanh nghiệp: thêm cấp dưới |

Bộ lọc của nhật kí thao tác: `ma_phong_kho`, `ma_thiet_bi`, `ma_nguoi_dung` (người thực hiện: chính mình hoặc cấp dưới, UC07), `tac_nhan` (`NGUOI_DUNG`, `LICH_TRINH`, `RULE`), `ma_thao_tac` (1 Bật, 2 Tắt, 3 Đặt giá trị), `ket_qua` (`THANH_CONG`, `THAT_BAI`, `HET_THOI_GIAN`, `BO_QUA`).

```json
{"ma_nhat_ki_thao_tac": 5, "thoi_gian_ghi": "2026-12-28T10:27:27+00:00",
 "ma_thiet_bi": 6, "ten_thiet_bi": "Quạt A2", "ma_phong_kho": 2, "ten_phong_kho": "Phòng mát A2",
 "tac_nhan": "NGUOI_DUNG", "ten_tac_nhan": "Hoàng Văn Em", "ma_nguoi_dung": 5, "ma_lich_trinh": null, "ma_rule": null,
 "ma_thao_tac": 2, "ten_thao_tac": "Tắt", "thong_so_goc": "1", "thong_so_moi": "0", "ket_qua_thao_tac": "THANH_CONG",
 "ghi_chu": null}
```

Dòng `BO_QUA` (chỉ của lịch tự động): lịch đến mốc nhưng không cần gửi lệnh. `ghi_chu` cho biết lý do, ví dụ:

```json
{"tac_nhan": "LICH_TRINH", "ten_tac_nhan": "Xả đá hằng ngày", "ma_lich_trinh": 1,
 "ma_thao_tac": 2, "ten_thao_tac": "Tắt", "thong_so_goc": "0", "thong_so_moi": "0",
 "ket_qua_thao_tac": "BO_QUA", "ghi_chu": "Thiết bị đã ở trạng thái cần đặt"}
```

- Gợi ý cột: Thời gian (giờ Việt Nam), Thiết bị, Phòng, Người/lịch/rule (`ten_tac_nhan` kèm biểu tượng theo `tac_nhan`), Thao tác, "`thong_so_goc` → `thong_so_moi`", Kết quả (xanh `THANH_CONG`, đỏ `THAT_BAI`, cam `HET_THOI_GIAN`, xám "Bỏ qua" `BO_QUA`), Ghi chú (`ghi_chu`, chỉ có ở dòng `BO_QUA`).
- Ô chọn người: lấy từ `GET /api/users` (quản lý, chủ doanh nghiệp); nhân viên chỉ có chính mình nên ẩn ô này.
- Ô chọn phòng, thiết bị: từ `GET /api/storage-rooms`, `GET /api/storage-rooms/{id}/devices?include_inactive=true` (thiết bị đã ngừng vẫn có nhật kí).
- Lỗi: 404 khi lọc theo phòng, thiết bị, người ngoài phạm vi; 400 `start must be before end`; 422 khi giá trị lọc sai (ví dụ `tac_nhan` lạ).
- Lệnh bị chặn (chưa nhận ca, thiết bị mất kết nối...) **không** có trong nhật kí, vì chưa được gửi tới bo mạch. Riêng lịch tự động ghi thêm dòng `BO_QUA` cho mốc không cần gửi lệnh.

---

## 10. Trang Rule cảnh báo (nhiệm vụ 11)

Rule là bộ ngưỡng gắn cho thiết bị: số đo (hoặc pin) vượt ngưỡng thì tạo cảnh báo và/hoặc bật, tắt quạt, máy nén **cùng phòng, gắn cùng rule**. Một rule dùng chung được cho nhiều thiết bị; sửa rule là đổi cho mọi thiết bị đang gắn.

### Ai làm được gì

| | Nhân viên vận hành | Quản lý kho | Chủ doanh nghiệp |
|---|---|---|---|
| Xem danh sách, chi tiết | Được | Được | Được |
| Tạo, gắn, gỡ thiết bị | 403 | Thiết bị trong phòng mình phụ trách | Thiết bị trong kho mình sở hữu |
| Sửa, xóa | 403 | Khi `duoc_sua === true` | Khi `duoc_sua === true` |

Hiện nút theo `ds_quyen` có `rule:manage` và trường `duoc_sua` của từng rule.

- **Mẫu chuẩn** (`la_mau: true`, rule 1–7): ai cũng thấy và gắn được cho thiết bị của mình, **không ai sửa, xóa được** (403). Muốn ngưỡng khác thì tạo rule mới.
- Rule người dùng tạo chỉ hiện khi có ít nhất một thiết bị đang gắn thuộc phòng mình; `ds_thiet_bi` chỉ gồm thiết bị trong phạm vi.
- `duoc_sua` là `false` khi rule đang gắn cả thiết bị ngoài phạm vi người xem (quản lý phòng khác dùng chung).

### API

| Thao tác | Gọi |
|---|---|
| Dữ liệu cho form | `GET /api/rule-types` |
| Danh sách | `GET /api/rules?ma_phong_kho=&ma_thiet_bi=&nguon_du_lieu=&ma_phan_loai_thiet_bi=&la_mau=` (mọi tham số không bắt buộc) |
| Chi tiết | `GET /api/rules/{id}` |
| Tạo (kèm thiết bị) | `POST /api/rules` → 201 |
| Sửa | `PUT /api/rules/{id}` |
| Xóa | `DELETE /api/rules/{id}` → 204 |
| Gắn thêm thiết bị | `POST /api/rules/{id}/devices` `{"ma_thiet_bi": 12}` → 201 |
| Gỡ thiết bị | `DELETE /api/rules/{id}/devices/{device_id}` → `{"da_xoa_rule": false, "rule": {...}}` |

`GET /api/rule-types`:

```json
{"nguon_du_lieu": [{"ma": "SO_DO", "mo_ta": "Số đo của cảm biến, ..."}, {"ma": "PIN", "mo_ta": "Dung lượng pin (%) ..."}],
 "loai_cam_bien": [{"ma_phan_loai_thiet_bi": 1, "ten_phan_loai": "Cảm biến nhiệt độ", "don_vi_do": "°C"}, ...],
 "ma_xu_ly": [{"ma_xu_ly": "CANH_BAO", "ten": "Cảnh báo", "canh_bao": true, "lenh": null, "nguon_du_lieu": ["SO_DO", "PIN"]},
              {"ma_xu_ly": "BAT_THIET_BI", "ten": "Bật thiết bị điều khiển", "canh_bao": false, "lenh": 1, "nguon_du_lieu": ["SO_DO"]},
              {"ma_xu_ly": "TAT_THIET_BI", ...}, {"ma_xu_ly": "CANH_BAO_VA_BAT", ...}, {"ma_xu_ly": "CANH_BAO_VA_TAT", ...}]}
```

Lọc ô chọn mã xử lý theo nguồn đang chọn (`nguon_du_lieu` của từng mã).

Một rule:

```json
{"ma_rule": 9, "ten_rule": "Thử quạt A1", "thong_tin_mo_ta": null, "la_mau": false,
 "nguon_du_lieu": "SO_DO", "ma_phan_loai_thiet_bi": 1, "ten_phan_loai": "Cảm biến nhiệt độ", "don_vi_do": "°C",
 "gioi_han_tren": -25.0, "ma_xu_ly_tren": "CANH_BAO_VA_BAT", "gioi_han_duoi": -40.0, "ma_xu_ly_duoi": "CANH_BAO",
 "co_lenh_dieu_khien": true, "duoc_sua": true,
 "ds_thiet_bi": [{"ma_thiet_bi": 1, "ten_thiet_bi": "Nhiệt độ A1", "ma_phong_kho": 1, "ten_phong_kho": "Phòng cấp đông A1",
                  "trang_thai_hoat_dong": "HOAT_DONG", "ten_phan_loai": "Cảm biến nhiệt độ", "la_cam_bien": true},
                 {"ma_thiet_bi": 12, "ten_thiet_bi": "Quạt A1", ..., "la_cam_bien": false}]}
```

Gợi ý hiển thị: "Trên −25 °C: cảnh báo và bật quạt · Dưới −40 °C: cảnh báo"; nhãn "Mẫu chuẩn" khi `la_mau`; rule pin hiện đơn vị `%`.

### Form tạo

```json
{"ten_rule": "Thử quạt A1", "nguon_du_lieu": "SO_DO", "ma_phan_loai_thiet_bi": 1,
 "gioi_han_tren": -25, "ma_xu_ly_tren": "CANH_BAO_VA_BAT",
 "gioi_han_duoi": -40, "ma_xu_ly_duoi": "CANH_BAO",
 "ds_ma_thiet_bi": [1, 12]}
```

- Có **ít nhất một** ngưỡng; mỗi ngưỡng đi kèm mã xử lý của nó; ngưỡng dưới nhỏ hơn ngưỡng trên.
- `SO_DO`: bắt buộc `ma_phan_loai_thiet_bi` (loại cảm biến). `PIN`: bỏ trống loại, **chỉ ngưỡng dưới**, từ 0 đến 100.
- `ds_ma_thiet_bi` bắt buộc, không trùng. Cảm biến phải **cùng loại** với rule. Quạt, máy nén chỉ gắn được khi rule có mã gửi lệnh (`co_lenh_dieu_khien`), và chỉ được điều khiển khi rule cũng gắn một cảm biến cùng phòng.
- Gợi ý ô chọn thiết bị: cảm biến lọc theo loại đã chọn; thiết bị điều khiển chỉ hiện khi mã xử lý có `lenh`.

Phản hồi 201 là rule vừa tạo, thêm `canh_bao_cau_hinh` (danh sách câu nhắc, **không phải lỗi**), ví dụ "Quạt A2 đang có lịch tự động (...)" hoặc "Chưa có cảm biến cùng phòng gắn rule này: rule chưa điều khiển Quạt A1". Hiện các câu này sau khi lưu. `POST .../devices` cũng trả `canh_bao_cau_hinh`.

### Form sửa

`PUT /api/rules/{id}` nhận `ten_rule`, `thong_tin_mo_ta`, `gioi_han_tren`, `ma_xu_ly_tren`, `gioi_han_duoi`, `ma_xu_ly_duoi`; không gửi hoặc `null` là không đổi. Muốn **bỏ hẳn** một ngưỡng: gửi `"bo_nguong_tren": true` hoặc `"bo_nguong_duoi": true`. `nguon_du_lieu` và loại cảm biến không sửa được (tạo rule mới).

### Lỗi

| Mã | `detail` | Hiển thị gợi ý |
|---|---|---|
| 403 | `Only managers or owners can manage rules` | Ẩn nút với nhân viên |
| 403 | `Template rules are read-only; create a new rule instead` | "Rule mẫu chỉ đọc, hãy tạo rule mới" |
| 403 | `Rule is used by devices outside your scope; ...` | "Rule đang dùng chung với phòng khác, không sửa được" |
| 404 | `Rule not found`, `Device not found`, `Device is not assigned to this rule` | Tải lại danh sách |
| 409 | `Device ... is NGUNG_SU_DUNG` | "Thiết bị đã ngừng sử dụng" |
| 409 | `Device already uses this rule` | "Thiết bị đã gắn rule này" |
| 409 | `Remove control devices from this rule before removing its control actions` | Gỡ quạt, máy nén trước khi bỏ mã gửi lệnh |
| 409 | `Rule has alerts or operation logs; remove its devices instead` | Rule đã có lịch sử: không xóa, chỉ gỡ thiết bị |
| 422 | `Rule applies to ..., device ... is ...`, `Rule has no control action, ...`, thông báo tiếng Việt từ CSDL, lỗi theo trường | Đánh dấu ô lỗi |

Gỡ thiết bị cuối cùng của rule người dùng tạo: rule tự xóa nếu chưa có lịch sử (`da_xoa_rule: true`), ngược lại rule bị ẩn (`rule: null`).

---

## 11. Trang Lịch tự động (nhiệm vụ 16)

Lịch bật, tắt quạt, máy nén theo giờ: một thao tác lúc **bắt đầu**, một thao tác lúc **kết thúc** khung giờ, lặp theo ngày trong tuần. Phân quyền, mẫu chuẩn (lịch 1, 2), phạm vi và `duoc_sua` giống rule (mục 10), quyền `schedule:manage`.

### API

| Thao tác | Gọi |
|---|---|
| Dữ liệu cho form | `GET /api/schedule-types` |
| Danh sách | `GET /api/schedules?ma_phong_kho=&ma_thiet_bi=&la_mau=` |
| Chi tiết | `GET /api/schedules/{id}` |
| Tạo (kèm thiết bị) | `POST /api/schedules` → 201 |
| Sửa | `PUT /api/schedules/{id}` |
| Xóa | `DELETE /api/schedules/{id}` → 204 |
| Gắn thêm thiết bị | `POST /api/schedules/{id}/devices` `{"ma_thiet_bi": 12}` → 201 |
| Gỡ thiết bị | `DELETE /api/schedules/{id}/devices/{device_id}` → `{"da_xoa_lich", "lich", "canh_bao_cau_hinh"}` |

`GET /api/schedule-types`:

```json
{"mui_gio": "UTC+07:00", "ngay_trong_tuan": ["T2", "T3", "T4", "T5", "T6", "T7", "CN"],
 "ma_xu_ly": [{"ma_xu_ly": "BAT_THIET_BI", "ten": "Bật thiết bị", "gia_tri": 1, "dung_luc_bat_dau": true, "dung_luc_ket_thuc": true},
              {"ma_xu_ly": "TAT_THIET_BI", "ten": "Tắt thiết bị", "gia_tri": 0, "dung_luc_bat_dau": true, "dung_luc_ket_thuc": true},
              {"ma_xu_ly": "KHOI_PHUC", "ten": "Khôi phục giá trị trước khi lịch bắt đầu", "gia_tri": null,
               "dung_luc_bat_dau": false, "dung_luc_ket_thuc": true}]}
```

Một lịch:

```json
{"ma_lich_trinh": 2, "ten_lich_trinh": "Thông gió ban đêm", "thong_tin_mo_ta": "...", "la_mau": true,
 "thoi_gian_bat_dau": "22:00", "thoi_gian_ket_thuc": "06:00", "qua_dem": true,
 "thoi_gian_trong_tuan": ["T2", "T3", "T4", "T5", "T6", "T7", "CN"],
 "ma_xu_ly_bat_dau": "BAT_THIET_BI", "ma_xu_ly_ket_thuc": "TAT_THIET_BI",
 "dang_trong_khung_gio": false, "lan_bat_dau_tiep_theo": "2026-12-30T22:00:00+07:00", "duoc_sua": false,
 "ds_thiet_bi": [{"ma_thiet_bi": 6, "ten_thiet_bi": "Quạt A2", "ma_phong_kho": 2, "ten_phong_kho": "Phòng mát A2",
                  "trang_thai_hoat_dong": "HOAT_DONG", "ten_phan_loai": "Quạt thông gió", "gia_tri_dieu_khien": 1}]}
```

- **Giờ là giờ Việt Nam, dạng `HH:MM`**, không đổi múi giờ khi hiển thị (khác các trường thời gian UTC khác). Riêng `lan_bat_dau_tiep_theo` là thời điểm đầy đủ kèm `+07:00`.
- `qua_dem: true` khi giờ kết thúc nhỏ hơn giờ bắt đầu: hiện "22:00 – 06:00 (hôm sau)". Ngày trong tuần tính theo **giờ bắt đầu**.
- `dang_trong_khung_gio`: hiện nhãn "Đang chạy".

### Form tạo, sửa

```json
{"ten_lich_trinh": "Thử quạt A1", "thoi_gian_bat_dau": "20:12", "thoi_gian_ket_thuc": "20:15",
 "thoi_gian_trong_tuan": ["T3"], "ma_xu_ly_bat_dau": "BAT_THIET_BI", "ma_xu_ly_ket_thuc": "KHOI_PHUC",
 "ds_ma_thiet_bi": [12]}
```

- Giờ `HH:MM`, không giây, không múi giờ; giờ kết thúc khác giờ bắt đầu. `thoi_gian_trong_tuan` bỏ trống là cả tuần; gửi danh sách thì ít nhất một ngày, không trùng.
- `KHOI_PHUC` chỉ dùng cho mốc kết thúc; mã bắt đầu khác mã kết thúc.
- Chỉ gắn **quạt, máy nén** (cảm biến: 422). Một thiết bị **không** được có hai lịch trùng khung giờ (409, kể cả lịch qua đêm); hai lịch liền nhau (05:00–06:00 và 06:00–07:00) được phép.
- `PUT /api/schedules/{id}`: các trường như trên trừ `ds_ma_thiet_bi`; không gửi hoặc `null` là không đổi. Áp dụng từ phút kế tiếp cho mọi thiết bị đang gắn.
- Phản hồi tạo, sửa, gắn có `canh_bao_cau_hinh`: thiết bị đang gắn rule điều khiển (rule và lịch có thể đặt trạng thái ngược nhau), hoặc lịch đang trong khung giờ (thao tác lúc bắt đầu chạy trong vòng một phút). Gỡ thiết bị giữa khung giờ cũng nhắc: thao tác lúc kết thúc sẽ không chạy cho thiết bị đó.

Ô chọn thiết bị: lấy thiết bị điều khiển (`don_vi_do === null`) từ `GET /api/storage-rooms/{room_id}/devices`.

### Lịch chạy thế nào (để giải thích trên giao diện)

- Backend xét mỗi phút. Lệnh chỉ gửi khi giá trị hiện tại khác giá trị cần đặt; không cần gửi thì nhật kí có dòng `BO_QUA` kèm lý do (mục 9).
- `KHOI_PHUC` đặt lại giá trị trước lúc bắt đầu, chỉ khi lệnh lúc bắt đầu thành công **và** chưa ai đổi giá trị giữa khung giờ.
- Người dùng đổi tay giữa khung giờ thì lịch không ép lại.
- Lệnh hết thời gian chờ không gửi lại; có cảnh báo "Không phản hồi lệnh".

### Lỗi

| Mã | `detail` | Hiển thị gợi ý |
|---|---|---|
| 403 | `Only managers or owners can manage schedules` | Ẩn nút với nhân viên |
| 403 | `Template schedules are read-only; ...` / `Schedule is used by devices outside your scope; ...` | Như rule |
| 404 | `Schedule not found`, `Device not found`, `Device is not assigned to this schedule` | Tải lại |
| 409 | `Device N already has schedule M (...) in an overlapping time window` | "Thiết bị đã có lịch trùng khung giờ" |
| 409 | `Device already uses this schedule`, `Device ... is NGUNG_SU_DUNG` | Như rule |
| 409 | `Schedule has operation logs; remove its devices instead` | Lịch đã chạy: không xóa, chỉ gỡ thiết bị |
| 422 | `Schedules only apply to control devices, ...`, lỗi theo trường (giờ, ngày, mã xử lý) | Đánh dấu ô lỗi |

---

## 12. Rule, lịch trên chi tiết thiết bị

Thêm hai thẻ vào trang chi tiết thiết bị (mọi vai trò xem được):

| Thẻ | Gọi | Hiển thị |
|---|---|---|
| Rule đang áp dụng | `GET /api/rules?ma_thiet_bi={id}` (hoặc `thiet_lap_rule` của `GET /api/devices/{id}`) | Tên, ngưỡng và mã xử lý từng phía; nhãn "Mẫu chuẩn" |
| Lịch đang áp dụng | `GET /api/schedules?ma_thiet_bi={id}` (chỉ quạt, máy nén) | Khung giờ, ngày, thao tác bắt đầu/kết thúc, "Đang chạy" |

Quản lý kho, chủ doanh nghiệp: thêm nút "Gắn rule", "Gắn lịch" (mở danh sách để chọn, gọi `POST .../devices`) và "Gỡ" trên từng dòng.

---

## 13. Kiểm tra sau khi sửa

Chạy backend, đăng nhập `chu.an` (mật khẩu `Kho@12345`), mở dashboard phòng 1, và mở `/docs` ở tab khác (bấm **Authorize**, dán token lấy từ `POST /api/auth/login`):

| # | Làm (ở `/docs` hoặc Adafruit) | Giao diện phải |
|---|---|---|
| 1 | Add Data vào `a1-nhiet-do` trên io.adafruit.com | Biểu đồ nhiệt độ có điểm mới; **không** có điểm rỗng nào |
| 2 | `POST /api/devices` một cảm biến mới vào phòng 1 | Thanh bên có thiết bị mới, trạng thái "Chưa kết nối" / "Mất kết nối", không cần tải lại trang |
| 3 | Add Data vào feed của thiết bị mới | Thiết bị chuyển **Hoạt động**; dashboard có biểu đồ và điểm mới |
| 4 | `PUT /api/devices/{id}` chuyển sang phòng 2 | Thiết bị biến khỏi phòng 1; mở phòng 2 thấy thiết bị |
| 5 | `DELETE /api/devices/{id}` | Thiết bị biến khỏi danh sách; màn hình quản lý (có `include_inactive=true`) hiện "Ngừng sử dụng" |
| 6 | Tắt bo mạch (hoặc ngừng gửi `trang-thai`) hơn 5 phút | Quạt A1 chuyển **Mất kết nối**, nút điều khiển bị khóa |
| 7 | Tắt rồi bật lại backend khi dashboard đang mở | WebSocket kết nối lại, dữ liệu và trạng thái được tải lại |
| 8 | Đăng nhập `ql.cuong` (quản lý kho) | Không thấy các nút quản lý thiết bị |
| 9 | Đăng nhập sai mật khẩu; đăng nhập `nv.khoa` | "Sai tên đăng nhập hoặc mật khẩu"; "Tài khoản đã bị khóa" |
| 10 | Xóa token trong `localStorage` rồi tải lại trang | Về màn hình đăng nhập, không có vòng lặp gọi API lỗi |
| 11 | Đăng nhập `nv.em`, giao ca (nhập mật khẩu) | Nút điều khiển bị khóa, có dòng "Nhận ca để điều khiển thiết bị". Nhận ca lại thì nút mở |
| 11a | Nhận ca với mật khẩu sai | "Mật khẩu không đúng", **vẫn** đăng nhập |
| 12 | `chu.an` bật Quạt A1, bo mạch (hoặc lệnh A6 trong `firmware/adafruit.http`) xác nhận | Vòng xoay rồi "Đã bật quạt"; nút gạt ở vị trí bật; tab thứ hai đang mở cùng phòng cũng đổi nút gạt |
| 13 | Bật quạt mà bo mạch không phản hồi | Sau thời gian chờ (`COMMAND_TIMEOUT_SECONDS`, mặc định 30 giây): "Thiết bị không phản hồi", nút gạt **không** đổi; có thông báo cảnh báo "Không phản hồi lệnh" |
| 14 | Tắt bo mạch (hoặc ngừng gửi `trang-thai`) hơn 5 phút | Có thông báo "Mất kết nối"; gửi lại thì thông báo biến mất |
| 15 | Console và log backend | Không còn lỗi 404 lặp lại của `/alerts`, không có 401 ngoài lúc token hết hạn |
| 16 | Mở phòng 1 với `nv.em` | Khối cảnh báo hiện các cảnh báo chưa xử lý từ `GET /api/alerts`, kể cả cảnh báo có trước khi mở trang |
| 17 | `nv.em` (đang trong ca) bấm "Leo thang" một cảnh báo | Nhãn thành "Đã báo lên quản lý"; tab `ql.cuong` cùng phòng đổi theo |
| 18 | `nv.em` giao ca | Nút leo thang, xử lý bị khóa, có dòng "Nhận ca để xử lý cảnh báo" |
| 19 | `ql.cuong` bấm "Xử lý", để trống ghi chú; rồi nhập ghi chú | Báo thiếu ghi chú; sau đó cảnh báo thành "Đã xử lý", có tên người và ghi chú, số cảnh báo giảm |
| 20 | Hai tab cùng bấm xử lý một cảnh báo | Tab sau nhận 409, tự tải lại và thấy "Đã xử lý" |
| 21 | Màn hình nhật kí, tab Thao tác, lọc "Rule" | Có dòng "Bật quạt khi quá nóng – Bật Quạt A2" |
| 22 | `ql.cuong` lọc nhật kí thao tác theo `nv.em` | Chỉ lệnh của `nv.em`; ô chọn người không có tài khoản ngoài phạm vi |
| 23 | `chu.an` ở trang Tổng quan (không mở phòng nào); `nv.em` leo thang một cảnh báo phòng 1 | `chu.an` thấy thông báo nổi "Cảnh báo đã leo thang", số cảnh báo đổi |
| 24 | `chu.an` đang mở phòng 1 khi có cảnh báo mới ở phòng 1 | Đúng **một** thông báo nổi; danh sách cảnh báo của phòng có cảnh báo mới |
| 25 | `ql.dung` (phòng 3) mở ứng dụng khi có cảnh báo phòng 1 | Không có thông báo |
| 26 | `chu.an` gửi tin cho `ql.dung`; `ql.dung` xác nhận | `ql.dung` thấy "Tin nhắn mới từ ..." mà không tải lại trang; tin trong hộp thư đã gửi của `chu.an` đổi "Đã xác nhận" |
| 27 | Tắt rồi bật lại backend | Kênh thông báo tự mở lại; số cảnh báo, tin chưa đọc đúng |
| 28 | Đăng xuất | Kênh thông báo đóng, không tự mở lại |
| 29 | `ql.cuong` mở trang Rule | Thấy rule mẫu (không có nút Sửa, Xóa) và rule gắn thiết bị phòng 1, 2; `nv.em` thấy cùng danh sách nhưng không có nút nào |
| 30 | `ql.cuong` tạo rule nhiệt độ cho Nhiệt độ A1 và Quạt A1 | 201; hiện các dòng `canh_bao_cau_hinh` nếu có |
| 31 | Add Data vào `a1-nhiet-do` vượt ngưỡng trên của rule vừa tạo | Có thông báo cảnh báo loại 1 kèm ngưỡng; quạt tự bật, nút gạt đổi, nhật kí có dòng tác nhân "Rule" |
| 32 | `ql.cuong` tạo lịch cho Quạt A2 05:00–07:00 | Báo "Thiết bị đã có lịch trùng khung giờ" (trùng lịch 2) |
| 33 | Tạo lịch cho Quạt A1 bắt đầu sau 2 phút, kết thúc sau 5 phút | Quạt đổi đúng giờ; nhật kí có dòng tác nhân "Lịch" (hoặc "Bỏ qua" khi quạt đã ở đúng trạng thái) |
| 34 | Xóa lịch vừa chạy | Báo "Lịch đã chạy, chỉ gỡ thiết bị được" |
