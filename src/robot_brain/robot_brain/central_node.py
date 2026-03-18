"""
Robot Brain — central_node.py
==============================
Central coordinator: receives structured /intent messages and YOLO detections,
then sends motor/servo commands to the serial controller.

Three control modes:
─────────────────────────────────────────────────────────────────────────────
 1. VOICE / CHAT MODE
    llm_node → /intent (move/servo/find_object/observe/emergency_stop)
    → central_node translates   → /robot/cmd_motor or /robot/cmd_servo
    → servo_controller writes to NodeMCU serial

 2. YOLO TRACKING MODE  (activated by "find <object>")
    - Robot rotates to scan if object not visible
    - Once found: uses x,y pixel coordinates from /yolo/detection to steer:
        object too far LEFT  → send L (turn left)
        object too far RIGHT → send R (turn right)
        object centred       → send F (move toward)
        object close enough  → send S (stop)

 3. MANUAL MODE (UI keyboard or /keyboard_cmd topic)
    - Passes raw motor command characters directly to NodeMCU
    - Cancels any active YOLO search
─────────────────────────────────────────────────────────────────────────────

Serial command flow:
    /robot/cmd_motor  →  servo_controller  →  Serial  →  NodeMCU
    /robot/cmd_servo  →  servo_controller  →  Serial  →  NodeMCU
"""

import json
import time
import rclpy
from rclpy.node import Node
from std_msgs.msg import String

# ── Search / tracking tuning ──────────────────────────────────────────────────
ROTATE_INTERVAL_SEC = 2      # How long to rotate each step while scanning
MAX_ROTATION_STEPS  = 6      # Give up search after this many rotations (≈12 s)

# ── YOLO visual-servo tuning ──────────────────────────────────────────────────
# Camera frame assumed 640 × 480. Adjust if resolution differs.
FRAME_W          = 640
FRAME_H          = 480
CENTRE_X         = FRAME_W // 2
CENTRE_Y         = FRAME_H // 2

# Dead-zone: if object x is within ±ALIGN_THRESH pixels of centre → centred
ALIGN_THRESH     = 60         # pixels  (≈9% of frame width)
# Stop when the bounding-box width (object size) exceeds this fraction of frame
CLOSE_THRESH_RATIO = 0.45    # object box_w / FRAME_W > 0.45 → stop (close enough)


