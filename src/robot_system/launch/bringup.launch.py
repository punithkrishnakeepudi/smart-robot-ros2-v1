"""
Smart Robot-2 — System Launch File
====================================
Launches all active ROS2 nodes for the robot system.

Node role summary:
  ui_dashboard   → Central UI + process manager (the "central node" for the user)
  camera_node    → Publishes /camera/image_raw
  robot_brain    → Executes intents (motor / servo / search state machine)
  yolo_detector  → COCO object detection, publishes /yolo/detection
  speech_to_text → Publishes /speech_text (mocked; replace with Vosk for hardware)
  funny_llm      → Interprets natural language → /intent, /yolo/target_object, /response
  tts_node       → Speaks /response via pyttsx3
  servo_controller → Serial bridge → NodeMCU (motors + servos via /dev/ttyUSB0)

Removed (not needed):
  intent_parser  — was an empty stub; funny_llm handles all NLP directly
  keyboard_control — UI dashboard handles keyboard input internally
"""

from launch import LaunchDescription
from launch_ros.actions import Node


def generate_launch_description():
    return LaunchDescription([

        # ── Vision ───────────────────────────────────────────────────────────
        Node(
            package='camera_node',
            executable='camera_publisher',
            name='camera_publisher',
            output='screen',
        ),
        Node(
            package='yolo_detector',
            executable='yolo_node',
            name='yolo_detector',
            output='screen',
        ),

        # ── Speech Pipeline ───────────────────────────────────────────────────
        Node(
            package='speech_to_text',
            executable='stt_node',
            name='speech_to_text',
            output='screen',
        ),
        Node(
            package='funny_llm',
            executable='llm_node',
            name='funny_llm',
            output='screen',
        ),
        Node(
            package='tts_node',
            executable='speaker_node',
            name='tts_node',
            output='screen',
        ),

        # ── Hardware Bridge ───────────────────────────────────────────────────
        Node(
            package='robot_brain',
            executable='central_node',
            name='robot_brain',
            output='screen',
        ),
        Node(
            package='servo_controller',
            executable='servo_node',
            name='servo_controller',
            output='screen',
        ),

        # ── UI Dashboard (Central Node) ───────────────────────────────────────
        # NOTE: ui_dashboard starts and manages all other nodes via ProcessManager.
        # You can alternatively launch ui_node standalone and it will auto-start everything.
        # Node(
        #     package='ui_dashboard',
        #     executable='ui_node',
        #     name='ui_dashboard',
        #     output='screen',
        # ),
    ])
