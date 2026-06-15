# Tài Liệu Kỹ Thuật: Module `robot_server.py`

## 1. Tổng Quan (Overview)

Module `robot_server.py` đóng vai trò là **Core Module** (thành phần cốt lõi) trong hệ thống điều khiển và mô phỏng Robot. Module này cung cấp Class `RobotWebServer` — một socket web server hoàn toàn độc lập, có khả năng xử lý HTTP request, phục vụ giao diện Web (`index.html`), và cung cấp các RESTful API để giao tiếp giữa Web Frontend và Robot Backend.

Được thiết kế theo chuẩn OOP, `RobotWebServer` cho phép dễ dàng import, khởi tạo và tái sử dụng trong các hệ thống hoặc kịch bản khác nhau mà không làm gián đoạn luồng chính của chương trình.

## 2. Kiến Trúc Đóng Gói (Architecture)

Class `RobotWebServer` sở hữu khả năng **chạy song song (Cross-Platform)** trên cả hai môi trường: MicroPython (phần cứng ESP32) và CPython (mô phỏng trên PC).

- **Phát hiện môi trường:** Class tự động nhận diện thiết bị thông qua biến `IS_MICROPYTHON` (dựa trên việc import thư viện `machine`).
- **Trên ESP32 (MicroPython):** 
  - Khởi tạo trực tiếp trạng thái vật lý của robot (`robot_state`, tọa độ, góc quay, cảm biến).
  - Tự động gọi phương thức `_setup_wifi()` trong hàm `__init__` để thiết lập một Access Point (WiFi AP) ngay khi khởi tạo đối tượng, giúp người dùng kết nối trực tiếp đến robot.
- **Trên PC (CPython):**
  - Đóng vai trò là cầu nối giao tiếp với `SimulationService`.
  - Đồng bộ hóa API requests thành các tác vụ chạy trên môi trường giả lập (Simulation) thay vì phần cứng thật.

## 3. Hướng Dẫn Tái Sử Dụng (Usage Guide)

### Import và khởi chạy cơ bản

Để sử dụng server trong một kịch bản chạy độc lập (ví dụ `main.py` trên ESP32 hoặc script PC), bạn chỉ cần import Class và gọi phương thức `start()`:

```python
# Tùy thuộc vào cấu trúc thư mục, có thể import từ XBot.robot_server hoặc trực tiếp
try:
    from robot_server import RobotWebServer
except ImportError:
    from XBot.robot_server import RobotWebServer

# Khởi tạo instance của server (port mặc định: ESP32=80, PC=8080)
server = RobotWebServer()

# Bắt đầu vòng lặp lắng nghe kết nối (Blocking)
server.start()
```

### Cấu hình tham số và WiFi

Nếu chạy trên PC và đã có sẵn một đối tượng mô phỏng (`SimulationService`), bạn có thể tiêm (inject) đối tượng này và chỉ định port tùy chỉnh:

```python
server = RobotWebServer(service=my_simulation_service, port=9090)
server.start()
```

Để thay đổi cấu hình WiFi mặc định trên ESP32, bạn có thể chỉnh sửa trực tiếp chuỗi thông tin bên trong phương thức `_setup_wifi()` của Class `RobotWebServer`, hoặc tạo một Class con kế thừa để ghi đè (override):

```python
class MyCustomRobotServer(RobotWebServer):
    def _setup_wifi(self):
        import network
        ap = network.WLAN(network.AP_IF)
        ap.active(True)
        # Thay đổi SSID và Password tại đây
        ap.config(essid='My_Custom_Robot_WiFi', password='MyStrongPassword')
        print("Custom WiFi AP Started:", ap.ifconfig()[0])
```

## 4. Tài Liệu API Chi Tiết (API Documentation)

Server cung cấp các Endpoint (trả về định dạng JSON) để Frontend truy xuất thông tin và điều khiển robot. Cấu trúc dữ liệu hoàn toàn tương thích ngược, không làm phá vỡ giao diện Web hiện tại.

