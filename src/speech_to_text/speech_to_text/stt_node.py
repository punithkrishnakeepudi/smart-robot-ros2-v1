import rclpy
from rclpy.node import Node
from std_msgs.msg import String
# import sounddevice as sd
# import vosk
import json
import sys

class STTNode(Node):
    def __init__(self):
        super().__init__('speech_to_text')
        self.publisher_ = self.create_publisher(String, '/speech_text', 10)
        self.timer = self.create_timer(1.0, self.timer_callback)
        self.get_logger().info("STT initialized. (Mock version - type to publish instead of voice for testing)")
        
    def timer_callback(self):
        # MOCK STT for now, read from stdin to test without microphone setup
        # Replace with actual Vosk code when running on hardware
        # pass
        pass
        
    def publish_text(self, text):
        msg = String()
        msg.data = text
        self.publisher_.publish(msg)

def main(args=None):
    rclpy.init(args=args)
    node = STTNode()
    try:
        rclpy.spin(node)
    except KeyboardInterrupt:
        pass
    node.destroy_node()
    rclpy.try_shutdown()

if __name__ == '__main__':
    main()
