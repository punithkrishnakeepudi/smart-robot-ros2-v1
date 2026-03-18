"""
Servo / Motor Serial Controller — servo_node.py
=================================================
Serial bridge between ROS2 and the NodeMCU (ESP8266/ESP32) motor+servo controller.

Subscribes:
    /robot/cmd_motor  — motor command characters: F B L R Q E S
    /robot/cmd_servo  — servo command strings:    X090  Y060

Sends each command to NodeMCU via Serial (9600 baud, /dev/ttyUSB0) terminated
with a newline '\\n' so the Arduino Serial.readStringUntil('\\n') fires correctly.

Serial Protocol (NodeMCU side):
    Motor:  F\\n  B\\n  L\\n  R\\n  Q\\n  E\\n  S\\n
    Servo:  X090\\n  (pan to 90°)
            Y060\\n  (tilt to 60°)
"""

import rclpy
from rclpy.node import Node
from std_msgs.msg import String
import serial
import serial.tools.list_ports


BAUD_RATE    = 9600
SERIAL_PORT  = '/dev/ttyUSB0'     # Change to /dev/ttyACM0 if USB-CDC NodeMCU
TIMEOUT_SEC  = 1


def find_serial_port() -> str:
    """Auto-detect first available USB serial port if default not found."""
    ports = [p.device for p in serial.tools.list_ports.comports()
             if 'USB' in (p.description or '') or 'tty' in p.device]
    return ports[0] if ports else SERIAL_PORT


class ServoNode(Node):

    def __init__(self):
        super().__init__('servo_controller')

        # Subscriptions — both motor and servo commands pass through here
        self.create_subscription(String, '/robot/cmd_motor', self.motor_callback, 10)
        self.create_subscription(String, '/robot/cmd_servo', self.servo_callback, 10)

        # Open serial port
        self.ser = self._open_serial()

        self.get_logger().info(
            f"🔌 Servo/Motor controller ready "
            f"({'serial connected' if self.ser else 'NO SERIAL — dry-run mode'})"
        )

    # ──────────────────────────────────────────────────────────────────────────
    # Serial open helper
    # ──────────────────────────────────────────────────────────────────────────

    def _open_serial(self):
        """Try to open the configured serial port; auto-detect if unavailable."""
        for port in (SERIAL_PORT, find_serial_port()):
            try:
                ser = serial.Serial(port, BAUD_RATE, timeout=TIMEOUT_SEC)
                self.get_logger().info(f"✅ Serial connected: {port} @ {BAUD_RATE} baud")
                return ser
            except serial.SerialException:
                continue
        self.get_logger().error(
            f"❌ Could not open serial port. "
            f"Check NodeMCU is connected to {SERIAL_PORT}."
        )
        return None

    # ──────────────────────────────────────────────────────────────────────────
    # Callbacks
    # ──────────────────────────────────────────────────────────────────────────

    def motor_callback(self, msg: String):
        """
        Receive motor command (single char: F B L R Q E S) and send over serial.
        Command is sent as: <cmd>\\n   e.g. "F\\n"
        """
        cmd = msg.data.strip()
        if not cmd:
            return
        self._send(cmd)

    def servo_callback(self, msg: String):
        """
        Receive servo command (e.g. X090 or Y060) and send over serial.
        Command is sent as: <cmd>\\n   e.g. "X090\\n"
        """
        cmd = msg.data.strip()
        if not cmd:
            return
        self._send(cmd)

    # ──────────────────────────────────────────────────────────────────────────
    # Serial write
    # ──────────────────────────────────────────────────────────────────────────

    def _send(self, cmd: str):
        """
        Write command to serial with newline terminator.
        NodeMCU Arduino reads with: Serial.readStringUntil('\\n')
        """
        payload = (cmd + '\n').encode('utf-8')
        self.get_logger().info(f"📡 Serial → {repr(payload)}")

        if self.ser and self.ser.is_open:
            try:
                self.ser.write(payload)
                self.ser.flush()        # Force buffer flush immediately
            except serial.SerialException as e:
                self.get_logger().error(f"Serial write error: {e}")
                self.ser = None         # Mark broken — will dry-run
        else:
            self.get_logger().warn(f"[DRY-RUN] Would send: {repr(payload)}")


def main(args=None):
    rclpy.init(args=args)
    node = ServoNode()
    try:
        rclpy.spin(node)
    except KeyboardInterrupt:
        pass
    finally:
        if node.ser and node.ser.is_open:
            node.ser.close()
        node.destroy_node()
        rclpy.try_shutdown()


if __name__ == '__main__':
    main()
