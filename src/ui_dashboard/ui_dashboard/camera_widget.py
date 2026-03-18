from PyQt6.QtWidgets import QLabel, QVBoxLayout, QWidget, QFrame
from PyQt6.QtGui import QImage, QPixmap
from PyQt6.QtCore import Qt
import cv2

class CameraWidget(QWidget):
    def __init__(self):
        super().__init__()
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        
        self.frame = QFrame()
        self.frame.setStyleSheet("background-color: #111; border: 2px solid #444; border-radius: 5px;")
        frame_layout = QVBoxLayout(self.frame)
        
        self.image_label = QLabel("Waiting for /camera/image_raw feed...")
        self.image_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.image_label.setStyleSheet("color: #777; font-size: 18px; border: none;")
        
        frame_layout.addWidget(self.image_label)
        layout.addWidget(self.frame)
        
        self.current_frame_cv = None
        self.yolo_data = None

    def update_frame(self, cv_img):
        self.current_frame_cv = cv_img.copy()
        self.draw_frame()

    def update_yolo(self, data):
        self.yolo_data = data
        if self.current_frame_cv is not None:
            self.draw_frame()

    def draw_frame(self):
        if self.current_frame_cv is None:
            return
            
        display_img = self.current_frame_cv.copy()
        
        # Overlay YOLO detection if any
        if self.yolo_data and self.yolo_data.get("found"):
            detections = self.yolo_data.get("all_detections", [])
            
            for det in detections:
                box = det.get("box", [0, 0, 0, 0])
                obj_name = det.get("object", "Unknown")
                
                x1, y1, x2, y2 = map(int, box)
                
                cv2.rectangle(display_img, (x1, y1), (x2, y2), (0, 255, 0), 2)
                cv2.putText(display_img, obj_name, (x1, max(0, y1 - 10)), cv2.FONT_HERSHEY_SIMPLEX, 0.7, (0, 255, 0), 2)

        # Convert CV2 BGR to QImage
        h, w, ch = display_img.shape
        bytes_per_line = ch * w
        
        q_img = QImage(display_img.data, w, h, bytes_per_line, QImage.Format.Format_BGR888)
        
        # Scale to fit label safely
        pixmap = QPixmap.fromImage(q_img).scaled(
            self.image_label.width(), self.image_label.height(), 
            Qt.AspectRatioMode.KeepAspectRatio, 
            Qt.TransformationMode.SmoothTransformation
        )
        self.image_label.setPixmap(pixmap)
