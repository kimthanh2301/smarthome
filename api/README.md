# Smart Home API – Flutter Integration Guide

Base URL: `https://<server>:8443`  
Auth: Header `Authorization: Token <token>` (trừ endpoint login)  
Content-Type: `application/json`

---

## 1. Authentication

### Đăng nhập
```
POST /api/auth/login/
```
**Body:**
```json
{
  "username": "pcthuoc",
  "password": "yourpassword"
}
```
**Response:**
```json
{
  "success": true,
  "token": "abc123...",
  "user": {
    "id": 1,
    "username": "pcthuoc",
    "email": "...",
    "first_name": "",
    "last_name": "",
    "api_key": "78aad224...",
    "avatar": "https://.../media/..."
  }
}
```

### Đăng xuất
```
POST /api/auth/logout/
Authorization: Token <token>
```

### Xem / cập nhật profile
```
GET  /api/auth/profile/
POST /api/auth/profile/
Authorization: Token <token>
```
**Body (POST):**
```json
{
  "first_name": "Phan",
  "last_name": "Thước",
  "email": "email@example.com"
}
```

### Tạo lại MQTT API Key
```
POST /api/auth/api-key/regenerate/
Authorization: Token <token>
```
**Response:**
```json
{ "success": true, "api_key": "newkey..." }
```

---

## 2. Devices (Relay & Sensor)

### Lấy danh sách thiết bị
```
GET /api/devices/
Authorization: Token <token>
```
**Response:**
```json
{
  "success": true,
  "relays": [
    {
      "id": 1,
      "device_code": "v1",
      "name": "Đèn phòng khách",
      "type": "relay",
      "value": "1",
      "is_on": true,
      "unit": "",
      "is_online": true,
      "enable_logging": false,
      "updated_at": "2026-06-19T05:00:00+07:00"
    }
  ],
  "sensors": [
    {
      "id": 3,
      "device_code": "v3",
      "name": "Nhiệt độ",
      "type": "sensor",
      "value": "28.5",
      "is_on": null,
      "unit": "°C",
      "is_online": true,
      "enable_logging": true,
      "updated_at": "2026-06-19T05:00:00+07:00"
    }
  ],
  "total": 5
}
```

### Thêm thiết bị
```
POST /api/devices/
Authorization: Token <token>
```
**Body:**
```json
{
  "name": "Quạt phòng ngủ",
  "device_code": "v2",
  "device_type": "relay",
  "unit": ""
}
```

### Chi tiết / Sửa / Xóa
```
GET    /api/devices/<id>/
PUT    /api/devices/<id>/
DELETE /api/devices/<id>/
Authorization: Token <token>
```
**Body (PUT):**
```json
{
  "name": "Tên mới",
  "unit": "°C",
  "enable_logging": true
}
```

### Bật / Tắt Relay
```
POST /api/devices/<id>/toggle/
Authorization: Token <token>
```
**Body:**
```json
{ "state": true }
```
> `true` = BẬT, `false` = TẮT

**Response:**
```json
{
  "success": true,
  "device_code": "v1",
  "is_on": true,
  "value": "1"
}
```

### Lấy danh sách mã thiết bị còn trống
```
GET /api/devices/available-codes/
Authorization: Token <token>
```
**Response:**
```json
{ "success": true, "codes": ["v4", "v5", "v6", ...] }
```

---

## 3. Sensor – Giá trị mới nhất & Đồ thị

### Giá trị mới nhất tất cả sensor
```
GET /api/sensors/latest/
Authorization: Token <token>
```

### Dữ liệu đồ thị
```
GET /api/devices/chart/?hours=12&device_code=v3
Authorization: Token <token>
```
| Param | Mặc định | Mô tả |
|-------|----------|-------|
| `hours` | 12 | Số giờ gần đây |
| `device_code` | (tất cả) | Lọc theo sensor cụ thể |

**Response:**
```json
{
  "success": true,
  "charts": [
    {
      "device_code": "v3",
      "name": "Nhiệt độ",
      "unit": "°C",
      "data": [
        { "timestamp": "08:00", "value": 27.5 },
        { "timestamp": "08:30", "value": 28.0 }
      ]
    }
  ]
}
```

---

## 4. Automation (Kịch bản tự động)

### Lấy cài đặt
```
GET /api/automation/
Authorization: Token <token>
```
**Response:**
```json
{
  "success": true,
  "is_active": true,
  "automation": {
    "cond1": {
      "enabled": true,
      "sensor_code": "v3",
      "operator": ">",
      "value": "30",
      "action_codes": ["v1", "v2"]
    },
    "cond2": { "enabled": false, ... },
    "cond3": { ... },
    "cond4": { ... }
  }
}
```

### Lưu cài đặt
```
POST /api/automation/
Authorization: Token <token>
```
**Body:**
```json
{
  "is_active": true,
  "cond1": {
    "enabled": true,
    "sensor_code": "v3",
    "operator": ">",
    "value": "30",
    "action_codes": ["v1", "v2"]
  },
  "cond2": {
    "enabled": false
  }
}
```
> Operators: `>`, `<`, `>=`, `<=`, `==`, `!=`

---

## 5. Face Recognition

### Danh sách face users
```
GET /api/face/users/
Authorization: Token <token>
```
**Response:**
```json
{
  "success": true,
  "users": [
    {
      "id": 1,
      "name": "Thước",
      "user_code": "USR123456",
      "is_active": true,
      "face_count": 5,
      "avatar_url": "https://.../media/face_dataset/...",
      "created_at": "2026-06-19T..."
    }
  ]
}
```

