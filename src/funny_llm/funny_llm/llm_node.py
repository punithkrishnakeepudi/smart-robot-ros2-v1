"""
Robot Control Chatbot — llm_node.py
====================================
AI agent for a ROS2-based robot system using Groq API.
Translates natural language into JSON commands.
"""

import rclpy
from rclpy.node import Node
from std_msgs.msg import String
import os
import json
import re
import sys
import threading
from groq import Groq
from dotenv import load_dotenv

# Load variables from .env file
load_dotenv()

# ---- SYSTEM PROMPT ----
SYSTEM_PROMPT = """
You are an AI control agent for a ROS2 robot.

STRICT RULES:
- Always return ONLY valid JSON
- No extra text
- No explanations

JSON FORMAT:
{
  "intent": "",
  "target_object": "",
  "action_plan": [],
  "robot_commands": {
    "yolo_target": "",
    "movement": "",
    "servo": "",
    "response_text": ""
  },
  "status": "",
  "message": ""
}

Allowed intents:
find_object, move, look, stop, greet, unknown

Movement:
F B L R S

Servo:
X### (pan), Y### (tilt)
"""


class RobotControlChatbot(Node):
    def __init__(self):
        super().__init__('funny_llm')
        
        self.get_logger().info("Loading Groq API for LLM...")
        
        # Initialize Groq client
        api_key = os.getenv("GROQ_API_KEY")
        if not api_key:
            self.get_logger().error("GROQ_API_KEY environment variable not set! Please export it.")
            
        self.client = Groq(api_key=api_key)
        self.get_logger().info("Groq Client Loaded Successfully!")

        # Subscribe to speech/chat input from Dashboard
        self.create_subscription(String, '/speech_text', self.on_input, 10)
        
        # Publishers based on JSON output
        self.intent_pub = self.create_publisher(String, '/intent', 10)
        self.yolo_target_pub = self.create_publisher(String, '/yolo/target_object', 10)
        self.movement_pub = self.create_publisher(String, '/robot/cmd_motor', 10)
        self.servo_pub = self.create_publisher(String, '/robot/cmd_servo', 10)
        self.response_pub = self.create_publisher(String, '/response', 10)

        self.get_logger().info("🤖 Conversational Chatbot ready.")

        # Start a background thread for direct terminal interacting
        self.terminal_thread = threading.Thread(target=self.terminal_chat_loop, daemon=True)
        self.terminal_thread.start()

    def terminal_chat_loop(self):
        print("\n🤖 Terminal Chat Mode Ready (type 'exit' to quit)")
        while rclpy.ok():
            try:
                # Use sys.stdout to cleanly print prompt without ROS logger clutter
                sys.stdout.write("\nYou: ")
                sys.stdout.flush()
                user_input = sys.stdin.readline()
                
                if not user_input:  # EOF
                    break
                    
                user_input = user_input.strip()
                if user_input.lower() == "exit":
                    print("👋 Bye!")
                    rclpy.shutdown()
                    break
                    
                if not user_input:
                    continue
                
                print("Bot: 💭 Thinking...\n")
                
                # Mock a ROS message and pass it directly to the existing callback
                msg = String()
                msg.data = user_input
                self.on_input(msg)
                
            except KeyboardInterrupt:
                break
            except Exception as e:
                print(f"Terminal error: {e}")
                break

    def extract_json(self, text):
        try:
            # 1. Strip <think>...</think> blocks (qwen3 extended thinking mode)
            text = re.sub(r'<think>.*?</think>', '', text, flags=re.DOTALL)
            # 2. Strip markdown code fences (```json ... ``` or ``` ... ```)
            text = re.sub(r'```(?:json)?\s*', '', text)
            # 3. Extract the first JSON object
            match = re.search(r'\{.*\}', text, re.DOTALL)
            if match:
                return json.loads(match.group())
        except Exception as e:
            self.get_logger().error(f"Failed to parse JSON: {e}")
        return None

    def _pub_string(self, publisher, text: str):
        if text:
            msg = String()
            msg.data = str(text)
            publisher.publish(msg)

    def on_input(self, msg: String):
        text = msg.data.strip()
        if not text:
            return
        
        self.get_logger().info(f"▶ Human: '{text}'")
        
        try:
            # Generate reply
            reply_json = self.chat(text)
            
            if reply_json:
                self.get_logger().info(f"✅ Parsed Command:\n{json.dumps(reply_json, indent=2)}")
                
                # Publish the respective fields
                intent = reply_json.get("intent", "")
                self._pub_string(self.intent_pub, intent)
                
                commands = reply_json.get("robot_commands", {})
                
                yolo_target = commands.get("yolo_target", "")
                if not yolo_target:
                    yolo_target = reply_json.get("target_object", "")
                self._pub_string(self.yolo_target_pub, yolo_target)
                
                movement = commands.get("movement", "")
                self._pub_string(self.movement_pub, movement)
                
                servo = commands.get("servo", "")
                self._pub_string(self.servo_pub, servo)
                
                response_text = commands.get("response_text", "")
                if not response_text:
                    response_text = reply_json.get("message", "")
                
                self._pub_string(self.response_pub, response_text)
                self.get_logger().info(f"▶ Robot: '{response_text}'")
                
            else:
                self.get_logger().warning("⚠️ Failed to parse valid JSON from LLM.")
                self._pub_string(self.response_pub, "Sorry, I could not understand the command properly.")

        except Exception as exc:
            self.get_logger().error(f"Error generating text: {exc}")
            self._pub_string(self.response_pub, f"⚠️ My brain had an error: {exc}")
                

    def chat(self, user_question: str):
        messages = [
            {"role": "system", "content": SYSTEM_PROMPT},
            {"role": "user", "content": user_question}
        ]
        
        try:
            completion = self.client.chat.completions.create(
                model="qwen/qwen3-32b",
                messages=messages,
                response_format={"type": "json_object"},
                temperature=0.3,
                max_completion_tokens=2048,   # must be large enough for thinking + JSON
                top_p=0.9,
                stream=False
            )
            
            full_output = completion.choices[0].message.content or ""
            return self.extract_json(full_output)
        except Exception as e:
            self.get_logger().error(f"Groq API Error: {e}")
            raise e


def main(args=None):
    rclpy.init(args=args)
    node = RobotControlChatbot()
    try:
        rclpy.spin(node)
    except KeyboardInterrupt:
        pass
    node.destroy_node()
    rclpy.try_shutdown()

if __name__ == '__main__':
    main()
