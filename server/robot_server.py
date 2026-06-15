import sys
import json
import socket
import time

# Check if we are running in MicroPython (ESP32) or standard CPython (PC)
try:
    import machine
    IS_MICROPYTHON = True
except ImportError:
    IS_MICROPYTHON = False

if IS_MICROPYTHON:
    try:
        from robot import robot
        from ultrasonic import ultrasonic
        from line_array import line_array
    except ImportError as e:
        print("Warning: some robot libraries missing:", e)

class RobotWebServer:
    def __init__(self, service=None, port=None):
        self.port = port if port is not None else (80 if IS_MICROPYTHON else 8080)
        self.service = service
        
        if IS_MICROPYTHON:
            self._setup_wifi()
            self.robot_state = {
                "x": 0, "y": 0, "dx": 0, "dy": 1,
                "sensors": {"ultrasonic": 42, "line_array": [0, 1, 1, 0]}
            }
            self.default_map = {
                "width": 18, "height": 12, "start": [0, 0], "goal": [17, 11],
                "checkpoints": [[1, 10], [16, 1]], "blocked_nodes": [], "blocked_edges": []
            }
        else:
            if self.service is None:
                import os
                root_dir = os.path.abspath(os.path.join(os.path.dirname(__file__), '..'))
                if root_dir not in sys.path:
                    sys.path.insert(0, root_dir)
                from app.services import SimulationService
                self.service = SimulationService(map_size=18)
                try:
                    self.service.load_training_map(1)
                except Exception:
                    pass

    def _setup_wifi(self):
        """Khởi tạo WiFi Access Point cho ESP32."""
        import network
        ap = network.WLAN(network.AP_IF)
        ap.active(True)
        ap.config(essid='xBot_ESP32S3_Web', password='12345678')
        print("--- MODULE WIFI ---")
        print("WiFi xBot đã phát thành công!")
        print("IP truy cập của robot là:", ap.ifconfig()[0])
        print("-------------------")

    def _update_sensors(self):
        if not IS_MICROPYTHON:
            return
        try:
            self.robot_state["sensors"]["ultrasonic"] = int(ultrasonic.distance_cm(1))
        except Exception:
            self.robot_state["sensors"]["ultrasonic"] = 42
        try:
            self.robot_state["sensors"]["line_array"] = list(line_array.read(0))
        except Exception:
            self.robot_state["sensors"]["line_array"] = [0, 1, 1, 0]

    def _execute_robot_action(self, action):
        if not IS_MICROPYTHON:
            return ""
        msg = ""
        def rotate_left(dx, dy): return -dy, dx
        def rotate_right(dx, dy): return dy, -dx

        x, y = self.robot_state["x"], self.robot_state["y"]
        dx, dy = self.robot_state["dx"], self.robot_state["dy"]

        if action == "forward":
            robot.forward(50, 1, True)
            new_x = max(0, min(self.default_map["width"] - 1, x + dx))
            new_y = max(0, min(self.default_map["height"] - 1, y + dy))
            self.robot_state["x"], self.robot_state["y"] = new_x, new_y
            msg = f"Moved forward to ({new_x}, {new_y})"
        elif action == "backward":
            robot.backward(50, 1, True)
            new_x = max(0, min(self.default_map["width"] - 1, x - dx))
            new_y = max(0, min(self.default_map["height"] - 1, y - dy))
            self.robot_state["x"], self.robot_state["y"] = new_x, new_y
            msg = f"Moved backward to ({new_x}, {new_y})"
        elif action == "turn_left":
            robot.turn_left(50, 1)
            self.robot_state["dx"], self.robot_state["dy"] = rotate_left(dx, dy)
            msg = "Turned left 90 degrees"
        elif action == "turn_right":
            robot.turn_right(50, 1)
            self.robot_state["dx"], self.robot_state["dy"] = rotate_right(dx, dy)
            msg = "Turned right 90 degrees"
        elif action == "stop":
            robot.stop()
            msg = "Robot stopped"
            
        self._update_sensors()
        return msg

    def start(self):
        s = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        s.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        
        if IS_MICROPYTHON:
            s.bind(('', self.port))
        else:
            addr = socket.getaddrinfo('0.0.0.0', self.port)[0][-1]
            s.bind(addr)
            
        s.listen(5)
        s.setblocking(False)
        
        print(f"Web Server successfully started. Access at http://localhost:{self.port} (or http://192.168.4.1)")
        
        while True:
            try:
                conn, client_addr = s.accept()
                conn.setblocking(True)
                request = conn.recv(1024).decode('utf-8', 'ignore')
                if not request:
                    conn.close()
                    continue
                    
                first_line = request.split('\r\n')[0]
                parts = first_line.split(' ')
                if len(parts) < 2:
                    conn.close()
                    continue
                    
                method, path = parts[0], parts[1]
                self._handle_request(conn, method, path)
                
            except OSError:
                if IS_MICROPYTHON: time.sleep_ms(20)
                else: time.sleep(0.02)
            except KeyboardInterrupt:
                print("\nServer shutting down.")
                s.close()
                break
            except Exception as e:
                if IS_MICROPYTHON: time.sleep_ms(50)
                else: time.sleep(0.05)
                try: conn.close()
                except Exception: pass

    def _handle_request(self, conn, method, path):
        try:
            if path == "/":
                conn.send(b"HTTP/1.1 200 OK\r\nContent-Type: text/html; charset=utf-8\r\nConnection: close\r\n\r\n")
                file_path = "XBot/index.html" if not IS_MICROPYTHON else "index.html"
                with open(file_path, "r", encoding="utf-8") as f:
                    while True:
                        chunk = f.read(4096)
                        if not chunk: break
                        conn.send(chunk.encode('utf-8'))
            
            elif path == "/api/map":
                if IS_MICROPYTHON:
                    map_json = self.default_map
                else:
                    blocked_nodes = []
                    for coord, node in self.service.get_nodes().items():
                        if node.isBlock: blocked_nodes.append(list(coord))
                    
                    blocked_edges = []
                    for edge in self.service.get_edges():
                        if edge.isBlock:
                            src, dest = [edge.src.x, edge.src.y], [edge.dest.x, edge.dest.y]
                            pair = sorted([src, dest])
                            if pair not in blocked_edges: blocked_edges.append(pair)

                    map_json = {
                        "width": self.service.get_map_width(),
                        "height": self.service.get_map_height(),
                        "start": list(self.service.get_start()),
                        "goal": list(self.service.get_goal()),
                        "checkpoints": [list(cp) for cp in self.service.get_sub_goals()],
                        "blocked_nodes": blocked_nodes,
                        "blocked_edges": blocked_edges,
                        "name": self.service.get_map_name()
                    }
                conn.send(b"HTTP/1.1 200 OK\r\nContent-Type: application/json\r\nConnection: close\r\n\r\n")
                conn.send(json.dumps(map_json).encode('utf-8'))
            
            elif path == "/api/status":
                if IS_MICROPYTHON:
                    self._update_sensors()
                    status_json = self.robot_state
                else:
                    discovered_nodes = [list(coord) for coord in self.service.robot.discovered_nodes]
                    discovered_edges = [[list(e[0]), list(e[1])] for e in self.service.robot.discovered_edges]
                    status_json = {
                        "x": self.service.service.get_robot_x() if hasattr(self.service, 'service') else self.service.robot.x,
                        "y": self.service.service.get_robot_y() if hasattr(self.service, 'service') else self.service.robot.y,
                        "dx": self.service.robot.direction[0],
                        "dy": self.service.robot.direction[1],
                        "score": self.service.get_score(),
                        "map_name": self.service.get_map_name(),
                        "training_progress": self.service.get_student_rl_training_progress(),
                        "is_training_active": self.service.is_student_rl_training_active(),
                        "discovered_nodes": discovered_nodes,
                        "discovered_edges": discovered_edges,
                        "sensors": {"ultrasonic": 42, "line_array": [0, 1, 1, 0]}
                    }
                conn.send(b"HTTP/1.1 200 OK\r\nContent-Type: application/json\r\nConnection: close\r\n\r\n")
                conn.send(json.dumps(status_json).encode('utf-8'))

            elif path.startswith("/api/action"):
                params = {}
                if "?" in path:
                    for pair in path.split("?")[1].split("&"):
                        if "=" in pair:
                            k, v = pair.split("=")
                            params[k] = v
                
                action_type = params.get("type", "stop")
                msg, extra_data = "", {}
                
                if IS_MICROPYTHON:
                    msg = self._execute_robot_action(action_type)
                else:
                    rx, ry = self.service.robot.x, self.service.robot.y
                    if action_type == "forward":
                        success, score_msg = self.service.forward()
                        rx, ry = self.service.robot.x, self.service.robot.y
                        msg = f"Moved forward to ({rx}, {ry}). {score_msg}" if success else f"Move FAILED! Obstacle. {score_msg}"
                    elif action_type == "backward":
                        success, score_msg = self.service.backward()
                        rx, ry = self.service.robot.x, self.service.robot.y
                        msg = f"Moved backward to ({rx}, {ry}). {score_msg}" if success else f"Move FAILED! Obstacle. {score_msg}"
                    elif action_type == "turn_left":
                        dir_name, score_msg = self.service.turn_left()
                        msg = f"Turned left. Heading is now {dir_name.upper()}. {score_msg}"
                    elif action_type == "turn_right":
                        dir_name, score_msg = self.service.turn_right()
                        msg = f"Turned right. Heading is now {dir_name.upper()}. {score_msg}"
                    elif action_type == "stop": msg = "Robot stopped"
                    elif action_type == "reset_robot":
                        self.service.reset_robot()
                        msg = "Robot reset to start position."
                    elif action_type == "astar":
                        path_arr = self.service.get_astar_path(use_known_map=False)
                        if path_arr:
                            extra_data["path"] = [list(coord) for coord in path_arr]
                            msg = f"A* Path computed: {len(path_arr)} nodes."
                        else: msg = "A* path could not be found."
                    elif action_type == "step_student_rl":
                        status, step_msg, path_arr = self.service.step_toward_goal_with_known_student_rl()
                        if path_arr: extra_data["path"] = [list(coord) for coord in path_arr]
                        extra_data["status"] = status
                        msg = step_msg
                    elif action_type == "train_start":
                        msg = self.service.start_student_rl_training(episodes=int(params.get("episodes", 500)))
                    elif action_type == "train_batch":
                        done, batch_msg, path_arr = self.service.train_student_rl_batch()
                        if path_arr: extra_data["path"] = [list(coord) for coord in path_arr]
                        extra_data["done"] = done
                        msg = batch_msg
                    elif action_type == "train_all_start":
                        msg = self.service.start_student_rl_all_training_maps(episodes=int(params.get("episodes", 500)))
                    elif action_type == "reset_rl": msg = self.service.reset_student_rl_policy()
                    elif action_type == "load_training_map":
                        _, msg = self.service.load_training_map(int(params.get("id", 1)))
                    elif action_type == "toggle_node_obstacle":
                        nx, ny = int(params.get("x", 0)), int(params.get("y", 0))
                        msg = f"Node ({nx},{ny}) block toggled: {self.service.toggle_node_obstacle((nx, ny))}"
                    elif action_type == "toggle_edge_obstacle":
                        x1, y1 = int(params.get("x1", 0)), int(params.get("y1", 0))
                        x2, y2 = int(params.get("x2", 0)), int(params.get("y2", 0))
                        msg = f"Edge ({x1},{y1})<->({x2},{y2}) block toggled: {self.service.toggle_edge_obstacle((x1, y1), (x2, y2))}"
                    elif action_type == "set_goal":
                        gx, gy = int(params.get("x", 0)), int(params.get("y", 0))
                        success = self.service.set_goal((gx, gy))
                        msg = f"Goal set to ({gx},{gy})" if success else "Failed to set goal."
                    elif action_type == "toggle_sub_goal":
                        sx, sy = int(params.get("x", 0)), int(params.get("y", 0))
                        msg = f"Sub-goal toggled at ({sx},{sy})"

                if IS_MICROPYTHON:
                    response_data = {
                        "x": self.robot_state["x"], "y": self.robot_state["y"],
                        "dx": self.robot_state["dx"], "dy": self.robot_state["dy"],
                        "sensors": self.robot_state["sensors"], "message": msg
                    }
                else:
                    rx, ry = self.service.robot.x, self.service.robot.y
                    response_data = {
                        "x": rx, "y": ry,
                        "dx": self.service.robot.direction[0], "dy": self.service.robot.direction[1],
                        "score": self.service.get_score(), "map_name": self.service.get_map_name(),
                        "training_progress": self.service.get_student_rl_training_progress(),
                        "is_training_active": self.service.is_student_rl_training_active(),
                        "message": msg
                    }
                    response_data.update(extra_data)

                conn.send(b"HTTP/1.1 200 OK\r\nContent-Type: application/json\r\nConnection: close\r\n\r\n")
                conn.send(json.dumps(response_data).encode('utf-8'))
            else:
                conn.send(b"HTTP/1.1 404 Not Found\r\nConnection: close\r\n\r\nNot Found")
        except Exception:
            try: conn.send(b"HTTP/1.1 404 Not Found\r\nConnection: close\r\n\r\nNot Found")
            except: pass
        finally:
            conn.close()
