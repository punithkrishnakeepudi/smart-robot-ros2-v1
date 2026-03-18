import rclpy
from rclpy.node import Node
from sensor_msgs.msg import Image
from cv_bridge import CvBridge
from std_msgs.msg import String
from ultralytics import YOLO
import cv2
import json

class YoloNode(Node):
    def __init__(self):
        super().__init__('yolo_node')
        self.subscription = self.create_subscription(Image, '/camera/image_raw', self.image_callback, 10)
        self.target_sub = self.create_subscription(String, '/yolo/target_object', self.target_callback, 10)
        self.publisher_ = self.create_publisher(String, '/yolo/detection', 10)
        self.bridge = CvBridge()
        self.model = YOLO("yolov8n.pt")
        self.target_object = "all"

    def target_callback(self, msg):
        target = msg.data.lower()
        if target != "all":
            valid_names = [name.lower() for name in self.model.names.values()]
            if target not in valid_names:
                self.get_logger().info(f"Target '{target}' is not in COCO names. Valid names: {valid_names}")
                
                det_msg = String()
                det_msg.data = json.dumps({
                    "error": "not_in_coco",
                    "found": False, 
                    "object": target, 
                    "x": 0, 
                    "y": 0,
                    "box": [0,0,0,0]
                })
                self.publisher_.publish(det_msg)
                
                self.target_object = ""
                return
                
        self.target_object = target
        self.get_logger().info(f'Target object set to: {self.target_object}')

    def image_callback(self, msg):
        if not self.target_object:
            return
        frame = self.bridge.imgmsg_to_cv2(msg, "bgr8")
        results = self.model(frame, verbose=False)
        
        detections = []
        
        for r in results:
            for box in r.boxes:
                cls_id = int(box.cls[0])
                cls_name = self.model.names[cls_id].lower()
                
                if self.target_object == "all" or cls_name == self.target_object:
                    bx1, by1, bx2, by2 = box.xyxy[0].tolist()
                    x = int((bx1 + bx2) / 2)
                    y = int((by1 + by2) / 2)
                    detections.append({"object": cls_name, "x": x, "y": y, "box": [bx1, by1, bx2, by2]})
                    
        found = len(detections) > 0
        
        # We can publish the list of detections. For compatibility with central node searching a single object,
        # we still include the primary target in the JSON root.
        det_msg = String()
        primary_x = detections[0]["x"] if found else 0
        primary_y = detections[0]["y"] if found else 0
        primary_box = detections[0]["box"] if found else [0,0,0,0]
        
        det_msg.data = json.dumps({
            "object": self.target_object if self.target_object != "all" and found else (detections[0]["object"] if found else ""), 
            "found": found, 
            "x": primary_x, 
            "y": primary_y,
            "box": primary_box,
            "all_detections": detections
        })
        self.publisher_.publish(det_msg)

def main(args=None):
    rclpy.init(args=args)
    node = YoloNode()
    try:
        rclpy.spin(node)
    except KeyboardInterrupt:
        pass
    node.destroy_node()
    rclpy.try_shutdown()

if __name__ == '__main__':
    main()
