# Smart Robot ROS2 (v1) 🤖🛰️

A modular, voice-controlled, and AI-powered ROS2 robot system. The robot features real-time object detection (YOLOv8), conversational intelligence (LLM), and a full-featured UI Dashboard for monitoring and control.

---

## 🏛️ System Architecture

The project is built as a distributed ROS2 system with the following components:

### 1. 🤖 Deep Perception & Intelligence
*   **`yolo_detector`**: Processes high-speed camera frames. It can detect any of the 80 COCO classes. It now features an automated **COCO Name Verification** to ensure target items exist in its library before starting a search.
*   **`funny_llm`**: The "Brain" interface using **Groq API (Qwen 32B)**. It translates natural human speech or text into structured JSON commands for the robot.
*   **`speech_to_text`** & **`tts_node`**: Handles the voice interaction (Listening and Speaking).

### 2. 🧠 Control & Coordination
*   **`robot_brain (central_node)`**: The master coordinator. It manages state machines for:
    *   **Search Mode**: Performs a 360° base rotation combined with dynamic Servo Pan/Tilt scanning to find objects.
    *   **Tracking Mode**: Once an object is found, it uses visual-servo logic to steer the robot base while auto-centering the servos for forward movement.
    *   **Manual Mode**: Overrides AI logic for direct keyboard/UI control.

### 3. 🔌 Hardware & UI Interface
*   **`servo_controller`**: The serial bridge. It translates ROS2 messages into high-level commands for the **NodeMCU** via `/dev/ttyUSB0`.
*   **`ui_dashboard`**: A PyQt6-based graphical interface displaying real-time camera feeds, detection status, LLM thought process, and robot telemetry.
*   **`camera_node`**: Publishes raw BGR8 images from the robot's physical camera.

---

## 🛠️ Hardware Requirements
*   **Controller**: NodeMCU (ESP8266 or ESP32).
*   **Motors**: L298N Motor Driver with 2 or 4 DC Motors.
*   **Servos**: Pan/Tilt mount for the Camera.
*   **Sensors**: USB Camera or CSI Camera.

---

## 🚀 How to Run

### 1. Environment Setup
```bash
# Source ROS2 (Jazzy/Humble)
source /opt/ros/jazzy/setup.bash

# Export LLM API Key
export GROQ_API_KEY="your_api_key_here"
```

### 2. Build & Install
```bash
cd ~/Documents/ros2/smart_robot-2
colcon build
source install/setup.bash
```

### 3. Launching the System
You can launch nodes individually or use the dashboard:

**Option A: The Dashboard (Recommended)**
```bash
ros2 run ui_dashboard ui_node
```

**Option B: Manual Terminal Launch**
```bash
# In separate terminals:
ros2 run camera_node camera_node
ros2 run yolo_detector yolo_node
ros2 run robot_brain central_node
ros2 run servo_controller servo_node
ros2 run funny_llm llm_node
```

---

## 🎮 Commands & Keys
*   **Voice**: "Find me a bottle", "Look left", "Go forward".
*   **Keyboard (Manual Override)**:
    *   `W/S/A/D`: Move Forward, Backward, Left, Right.
    *   `Q/E`: Slight Left/Right.
    *   `Space`: Hard Stop (S).

---

## 📁 Repository Structure
```text
.
├── nodemcu_firmware/   # Arduino code for ESP8266/ESP32
├── src/
│   ├── camera_node/     # OpenCV camera driver
│   ├── funny_llm/       # Groq-powered AI logic
│   ├── robot_brain/     # Central state-machine & tracking
│   ├── servo_controller/# Serial bridge to hardware
│   ├── ui_dashboard/    # PyQt6 GUI
│   └── yolo_detector/   # Ultralytics YOLOv8 integration
└── setup.md            # Dependency setup instructions
```
