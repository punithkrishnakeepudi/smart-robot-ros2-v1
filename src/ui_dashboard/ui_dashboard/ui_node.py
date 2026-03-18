import sys
import os
import rclpy
from rclpy.node import Node
from std_msgs.msg import String
from sensor_msgs.msg import Image
from cv_bridge import CvBridge

# PyQt imports
from PyQt6.QtWidgets import QApplication
from PyQt6.QtCore import pyqtSignal, QObject
from ui_dashboard.main_window import MainWindow
import threading
import subprocess


def _load_env_file(env_path):
    """Load a .env file and return its contents as a dict."""
    env_vars = {}
    if not os.path.exists(env_path):
        return env_vars
    with open(env_path, 'r') as f:
        for line in f:
            line = line.strip()
            if not line or line.startswith('#') or '=' not in line:
                continue
            key, _, val = line.partition('=')
            env_vars[key.strip()] = val.strip().strip('"').strip("'")
    return env_vars


def _find_env_file():
    """Search upward from CWD for a .env file (max 5 levels)."""
    path = os.getcwd()
    for _ in range(5):
        candidate = os.path.join(path, '.env')
        if os.path.exists(candidate):
            return candidate
        parent = os.path.dirname(path)
        if parent == path:
            break
        path = parent
    return None

class ProcessManager:
    def __init__(self, logger):
        self.logger = logger
        self.processes = {}
        self.nodes_map = {
            "robot_brain":      ("robot_brain",      "central_node"),
            "camera_publisher": ("camera_node",       "camera_publisher"),
            "servo_controller": ("servo_controller",  "servo_node"),
            "yolo_node":        ("yolo_detector",     "yolo_node"),
            "speech_to_text":   ("speech_to_text",    "stt_node"),
            "funny_llm":        ("funny_llm",         "llm_node"),
            "tts_node":         ("tts_node",          "speaker_node"),
        }
        self.errors = {k: "" for k in self.nodes_map.keys()}

        # Build a merged environment: system env + .env file (found by searching CWD upward)
        self._subprocess_env = os.environ.copy()
        env_file = _find_env_file()
        if env_file:
            dotenv_vars = _load_env_file(env_file)
            self._subprocess_env.update(dotenv_vars)
            self.logger.info(f"✅ Loaded .env from: {env_file} → keys: {list(dotenv_vars.keys())}")
        else:
            self.logger.warning("⚠️ No .env file found — GROQ_API_KEY may be missing!")

    def start_all(self):
        for name in self.nodes_map:
            self.start_node(name)

    def start_node(self, name):
        if name in self.processes and self.processes[name].poll() is None:
            return
        if name in self.nodes_map:
            pkg, exe = self.nodes_map[name]
            p = subprocess.Popen(
                ["ros2", "run", pkg, exe],
                stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                text=True, bufsize=1,
                env=self._subprocess_env  # ← pass the full env with .env vars
            )
            self.processes[name] = p
            self.errors[name] = ""

            def monitor_stderr(proc, n):
                while True:
                    try:
                        line = proc.stderr.readline()
                        if not line:
                            break
                        line_lower = line.lower()
                        if any(kw in line_lower for kw in ("error", "exception", "fail", "traceback", "modulenotfounderror")):
                            self.errors[n] = line.strip()
                    except:
                        break
            threading.Thread(target=monitor_stderr, args=(p, name), daemon=True).start()

    def stop_node(self, name):
        if name in self.processes:
            p = self.processes[name]
            if p.poll() is None:
                p.terminate()
                try:
                    p.wait(timeout=2)
                except subprocess.TimeoutExpired:
                    p.kill()
            del self.processes[name]
            self.errors[name] = ""

class SignalEmitter(QObject):
    nodes_updated = pyqtSignal(list, dict)  # nodes list, errors dict
    image_updated = pyqtSignal(object)
    yolo_updated = pyqtSignal(dict)
    voice_updated = pyqtSignal(str)
    response_updated = pyqtSignal(str)

class UIDashboardNode(Node):
    def __init__(self, signal_emitter):
        super().__init__('ui_central')  # Central UI node — manages all other nodes
        self.signal_emitter = signal_emitter
        self.bridge = CvBridge()
        
        self.pm = ProcessManager(self.get_logger())
        
        # Publishers
        self.enable_pub = self.create_publisher(String, '/ui/enable_feature', 10)
        self.disable_pub = self.create_publisher(String, '/ui/disable_feature', 10)
        
        # Manual Mode Publishers
        # Note: motor_pub / servo_pub go directly to servo_controller (bypass brain)
        self.motor_pub    = self.create_publisher(String, '/robot/cmd_motor', 10)
        self.servo_pub    = self.create_publisher(String, '/robot/cmd_servo', 10)
        # keyboard_pub notifies robot_brain so it can cancel any YOLO search
        self.keyboard_pub = self.create_publisher(String, '/keyboard_cmd', 10)

        # Voice interaction publisher
        self.speech_pub = self.create_publisher(String, '/speech_text', 10)
        self.req_pub = self.create_publisher(String, '/response_request', 10)
        
        # YOLO target publisher
        self.yolo_target_pub = self.create_publisher(String, '/yolo/target_object', 10)

        # Subscribers
        self.image_sub = self.create_subscription(Image, '/camera/image_raw', self.image_callback, 10)
        self.yolo_sub = self.create_subscription(String, '/yolo/detection', self.yolo_callback, 10)
        self.speech_sub = self.create_subscription(String, '/speech_text', self.speech_callback, 10)
        self.resp_sub = self.create_subscription(String, '/response', self.response_callback, 10)

        # Timer
        self.timer = self.create_timer(1.0, self.check_nodes)
        
        self.get_logger().info("UI Dashboard Node Started")

    def check_nodes(self):
        nodes = list(set(self.get_node_names()))
        self.signal_emitter.nodes_updated.emit(nodes, self.pm.errors.copy())

    def image_callback(self, msg):
        try:
            cv_image = self.bridge.imgmsg_to_cv2(msg, "bgr8")
            self.signal_emitter.image_updated.emit(cv_image)
        except Exception as e:
            pass

    def yolo_callback(self, msg):
        import json
        try:
            data = json.loads(msg.data)
            self.signal_emitter.yolo_updated.emit(data)
        except:
            pass

    def speech_callback(self, msg):
        self.signal_emitter.voice_updated.emit(msg.data)

    def response_callback(self, msg):
        self.signal_emitter.response_updated.emit(msg.data)

def node_spin_thread(node):
    try:
        rclpy.spin(node)
    except Exception as e:
        node.get_logger().fatal(f"Failed to spin node: {e}")

def main(args=None):
    rclpy.init(args=args)
    app = QApplication(sys.argv)
    app.setStyle("Fusion")
    
    signal_emitter = SignalEmitter()
    node = UIDashboardNode(signal_emitter)
    
    # Auto start all nodes!
    node.pm.start_all()
    
    main_window = MainWindow(node, signal_emitter)
    main_window.show()
    
    thread = threading.Thread(target=node_spin_thread, args=(node,))
    thread.daemon = True
    thread.start()
    
    exit_code = app.exec()
    
    # Kill managed processes on exit
    for n in list(node.pm.processes.keys()):
        node.pm.stop_node(n)
        
    rclpy.try_shutdown()
    node.destroy_node()
    sys.exit(exit_code)

if __name__ == '__main__':
    main()
