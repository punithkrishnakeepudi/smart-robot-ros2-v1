/*
  Smart Robot-2 — NodeMCU Firmware
  ==================================
  Receives serial commands from Raspberry Pi 4 (via USB, 9600 baud).
  Controls:
    - 2x DC Motors via L298N motor driver (4-wheel differential drive)
    - 2x Servo motors for camera pan/tilt

  Serial Protocol (sent by ROS2 servo_controller node):
  ─────────────────────────────────────────────────────
    Motor commands (single letter + newline):
      F\n  → Forward
      B\n  → Backward
      L\n  → Turn Left
      R\n  → Turn Right
      Q\n  → Slight Left  (soft turn, one motor slower)
      E\n  → Slight Right (soft turn, one motor slower)
      S\n  → Stop

    Servo commands (4 chars + newline):
      X090\n  → Pan servo to 90°
      Y060\n  → Tilt servo to 60°

  Hardware Wiring:
  ─────────────────────────────────────────────────────
    L298N Motor Driver:
      IN1 → D1 (GPIO 5)   Motor A direction 1
      IN2 → D2 (GPIO 4)   Motor A direction 2
      IN3 → D3 (GPIO 0)   Motor B direction 1
      IN4 → D4 (GPIO 2)   Motor B direction 2
      ENA → D5 (GPIO 14)  Motor A PWM speed (optional, tie HIGH for max speed)
      ENB → D6 (GPIO 12)  Motor B PWM speed (optional, tie HIGH for max speed)

    Servos:
      Pan  Servo signal → D7 (GPIO 13)
      Tilt Servo signal → D8 (GPIO 15)

    Power:
      L298N 12V  → Battery pack (7.4V–12V LiPo)
      L298N 5V   → NodeMCU Vin  (if L298N has onboard 5V regulator)
      Servo VCC  → Separate 5V supply (NOT from NodeMCU 3.3V!)
      Common GND → All grounds tied together
*/

#include <Servo.h>

// ─── Pin Definitions ──────────────────────────────────────────────────────────

// Motor A (Left side wheels)
#define IN1  5    // D1
#define IN2  4    // D2
#define ENA  14   // D5  — PWM speed control

// Motor B (Right side wheels)
#define IN3  0    // D3
#define IN4  2    // D4
#define ENB  12   // D6  — PWM speed control

// Servos
#define PAN_PIN  13   // D7
#define TILT_PIN 15   // D8

// ─── Speed settings ───────────────────────────────────────────────────────────
#define MOTOR_SPEED       220   // 0–255  (normal drive speed)
#define MOTOR_TURN_SPEED  200   // speed during turns
#define MOTOR_SLOW_SPEED  140   // inner wheel speed during slight turns

// ─── Globals ──────────────────────────────────────────────────────────────────
Servo panServo;
Servo tiltServo;

int panAngle  = 90;
int tiltAngle = 60;

// ─── Setup ───────────────────────────────────────────────────────────────────
void setup() {
  Serial.begin(9600);

  // Motor pins
  pinMode(IN1, OUTPUT);
  pinMode(IN2, OUTPUT);
  pinMode(IN3, OUTPUT);
  pinMode(IN4, OUTPUT);
  pinMode(ENA, OUTPUT);
  pinMode(ENB, OUTPUT);

  // Servo attach
  panServo.attach(PAN_PIN);
  tiltServo.attach(TILT_PIN);

  // Safe starting position
  stopMotors();
  panServo.write(panAngle);
  tiltServo.write(tiltAngle);

  Serial.println("SmartRobot2 Ready.");
}

// ─── Main Loop ───────────────────────────────────────────────────────────────
void loop() {
  if (Serial.available()) {
    // Read until newline — matches ROS2 servo_controller which sends "F\n"
    String cmd = Serial.readStringUntil('\n');
    cmd.trim();   // strip '\r' on Windows hosts, extra spaces, etc.

    if (cmd.length() == 0) return;

    Serial.print("CMD: ");
    Serial.println(cmd);   // Echo for debugging (visible in Arduino Serial Monitor)

    // ── Servo commands: Xnnn or Ynnn ────────────────────────────────────────
    if (cmd.charAt(0) == 'X' && cmd.length() == 4) {
      panAngle = constrain(cmd.substring(1).toInt(), 0, 180);
      panServo.write(panAngle);
      Serial.print("Pan → "); Serial.println(panAngle);
      return;
    }
    if (cmd.charAt(0) == 'Y' && cmd.length() == 4) {
      tiltAngle = constrain(cmd.substring(1).toInt(), 0, 180);
      tiltServo.write(tiltAngle);
      Serial.print("Tilt → "); Serial.println(tiltAngle);
      return;
    }

    // ── Motor commands: single character ────────────────────────────────────
    char c = cmd.charAt(0);
    switch (c) {
      case 'F': moveForward();     break;
      case 'B': moveBackward();    break;
      case 'L': turnLeft();        break;
      case 'R': turnRight();       break;
      case 'Q': slightLeft();      break;
      case 'E': slightRight();     break;
      case 'S': stopMotors();      break;
      default:
        Serial.print("Unknown command: ");
        Serial.println(cmd);
    }
  }
}

// ─── Motor Control Functions ──────────────────────────────────────────────────

void setMotorA(int dir, int spd) {
  // dir: 1 = forward, -1 = backward, 0 = stop
  analogWrite(ENA, (dir == 0) ? 0 : spd);
  digitalWrite(IN1, dir ==  1 ? HIGH : LOW);
  digitalWrite(IN2, dir == -1 ? HIGH : LOW);
}

void setMotorB(int dir, int spd) {
  analogWrite(ENB, (dir == 0) ? 0 : spd);
  digitalWrite(IN3, dir ==  1 ? HIGH : LOW);
  digitalWrite(IN4, dir == -1 ? HIGH : LOW);
}

void moveForward() {
  setMotorA( 1, MOTOR_SPEED);
  setMotorB( 1, MOTOR_SPEED);
  Serial.println("→ Forward");
}

void moveBackward() {
  setMotorA(-1, MOTOR_SPEED);
  setMotorB(-1, MOTOR_SPEED);
  Serial.println("→ Backward");
}

void turnLeft() {
  // Spin left: left motors backward, right motors forward
  setMotorA(-1, MOTOR_TURN_SPEED);
  setMotorB( 1, MOTOR_TURN_SPEED);
  Serial.println("→ Turn Left");
}

void turnRight() {
  // Spin right: left motors forward, right motors backward
  setMotorA( 1, MOTOR_TURN_SPEED);
  setMotorB(-1, MOTOR_TURN_SPEED);
  Serial.println("→ Turn Right");
}

void slightLeft() {
  // Both motors forward, left side slower
  setMotorA( 1, MOTOR_SLOW_SPEED);
  setMotorB( 1, MOTOR_SPEED);
  Serial.println("→ Slight Left");
}

void slightRight() {
  // Both motors forward, right side slower
  setMotorA( 1, MOTOR_SPEED);
  setMotorB( 1, MOTOR_SLOW_SPEED);
  Serial.println("→ Slight Right");
}

void stopMotors() {
  setMotorA(0, 0);
  setMotorB(0, 0);
  Serial.println("→ STOP");
}
