import rclpy
from rclpy.node import Node
from std_msgs.msg import String
import pyttsx3

class TTSNode(Node):
    def __init__(self):
        super().__init__('tts_node')
        self.subscription = self.create_subscription(String, '/response', self.response_callback, 10)
        
        self.engine = pyttsx3.init()
        self.engine.setProperty('rate', 150)
        self.get_logger().info("TTS Node initialized.")

    def response_callback(self, msg):
        self.get_logger().info(f"Speaking: {msg.data}")
        self.engine.say(msg.data)
        self.engine.runAndWait()

def main(args=None):
    rclpy.init(args=args)
    node = TTSNode()
    try:
        rclpy.spin(node)
    except KeyboardInterrupt:
        pass
    node.destroy_node()
    rclpy.try_shutdown()

if __name__ == '__main__':
    main()
