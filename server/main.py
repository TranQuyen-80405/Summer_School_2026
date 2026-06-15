# Kiểm tra import tương thích chạy trên cả PC và ESP32
try:
    from robot_server import RobotWebServer
except ImportError:
    from XBot.robot_server import RobotWebServer

if __name__ == "__main__":
    # Khởi tạo và chạy web server
    server = RobotWebServer()
    server.start()