### Thêm face user
```
POST /api/face/users/
Authorization: Token <token>
```
**Body:**
```json
{ "name": "Nguyễn Văn A" }
```

### Chi tiết face user (kèm ảnh)
```
GET /api/face/users/<id>/
Authorization: Token <token>
```
**Response:**
```json
{
  "success": true,
  "user": {
    "id": 1,
    "name": "Thước",
    "face_count": 5,
    "images": [
      { "id": 10, "url": "https://..." },
      { "id": 11, "url": "https://..." }
    ]
  }
}
```

### Xóa face user
```
DELETE /api/face/users/<id>/
Authorization: Token <token>
```

### Upload ảnh khuôn mặt

**Cách 1 – Multipart form:**
```
POST /api/face/users/<id>/upload/
Authorization: Token <token>
Content-Type: multipart/form-data
Field: images (multiple files)
```

**Cách 2 – JSON base64:**
```
POST /api/face/users/<id>/upload/
Authorization: Token <token>
```
**Body:**
```json
{
  "images": [
    "data:image/jpeg;base64,/9j/4AAQ...",
    "/9j/4AAQSkZJRgAB..."
  ]
}
```
**Response:**
```json
{ "success": true, "message": "Đã thêm 3 ảnh", "saved": 3 }
```

### Xóa ảnh khuôn mặt
```
DELETE /api/face/images/<image_id>/
Authorization: Token <token>
```

### Lịch sử nhận diện
```
GET /api/face/logs/?date=2026-06-19&limit=50
Authorization: Token <token>
```
**Response:**
```json
{
  "success": true,
  "logs": [
    {
      "id": 42,
      "name": "Thước",
      "user_code": "USR123456",
      "confidence": 0.87,
      "event": "check",
      "timestamp": "2026-06-19T05:05:19+07:00"
    }
  ]
}
```

### Reload face database
```
POST /api/face/reload/
Authorization: Token <token>
```

---

## 6. Camera Status
```
GET /api/camera/status/
Authorization: Token <token>
```
**Response:**
```json
{
  "success": true,
  "status": {
    "connected": true,
    "fps": 3.6,
    "topic": "apikey/78aad224.../camera"
  }
}
```

---

## 7. WebSocket – Realtime

### Dashboard WebSocket
```
wss://<server>:8443/ws/dashboard/?token=<token>
```

**Messages nhận được:**

Initial data (khi connect):
```json
{
  "type": "initial_data",
  "devices": { "relays": [...], "sensors": [...] },
  "timestamp": "05:00 19/06/2026"
}
```

Sensor update:
```json
{
  "type": "sensor_update",
  "device_code": "v3",
  "value": "28.5",
  "name": "Nhiệt độ",
  "unit": "°C",
  "timestamp": "05:01 19/06/2026"
}
```

Relay update:
```json
{
  "type": "device_update",
  "device_code": "v1",
  "status": true,
  "name": "Đèn phòng khách",
  "timestamp": "05:01 19/06/2026"
}
```

### Camera WebSocket
```
wss://<server>:8443/ws/camera/?token=<token>
```

**Messages nhận được:**

Frame thông thường:
```json
{
  "type": "frame",
  "image": "<base64 JPEG string>",
  "fps": 4.2
}
```

Frame có nhận diện khuôn mặt:
```json
{
  "type": "frame",
  "image": "<base64 JPEG string>",
  "fps": 3.1,
  "recognized": [
    {
      "name": "Thước",
      "user_code": "USR123456",
      "confidence": 0.87,
      "event": "check"
    }
  ]
}
```
> Khi `recognized` có dữ liệu → cửa đã được mở tự động qua MQTT relay v2.

---

## 8. Error Responses

Tất cả lỗi trả về format:
```json
{ "success": false, "error": "Mô tả lỗi" }
```

| HTTP Status | Ý nghĩa |
|-------------|---------|
| 400 | Dữ liệu không hợp lệ |
| 401 | Chưa xác thực / sai token |
| 404 | Không tìm thấy resource |
| 201 | Tạo mới thành công |

---

## 9. Flutter Quick Start

```dart
// 1. Login
final res = await http.post(
  Uri.parse('https://<server>:8443/api/auth/login/'),
  headers: {'Content-Type': 'application/json'},
  body: jsonEncode({'username': 'pcthuoc', 'password': '...'}),
);
final token = jsonDecode(res.body)['token'];

// 2. Get devices
final devices = await http.get(
  Uri.parse('https://<server>:8443/api/devices/'),
  headers: {'Authorization': 'Token $token'},
);

// 3. Toggle relay
await http.post(
  Uri.parse('https://<server>:8443/api/devices/1/toggle/'),
  headers: {'Authorization': 'Token $token', 'Content-Type': 'application/json'},
  body: jsonEncode({'state': true}),
);

// 4. Dashboard WebSocket
final channel = WebSocketChannel.connect(
  Uri.parse('wss://<server>:8443/ws/dashboard/?token=$token'),
);
channel.stream.listen((msg) {
  final data = jsonDecode(msg);
  if (data['type'] == 'sensor_update') { ... }
  if (data['type'] == 'device_update') { ... }
});

// 5. Camera WebSocket
final camChannel = WebSocketChannel.connect(
  Uri.parse('wss://<server>:8443/ws/camera/?token=$token'),
);
camChannel.stream.listen((msg) {
  final data = jsonDecode(msg);
  if (data['type'] == 'frame') {
    final bytes = base64Decode(data['image']);
    // hiển thị ảnh
  }
  if (data['recognized'] != null) {
    // thông báo nhận diện khuôn mặt
  }
});
```