### `GET /api/map`
Trả về toàn bộ thông tin cấu trúc bản đồ hiện tại.
- **Response Format (JSON):**
  ```json
  {
      "width": 18,
      "height": 12,
      "start": [0, 0],
      "goal": [17, 11],
      "checkpoints": [[1, 10], [16, 1]],
      "blocked_nodes": [[5, 5], [5, 6]],
      "blocked_edges": [[[0,0], [0,1]]],
      "name": "Map Name"
  }
  ```

### `GET /api/status`
Trả về trạng thái hiện hành của robot và tiến trình hệ thống (real-time data).
- **Response Format (JSON):**
  ```json
  {
      "x": 2, 
      "y": 3,
      "dx": 0, 
      "dy": 1,
      "score": -10,
      "map_name": "Training Map 1",
      "training_progress": "RL training idle",
      "is_training_active": false,
      "discovered_nodes": [[2, 3], [2, 4]],
      "discovered_edges": [[[2,3], [2,4]]],
      "sensors": {
          "ultrasonic": 42,
          "line_array": [0, 1, 1, 0]
      }
  }
  ```

### `GET /api/action?type={ACTION_NAME}`
Thực thi một lệnh điều khiển hoặc gọi một thuật toán. Endpoint này có thể nhận thêm các tham số query tùy thuộc vào `type`.
- **Response Format (JSON):** Giống hệt `/api/status`, nhưng có thêm trường `"message": "Kết quả thực thi lệnh"`, và có thể có thêm `"path": [...]` nếu thuật toán sinh ra một đường đi.

**Các `type` được hỗ trợ:**
- **Điều khiển thủ công:** `forward`, `backward`, `turn_left`, `turn_right`, `stop`.
- **Hệ thống cơ bản:** `reset_robot`, `set_goal?x=1&y=2`, `toggle_sub_goal?x=1&y=2`.
- **Edit Map:** `toggle_node_obstacle?x=1&y=2`, `toggle_edge_obstacle?x1=0&y1=0&x2=0&y2=1`, `load_training_map?id=1`.
- **Thuật toán thông minh (A* & RL):**
  - `astar`: Tính toán đường đi A*.
  - `step_student_rl`: Đi một bước dựa theo bảng Q-Table đã học.
  - `train_start?episodes=500`: Bắt đầu học Map hiện tại với RL.
  - `train_batch`: Huấn luyện RL ngầm trong background theo batch.
  - `train_all_start`: Huấn luyện RL toàn bộ 30 Maps liên tiếp.
  - `reset_rl`: Xóa policy RL đã học.

## 5. Lưu Ý Khi Phát Triển Kế Thừa (Extensibility)

Để bổ sung thêm Endpoint API mới (ví dụ: `/api/camera` hoặc `/api/battery`) cho các phần cứng mở rộng trong tương lai, bạn KHÔNG cần phải sửa đổi code gốc của file `robot_server.py`. 

Thay vào đó, hãy tạo một Class kế thừa `RobotWebServer` và ghi đè (override) phương thức `_handle_request`:

```python
class AdvancedRobotServer(RobotWebServer):
    def _handle_request(self, conn, method, path):
        # Bắt các endpoint mới tự định nghĩa
        if path == "/api/battery":
            battery_level = {"level": 85}
            conn.send(b"HTTP/1.1 200 OK\r\nContent-Type: application/json\r\n\r\n")
            conn.send(json.dumps(battery_level).encode('utf-8'))
            conn.close()
            return
            
        # Nếu không phải endpoint mới, đẩy lại cho hàm cha (logic gốc) xử lý
        super()._handle_request(conn, method, path)

# Sử dụng server nâng cao
server = AdvancedRobotServer()
server.start()
```

Kiến trúc này đảm bảo nguyên tắc **Open-Closed Principle (OCP)** trong SOLID: Mở rộng dễ dàng nhưng hạn chế chỉnh sửa mã nguồn cốt lõi.
