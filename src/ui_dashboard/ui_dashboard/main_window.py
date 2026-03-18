from PyQt6.QtWidgets import (QMainWindow, QWidget, QVBoxLayout, QHBoxLayout, 
                             QPushButton, QStackedWidget, QLabel, QFrame, 
                             QComboBox, QTextEdit, QLineEdit)
from PyQt6.QtCore import Qt
from std_msgs.msg import String

from ui_dashboard.camera_widget import CameraWidget
from ui_dashboard.status_widget import StatusWidget

class MainWindow(QMainWindow):
    def __init__(self, node, signal_emitter):
        super().__init__()
        self.node = node
        self.signal_emitter = signal_emitter
        
        self.pan = 90
        self.tilt = 60
        self.active_feature = "Home"
        self._awaiting_response = False   # guard against duplicate /response messages

        # Response timeout timer
        from PyQt6.QtCore import QTimer
        self.response_timer = QTimer()
        self.response_timer.setSingleShot(True)
        self.response_timer.timeout.connect(self.on_response_timeout)

        self.setWindowTitle("ROS2 AI Robot Dashboard")
        self.resize(1100, 700)
        self.setStyleSheet("""
            QMainWindow { background-color: #2b2b2b; color: #ffffff; }
            QLabel { color: #ffffff; }
            QPushButton {
                background-color: #4CAF50; color: white; border: none;
                padding: 10px; border-radius: 5px; font-size: 14px;
            }
            QPushButton:hover { background-color: #45a049; }
            QComboBox { background: #333; color: white; padding: 5px; font-size: 14px; }
            QTextEdit { background: #1a1a1a; color: #00fa9a; font-size: 14px; border: 1px solid #555; }
        """)

        self.central_widget = QWidget()
        self.setCentralWidget(self.central_widget)
        self.root_layout = QVBoxLayout(self.central_widget)
        
        # Navigation
        self.nav_layout = QHBoxLayout()
        self.btn_home = QPushButton("Home Dashboard")
        self.btn_settings = QPushButton("System Settings")
        nav_style = "QPushButton { background-color: #333; border: 1px solid #555; } QPushButton:hover { background-color: #444; }"
        self.btn_home.setStyleSheet(nav_style)
        self.btn_settings.setStyleSheet(nav_style)
        self.nav_layout.addWidget(self.btn_home)
        self.nav_layout.addWidget(self.btn_settings)
        self.root_layout.addLayout(self.nav_layout)

        # Status Bar
        self.top_bar = QHBoxLayout()
        self.lbl_ros_status = QLabel("ROS2: Connected & Auto-Started Nodes")
        self.lbl_ros_status.setStyleSheet("color: lightgreen; font-weight: bold;")
        self.lbl_node_count = QLabel("Active Nodes: 0")
        self.top_bar.addWidget(self.lbl_ros_status)
        self.top_bar.addStretch()
        self.top_bar.addWidget(self.lbl_node_count)
        self.root_layout.addLayout(self.top_bar)

        # Stacked Widget Root
        self.root_stack = QStackedWidget()
        self.root_layout.addWidget(self.root_stack)
        
        self.page_home = QWidget()
        self.page_settings = QWidget()
        self.root_stack.addWidget(self.page_home)
        self.root_stack.addWidget(self.page_settings)
        
        self.setup_home_page()
        self.setup_settings_page()

        self.btn_home.clicked.connect(lambda: self.root_stack.setCurrentWidget(self.page_home))
        self.btn_settings.clicked.connect(lambda: self.root_stack.setCurrentWidget(self.page_settings))
        
        # Signals
        self.signal_emitter.nodes_updated.connect(self.update_nodes_status)
        self.signal_emitter.image_updated.connect(self.camera_widget.update_frame)
        self.signal_emitter.yolo_updated.connect(self.camera_widget.update_yolo)
        # NOTE: voice_updated NOT connected here to avoid duplicate user messages.
        # send_chat_message() already appends the user text manually.
        self.signal_emitter.response_updated.connect(self.update_llm_chat)

    def setup_home_page(self):
        layout = QHBoxLayout(self.page_home)
        
        # Left Panel - Stacked Widget for Features
        left_panel = QWidget()
        left_layout = QVBoxLayout(left_panel)
        left_layout.setContentsMargins(0,0,0,0)
        
        lbl_features = QLabel("<h2>Select Feature Panel</h2>")
        left_layout.addWidget(lbl_features)
        
        features_nav_h = QHBoxLayout()
        self.btn_f_voice = QPushButton("Voice System")
        self.btn_f_yolo = QPushButton("YOLO Detection")
        self.btn_f_manual = QPushButton("Manual Control")
        features_nav_h.addWidget(self.btn_f_voice)
        features_nav_h.addWidget(self.btn_f_yolo)
        features_nav_h.addWidget(self.btn_f_manual)
        left_layout.addLayout(features_nav_h)
        
        self.feature_stack = QStackedWidget()
        left_layout.addWidget(self.feature_stack)
        
        self.setup_voice_panel()
        self.setup_yolo_panel()
        self.setup_manual_panel()
        
        self.btn_f_voice.clicked.connect(lambda: self.switch_feature("voice", 0))
        self.btn_f_yolo.clicked.connect(lambda: self.switch_feature("yolo", 1))
        self.btn_f_manual.clicked.connect(lambda: self.switch_feature("manual", 2))

        # Right Panel - Camera
        self.camera_widget = CameraWidget()
        
        layout.addWidget(left_panel, 1)
        layout.addWidget(self.camera_widget, 1)

    def switch_feature(self, fname, idx):
        self.active_feature = fname
        self.feature_stack.setCurrentIndex(idx)
        
        msg = String()
        if fname == "yolo":
            msg.data = self.yolo_combo.currentText()
        else:
            msg.data = "none"
            self.camera_widget.yolo_data = None
            
        self.node.yolo_target_pub.publish(msg)

    def setup_voice_panel(self):
        w = QWidget()
        l = QVBoxLayout(w)
        l.addWidget(QLabel("<h3>Voice Interaction System</h3>"))
        l.addWidget(QLabel("<b>Wake up word:</b> 'Hey Robot'"))
        
        self.btn_listen = QPushButton("🎤 Start Listening (Microphone Mock)")
        self.btn_listen.setStyleSheet("background-color: #E91E63; color: white;")
        l.addWidget(self.btn_listen)
        
        self.chat_box = QTextEdit()
        self.chat_box.setReadOnly(True)
        # Pre-visible instructions
        self.chat_box.append("🔍 'find the apple' → YOLO detection")
        self.chat_box.append("🚗 'move forward' / 'turn left' / 'stop'")
        self.chat_box.append("📷 'look left' / 'tilt up' / 'center camera'")
        self.chat_box.append("👁️ 'what do you see?' → scan environment")
        self.chat_box.append("📋 Type 'help' for full command list")
        self.chat_box.append("\n> 🎤 Simulated voice: 'find the apple'")
        self.chat_box.append("👨 User: find the apple")
        l.addWidget(self.chat_box)
        
        input_layout = QHBoxLayout()
        self.chat_input = QLineEdit()
        self.chat_input.setPlaceholderText("Type a command (e.g., 'find the apple') to test Intent/LLM...")
        self.chat_input.returnPressed.connect(self.send_chat_message)
        
        self.btn_send = QPushButton("Send")
        self.btn_send.clicked.connect(self.send_chat_message)
        
        input_layout.addWidget(self.chat_input)
        input_layout.addWidget(self.btn_send)
        l.addLayout(input_layout)
        
        self.btn_listen.clicked.connect(self.mock_voice_listen)
        self.feature_stack.addWidget(w)

    def send_chat_message(self):
        text = self.chat_input.text().strip()
        if not text:
            return
        self.process_chat_input(text)
        self.chat_input.clear()

    def mock_voice_listen(self):
        text = "find the apple"
        self.chat_box.append(f"> 🎤 Simulated voice: '{text}'")
        self.process_chat_input(text)

    def process_chat_input(self, text):
        # Show in chat
        self.chat_box.append(f"👨 User: {text}")
        self.chat_box.append("🤖 Brain: waiting for the api response...")

        # Arm the response guard — only the FIRST reply per turn is shown
        self._awaiting_response = True

        # Start timeout timer (wait for API reply)
        self.response_timer.start(30000) # 30 seconds — qwen3-32b with thinking mode needs time

        # Publish to speech pipeline
        msg = String()
        msg.data = text
        self.node.speech_pub.publish(msg)

    def on_response_timeout(self):
        self._awaiting_response = False
        # Replace "thinking..." with timeout error
        cursor = self.chat_box.textCursor()
        from PyQt6.QtGui import QTextCursor
        cursor.movePosition(QTextCursor.MoveOperation.End)
        cursor.select(QTextCursor.SelectionType.LineUnderCursor)
        if "waiting for the api response..." in cursor.selectedText():
            cursor.removeSelectedText()
            cursor.deletePreviousChar()
            self.chat_box.append("🤖 Brain: ⚠️ failed")

    def update_llm_chat(self, text):
        # Drop duplicate responses (e.g. from a second accidental llm_node instance)
        if not self._awaiting_response:
            return
        self._awaiting_response = False

        # Stop timeout timer
        self.response_timer.stop()

        # Replace "waiting..." line with actual response
        cursor = self.chat_box.textCursor()
        from PyQt6.QtGui import QTextCursor
        cursor.movePosition(QTextCursor.MoveOperation.End)
        cursor.select(QTextCursor.SelectionType.LineUnderCursor)
        if "waiting for the api response..." in cursor.selectedText():
            cursor.removeSelectedText()
            cursor.deletePreviousChar()  # remove the newline
        self.chat_box.append(f"🤖 Brain: {text}")

    def setup_yolo_panel(self):
        w = QWidget()
        l = QVBoxLayout(w)
        l.addWidget(QLabel("<h3>YOLO Vision Filtering</h3>"))
        l.addWidget(QLabel("Select target object to hunt. Select 'all' for standard vision."))
        
        self.yolo_combo = QComboBox()
        coco_names = [
            "all", "person", "bicycle", "car", "motorbike", "aeroplane", "bus", "train", "truck", "boat",
            "traffic light", "fire hydrant", "stop sign", "parking meter", "bench", "bird", "cat", "dog",
            "horse", "sheep", "cow", "elephant", "bear", "zebra", "giraffe", "backpack", "umbrella",
            "handbag", "tie", "suitcase", "frisbee", "skis", "snowboard", "sports ball", "kite",
            "baseball bat", "baseball glove", "skateboard", "surfboard", "tennis racket", "bottle",
            "wine glass", "cup", "fork", "knife", "spoon", "bowl", "banana", "apple", "sandwich",
            "orange", "broccoli", "carrot", "hot dog", "pizza", "donut", "cake", "chair", "sofa",
            "pottedplant", "bed", "diningtable", "toilet", "tvmonitor", "laptop", "mouse", "remote",
            "keyboard", "cell phone", "microwave", "oven", "toaster", "sink", "refrigerator", "book",
            "clock", "vase", "scissors", "teddy bear", "hair drier", "toothbrush"
        ]
        self.yolo_combo.addItems(coco_names)
        self.yolo_combo.currentTextChanged.connect(self.yolo_target_changed)
        
        l.addWidget(self.yolo_combo)
        l.addStretch()
        self.feature_stack.addWidget(w)

    def yolo_target_changed(self, text):
        msg = String()
        msg.data = text
        self.node.yolo_target_pub.publish(msg)

    def setup_manual_panel(self):
        w = QWidget()
        l = QVBoxLayout(w)
        l.addWidget(QLabel("<h3>Direct Keyboard Override</h3>"))
        
        instr = QLabel(
            "When this tab is open, click anywhere in this window, then press keys:<br><br>"
            "<b>Movement:</b><br>"
            " W - Forward<br> S - Backward<br> A - Left<br> D - Right<br> Q - STOP<br><br>"
            "<b>Camera Pan/Tilt:</b><br>"
            " I - Tilt Up<br> K - Tilt Down<br> J - Pan Left<br> L - Pan Right"
        )
        l.addWidget(instr)
        
        self.lbl_key_press = QLabel("Current Key Pressed: None")
        self.lbl_key_press.setStyleSheet("font-size: 18px; color: yellow; font-weight: bold;")
        l.addWidget(self.lbl_key_press)
        
        l.addStretch()
        self.feature_stack.addWidget(w)

    def setup_settings_page(self):
        layout = QVBoxLayout(self.page_settings)
        title = QLabel("<h2>System Status & Node Process Manager</h2>")
        title.setAlignment(Qt.AlignmentFlag.AlignCenter)
        layout.addWidget(title)
        
        self.status_widget = StatusWidget(self.node)
        layout.addWidget(self.status_widget)

    def update_nodes_status(self, active_nodes, errors_dict):
        self.lbl_node_count.setText(f"Active ROS2 Nodes: {len(active_nodes)}")
        self.status_widget.update_nodes(active_nodes, errors_dict)

    # ------------------ Manual Keyboard Engine ------------------ #
    def keyPressEvent(self, event):
        if self.root_stack.currentWidget() != self.page_home or self.active_feature != "manual":
            super().keyPressEvent(event)
            return

        key = event.text().lower()
        if not key:
            super().keyPressEvent(event)
            return

        self.lbl_key_press.setText(f"Current Key Pressed: {key.upper()}")

        motor_msg = String()
        servo_msg = String()
        kb_msg    = String()

        # ── Motor keys → servo_controller (serial) + robot_brain (cancel search) ──
        motor_cmd = None
        if   key == 'w': motor_cmd = 'F'
        elif key == 's': motor_cmd = 'B'
        elif key == 'a': motor_cmd = 'L'
        elif key == 'd': motor_cmd = 'R'
        elif key == 'q': motor_cmd = 'S'

        if motor_cmd:
            # 1. Direct to servo_controller → NodeMCU serial
            motor_msg.data = motor_cmd
            self.node.motor_pub.publish(motor_msg)
            # 2. Notify robot_brain to cancel any active YOLO search
            kb_msg.data = motor_cmd
            self.node.keyboard_pub.publish(kb_msg)

        # ── Servo / camera pan-tilt keys ──────────────────────────────────────
        elif key == 'j':
            self.pan = min(180, self.pan + 5)
            servo_msg.data = f'X{self.pan:03d}'
            self.node.servo_pub.publish(servo_msg)
        elif key == 'l':
            self.pan = max(0, self.pan - 5)
            servo_msg.data = f'X{self.pan:03d}'
            self.node.servo_pub.publish(servo_msg)
        elif key == 'i':
            self.tilt = min(90, self.tilt + 5)
            servo_msg.data = f'Y{self.tilt:03d}'
            self.node.servo_pub.publish(servo_msg)
        elif key == 'k':
            self.tilt = max(30, self.tilt - 5)
            servo_msg.data = f'Y{self.tilt:03d}'
            self.node.servo_pub.publish(servo_msg)
        else:
            super().keyPressEvent(event)

