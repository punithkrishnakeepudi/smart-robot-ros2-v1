import rclpy
from rclpy.node import Node
from sensor_msgs.msg import Image
from cv_bridge import CvBridge
import cv2
import signal
import sys

class CameraPublisher(Node):
    def __init__(self):
        super().__init__('camera_publisher')
        self.publisher_ = self.create_publisher(Image, '/camera/image_raw', 10)
        self.timer = self.create_timer(0.1, self.timer_callback)
        self.cap = cv2.VideoCapture(0)
        self.bridge = CvBridge()
        self.get_logger().info("📷 Camera opened successfully." if self.cap.isOpened() else "❌ Failed to open camera!")

    def timer_callback(self):
        ret, frame = self.cap.read()
        if ret:
            msg = self.bridge.cv2_to_imgmsg(frame, encoding="bgr8")
            self.publisher_.publish(msg)

    def destroy_node(self):
        """Always release the camera when the node is destroyed (SIGTERM, SIGKILL, ctrl+c)."""
        if self.cap.isOpened():
            self.cap.release()
            self.get_logger().info("📷 Camera released.")
        super().destroy_node()


def main(args=None):
    rclpy.init(args=args)
    node = CameraPublisher()

    # Handle SIGTERM (sent by ProcessManager.stop_node → p.terminate())
    def _shutdown(signum, frame):
        node.destroy_node()
        rclpy.try_shutdown()
        sys.exit(0)

    signal.signal(signal.SIGTERM, _shutdown)

    try:
        rclpy.spin(node)
    except KeyboardInterrupt:
        pass
    finally:
        # Guarantee release whether we exit via KeyboardInterrupt, SIGTERM, or normally
        node.destroy_node()
        rclpy.try_shutdown()


if __name__ == '__main__':
    main()