class CentralBrainNode(Node):

    def __init__(self):
        super().__init__('robot_brain')

        # ── Subscriptions ──────────────────────────────────────────────────────
        self.create_subscription(String, '/intent',         self.on_intent,   10)
        self.create_subscription(String, '/yolo/detection', self.on_yolo,     10)
        self.create_subscription(String, '/keyboard_cmd',   self.on_keyboard, 10)

        # ── Publishers ─────────────────────────────────────────────────────────
        self.motor_pub       = self.create_publisher(String, '/robot/cmd_motor',    10)
        self.servo_pub       = self.create_publisher(String, '/robot/cmd_servo',    10)
        self.yolo_target_pub = self.create_publisher(String, '/yolo/target_object', 10)
        self.resp_req_pub    = self.create_publisher(String, '/response_request',   10)

        # ── State ─────────────────────────────────────────────────────────────
        self.state:            str   = "idle"      # idle | searching | tracking | manual
        self.search_target:    str   = ""
        self.last_rotate_time: float = 0.0
        self.rotation_count:   int   = 0
        
        self.servo_pan:        int   = 90
        self.servo_tilt:       int   = 60
        self.pan_direction:    int   = 15
        self.tilt_direction:   int   = 15
        self.last_servo_time:  float = 0.0

        self.get_logger().info("🧠 Robot Brain ready.")

    # ──────────────────────────────────────────────────────────────────────────
    # Helpers
    # ──────────────────────────────────────────────────────────────────────────

    def _pub(self, publisher, text: str):
        """Publish a String message."""
        msg = String()
        msg.data = text
        publisher.publish(msg)

    def _motor(self, cmd: str):
        """Send motor command and log."""
        self.get_logger().info(f"⚙️  Motor → {cmd}")
        self._pub(self.motor_pub, cmd)

    def _stop(self):
        self._motor("S")

    # ──────────────────────────────────────────────────────────────────────────
    # /intent  handler  (voice / chat commands)
    # ──────────────────────────────────────────────────────────────────────────

    def on_intent(self, msg: String):
        try:
            data   = json.loads(msg.data)
            intent = data.get("intent", "")
            self.get_logger().info(f"📩 Intent: {intent} | {data}")

            if intent == "emergency_stop":
                self.get_logger().warn("🚨 EMERGENCY STOP")
                self.state = "idle"
                self._stop()

            elif intent == "find_object":
                self._start_search(data.get("object", ""))

            elif intent == "move":
                # Cancel any YOLO search on explicit move command
                if self.state == "searching":
                    self._stop()
                self.state = "idle"
                self._handle_move(data.get("direction", ""))

            elif intent == "servo":
                self._handle_servo(data)

            elif intent == "observe":
                self.state = "observing"
                # llm_node already published /yolo/target_object = "all"

        except (json.JSONDecodeError, KeyError) as exc:
            self.get_logger().error(f"Intent parse error: {exc}")

    # ── Move command routing ───────────────────────────────────────────────────

    def _handle_move(self, direction: str):
        """Map direction string → NodeMCU motor character."""
        dir_map = {
            "forward":      "F",
            "backward":     "B",
            "left":         "L",
            "right":        "R",
            "slight_left":  "Q",
            "slight_right": "E",
            "stop":         "S",
        }
        cmd = dir_map.get(direction)
        if cmd:
            self._motor(cmd)
        else:
            self.get_logger().warn(f"Unknown direction: '{direction}'")

    # ── Servo command routing ──────────────────────────────────────────────────

    def _handle_servo(self, data: dict):
        """
        Forward servo intent to the servo_controller.
        Protocol:  X<pan:03d>   Y<tilt:03d>
        """
        action = data.get("action", "")
        pan    = data.get("pan",  90)
        tilt   = data.get("tilt", 60)

        if action == "CENTER":
            self._pub(self.servo_pub, f"X{pan:03d}")
            self._pub(self.servo_pub, f"Y{tilt:03d}")
        elif action in ("PAN_LEFT", "PAN_RIGHT"):
            self._pub(self.servo_pub, f"X{pan:03d}")
        elif action in ("TILT_UP", "TILT_DOWN"):
            self._pub(self.servo_pub, f"Y{tilt:03d}")
        elif action == "RAW":
            self._pub(self.servo_pub, f"X{pan:03d}")
            self._pub(self.servo_pub, f"Y{tilt:03d}")

        self.get_logger().info(f"📷 Servo → action={action} pan={pan} tilt={tilt}")

    # ──────────────────────────────────────────────────────────────────────────
    # /yolo/detection  handler
    # ──────────────────────────────────────────────────────────────────────────

    def on_yolo(self, msg: String):
        """
        Handle YOLO detection frames.

        Searching state:
          - Not found → rotate to scan
          - Found     → switch to tracking state

        Tracking state:
          - Use x,y coordinates for visual servo navigation:
              x < centre - thresh → turn left
              x > centre + thresh → turn right
              centred + close     → stop
              centred + far       → move forward
        """
        if self.state not in ("searching", "tracking"):
            return

        try:
            data  = json.loads(msg.data)
            
            if data.get("error") == "not_in_coco":
                self.get_logger().warn(f"YOLO rejected target: {self.search_target}. Not in COCO names.")
                self.state = "idle"
                self._stop()
                self._pub(
                    self.resp_req_pub,
                    json.dumps({"event": "search_failed", "object": self.search_target, "reason": "not_in_coco"}),
                )
                return
                
            found = data.get("found", False)
            obj   = data.get("object", "")
            x     = data.get("x", CENTRE_X)
            y     = data.get("y", CENTRE_Y)
            box   = data.get("box", [0, 0, 0, 0])   # [x1, y1, x2, y2]

            # Ignore detections for wrong object
            if self.search_target and self.search_target != "all" and obj != self.search_target:
                return

            if not found:
                if self.state == "tracking":
                    # Object disappeared — resume rotating
                    self.get_logger().info("Object lost — resuming rotation scan")
                    self.state = "searching"
                self._rotate_to_search(self.search_target)
                return

            # ── Object found → visual servo navigation ─────────────────────
            self.state = "tracking"
            
            # Gradually re-center servos to front while aligning robot base
            now = time.monotonic()
            if (now - self.last_servo_time) > 0.1:
                self.last_servo_time = now
                pan_error = self.servo_pan - 90
                tilt_error = self.servo_tilt - 60
                
                adjusted = False
                if abs(pan_error) > 3:
                    self.servo_pan -= 5 if pan_error > 0 else -5
                    adjusted = True
                if abs(tilt_error) > 3:
                    self.servo_tilt -= 5 if tilt_error > 0 else -5
                    adjusted = True
                
                if adjusted:
                    self._pub(self.servo_pub, f"X{int(self.servo_pan):03d}")
                    self._pub(self.servo_pub, f"Y{int(self.servo_tilt):03d}")

            # Compute bounding box width to estimate proximity
            box_w     = (box[2] - box[0]) if len(box) == 4 else 0
            is_close  = (box_w / FRAME_W) > CLOSE_THRESH_RATIO if FRAME_W > 0 else False
            err_x     = x - CENTRE_X     # positive → object to the right

            if abs(err_x) > ALIGN_THRESH:
                # Object is off-centre → steer toward it
                if err_x < 0:
                    cmd, reason = "L", f"object left (err={err_x}px)"
                else:
                    cmd, reason = "R", f"object right (err={err_x}px)"
            elif is_close:
                # Object centred AND close → stop
                cmd, reason = "S", f"object centred & close (box_w={box_w}px)"
                self.get_logger().info(f"✅ '{obj}' reached — stopping.")
                self.state = "idle"
                self._pub(
                    self.resp_req_pub,
                    json.dumps({"event": "object_found", "object": obj}),
                )
            else:
                # Object centred but still far → advance
                cmd, reason = "F", f"object centred, moving forward (box_w={box_w}px)"

            self.get_logger().info(f"🎯 Tracking '{obj}' @ ({x},{y}) → {cmd}  [{reason}]")
            self._motor(cmd)

        except (json.JSONDecodeError, KeyError, TypeError) as exc:
            self.get_logger().error(f"YOLO msg parse error: {exc}")

    # ──────────────────────────────────────────────────────────────────────────
    # Search state machine
    # ──────────────────────────────────────────────────────────────────────────

    def _start_search(self, obj: str):
        if not obj:
            return
        self.state            = "searching"
        self.search_target    = obj
        self.last_rotate_time = time.monotonic()
        self.rotation_count   = 0
        
        self.servo_pan = 90
        self.servo_tilt = 60
        self.pan_direction = 15
        self.tilt_direction = 15
        
        self.get_logger().info(f"🔍 Starting search for '{obj}'  (max {MAX_ROTATION_STEPS} steps)")

    def _rotate_to_search(self, obj: str):
        """Rotate slowly while scanning; give up after MAX_ROTATION_STEPS."""
        now = time.monotonic()
        
        # 1. Faster background scanning with servos
        if (now - self.last_servo_time) > 0.3:
            self.last_servo_time = now
            self.servo_pan += self.pan_direction
            
            # Pan between 50 and 130
            if self.servo_pan >= 130:
                self.servo_pan = 130
                self.pan_direction = -15
                self.servo_tilt += self.tilt_direction
                # Tilt between 50 and 80
                if self.servo_tilt >= 80 or self.servo_tilt <= 50:
                    self.tilt_direction *= -1
            elif self.servo_pan <= 50:
                self.servo_pan = 50
                self.pan_direction = 15
                self.servo_tilt += self.tilt_direction
                if self.servo_tilt >= 80 or self.servo_tilt <= 50:
                    self.tilt_direction *= -1
                    
            self._pub(self.servo_pub, f"X{int(self.servo_pan):03d}")
            self._pub(self.servo_pub, f"Y{int(self.servo_tilt):03d}")

        if (now - self.last_rotate_time) > ROTATE_INTERVAL_SEC:
            self.rotation_count   += 1
            self.last_rotate_time  = now
            self._motor("L")    # Rotate left — full 360° scan
            self.get_logger().info(
                f"🔄 Rotating to find '{obj}' — step {self.rotation_count}/{MAX_ROTATION_STEPS}"
            )

        if self.rotation_count > MAX_ROTATION_STEPS * 2:
            self.get_logger().info(f"❌ '{obj}' not found after full sweep.")
            self.state = "idle"
            self._stop()
            self._pub(
                self.resp_req_pub,
                json.dumps({"event": "search_failed", "object": obj}),
            )

    # ──────────────────────────────────────────────────────────────────────────
    # Manual keyboard override  (/keyboard_cmd)
    # ──────────────────────────────────────────────────────────────────────────

    def on_keyboard(self, msg: String):
        """
        Accept raw motor command chars from /keyboard_cmd.
        Cancels any active YOLO search immediately.
        """
        cmd = msg.data.strip()
        if not cmd:
            return
        if self.state in ("searching", "tracking"):
            self.get_logger().info("⌨️  Manual override — cancelling YOLO search")
            self.state = "manual"
        self.get_logger().info(f"⌨️  Keyboard → motor {cmd}")
        self._motor(cmd)


def main(args=None):
    rclpy.init(args=args)
    node = CentralBrainNode()
    try:
        rclpy.spin(node)
    except KeyboardInterrupt:
        pass
    node.destroy_node()
    rclpy.try_shutdown()


if __name__ == '__main__':
    main()
