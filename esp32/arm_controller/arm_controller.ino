/*
  LoL Arm — контроллер руки-манипулятора на ESP32 + PCA9685.

  Что делает:
    * 6 каналов серв (4x SG90 + 2x MG996R), плавные движения с ограничением хода;
    * команды от Raspberry Pi по UART в виде JSON-строк (см. docs/protocol.md);
    * телеметрия углов и состояния привода обратно на Pi;
    * заготовка управления двумя колёсами через драйвер (MOTOR_ENABLED).

  Библиотеки:
    Adafruit PWM Servo Driver Library, ArduinoJson 7.

  Пины по умолчанию:
    I2C:  SDA 21, SCL 22
    UART: RX 16, TX 17 (Serial2)
*/

#include <Arduino.h>
#include <Wire.h>
#include <Adafruit_PWMServoDriver.h>
#include <ArduinoJson.h>

// 1 — связь с Pi по USB-кабелю (Serial), 0 — по GPIO 16/17 (Serial2)
#define USE_USB_LINK 0

#if USE_USB_LINK
  #define LINK Serial
  #define DBG  Serial2
#else
  #define LINK Serial2
  #define DBG  Serial
#endif

// ------------------------------------------------------------- настройки
#define I2C_SDA 21
#define I2C_SCL 22
#define LINK_RX 16
#define LINK_TX 17

#define SERVO_FREQ 50        // Гц, стандарт для аналоговых серв
#define NUM_JOINTS 6
#define UPDATE_MS 20         // 50 Гц — шаг анимации
#define STATE_MS 200         // 5 Гц — телеметрия на Pi
#define LINK_TIMEOUT_MS 3000 // нет команд — глушим колёса
#define DEFAULT_SPEED 110.0f // °/с, если в команде не задано время

struct ServoConfig {
  uint8_t channel;   // канал PCA9685
  uint16_t usMin;    // минимальная длительность импульса, мкс
  uint16_t usMax;    // максимальная, мкс
  int8_t trim;       // подстройка нуля, градусы
  bool invert;       // 180 - угол
  uint8_t minDeg;    // логический предел
  uint8_t maxDeg;
};

// Порядок совпадает с JOINTS[] в pi/robot_config.py.
static const ServoConfig CFG[NUM_JOINTS] = {
  { 0, 500, 2500, 0, false,  15, 165 },  // 0 база,          MG996R
  { 1, 500, 2500, 0, false,  20, 160 },  // 1 плечо,         MG996R
  { 2, 500, 2400, 0, false,  10, 170 },  // 2 локоть,        SG90 (+пружина)
  { 3, 500, 2400, 0, false,  20, 160 },  // 3 кисть,         SG90
  { 4, 500, 2400, 0, false,   0, 180 },  // 4 поворот кисти, SG90
  { 5, 500, 2400, 0, false,  20,  90 },  // 5 схват,         SG90
};

static const float HOME_ANGLES[NUM_JOINTS] = {90, 110, 50, 90, 90, 75};

// ------------------------------------------------------------- приводы
#define MOTOR_ENABLED 0
// 0 — TB6612/L298N: IN1/IN2 задают направление, отдельный PWM-пин — скорость
// 1 — DRV8871/BTS7960: два входа IN1/IN2 сами ШИМят (PWM-пины не используются)
#define MOTOR_DRIVER 0
#define PIN_PWMA 25
#define PIN_AIN1 26
#define PIN_AIN2 27
#define PIN_PWMB 32
#define PIN_BIN1 33
#define PIN_BIN2 14

Adafruit_PWMServoDriver pwm = Adafruit_PWMServoDriver(0x40);

float cur[NUM_JOINTS];
float startPos[NUM_JOINTS];
float target[NUM_JOINTS];
uint32_t moveStart[NUM_JOINTS];
uint32_t moveDur[NUM_JOINTS];
bool moving[NUM_JOINTS];

float defaultSpeed = DEFAULT_SPEED;
uint32_t lastCmdMs = 0;
uint32_t lastStateMs = 0;
uint32_t lastUpdateMs = 0;

float motorCur[2] = {0.0f, 0.0f};
float motorTgt[2] = {0.0f, 0.0f};

char lineBuf[512];
size_t lineLen = 0;

// ------------------------------------------------------------- утилиты
float clampf(float value, float low, float high) {
  if (value < low) return low;
  if (value > high) return high;
  return value;
}

uint32_t durationMs(float delta) {
  if (delta < 0.5f) return 0;
  return (uint32_t)(delta / defaultSpeed * 1000.0f);
}

void applyJoint(int index) {
  float angle = clampf(cur[index], CFG[index].minDeg, CFG[index].maxDeg);
  if (CFG[index].invert) angle = 180.0f - angle;
  angle += CFG[index].trim;
  angle = clampf(angle, 0.0f, 180.0f);
  uint16_t us = (uint16_t)(CFG[index].usMin +
                           (CFG[index].usMax - CFG[index].usMin) * (angle / 180.0f));
  pwm.writeMicroseconds(CFG[index].channel, us);
}

void setTarget(int index, float angle, uint32_t ms) {
  float value = clampf(angle, CFG[index].minDeg, CFG[index].maxDeg);
  startPos[index] = cur[index];
  target[index] = value;
  moveStart[index] = millis();
  moveDur[index] = ms;

  if (ms == 0 || fabsf(value - cur[index]) < 0.05f) {
    cur[index] = value;
    moving[index] = false;
    applyJoint(index);
  } else {
    moving[index] = true;
  }
}

void stopAll() {
  for (int i = 0; i < NUM_JOINTS; i++) {
    target[i] = cur[i];
    moving[i] = false;
  }
  motorTgt[0] = 0.0f;
  motorTgt[1] = 0.0f;
}

void relaxJoint(int index) {
  target[index] = cur[index];
  moving[index] = false;
  pwm.setPWM(CFG[index].channel, 0, 4096);  // полный OFF
}

// ------------------------------------------------------------- телеметрия
void sendLine(const char* line) {
  LINK.print(line);
  LINK.print('\n');
}

void sendErr(const char* message) {
  char out[180];
  snprintf(out, sizeof(out), "{\"t\":\"err\",\"msg\":\"%s\"}", message);
  sendLine(out);
}

void sendState() {
  char out[280];
  snprintf(out, sizeof(out),
           "{\"t\":\"state\",\"a\":[%.1f,%.1f,%.1f,%.1f,%.1f,%.1f],"
           "\"drv\":[%.2f,%.2f],\"up\":%lu}",
           cur[0], cur[1], cur[2], cur[3], cur[4], cur[5],
           motorCur[0], motorCur[1],
           (unsigned long)(millis() / 1000UL));
  sendLine(out);
}

// ------------------------------------------------------------- I2C
void scanI2C() {
  DBG.println("I2C scan:");
  for (uint8_t address = 1; address < 127; address++) {
    Wire.beginTransmission(address);
    if (Wire.endTransmission() == 0) {
      DBG.printf("  0x%02X\n", address);
    }
  }
}

// ------------------------------------------------------------- моторы
void driveMotor(uint8_t in1, uint8_t in2, uint8_t pwmPin, float value) {
  int duty = (int)(clampf(fabsf(value), 0.0f, 1.0f) * 255.0f);
#if MOTOR_DRIVER == 0
  digitalWrite(in1, value > 0.02f ? HIGH : LOW);
  digitalWrite(in2, value < -0.02f ? HIGH : LOW);
  analogWrite(pwmPin, duty);
#else
  (void)pwmPin;
  if (value >= 0.0f) {
    analogWrite(in1, duty);
    digitalWrite(in2, LOW);
  } else {
    digitalWrite(in1, LOW);
    analogWrite(in2, duty);
  }
#endif
}

#if MOTOR_ENABLED
void updateMotors() {
  for (int i = 0; i < 2; i++) {
    float delta = motorTgt[i] - motorCur[i];
    if (fabsf(delta) > 0.04f) {
      motorCur[i] += (delta > 0 ? 0.04f : -0.04f);
    } else {
      motorCur[i] = motorTgt[i];
    }
  }
  driveMotor(PIN_AIN1, PIN_AIN2, PIN_PWMA, motorCur[0]);
  driveMotor(PIN_BIN1, PIN_BIN2, PIN_PWMB, motorCur[1]);
}
#endif

// ------------------------------------------------------------- JSON-команды
template <typename T>
bool readNumber(T variant, float& out) {
  if (!variant.is<float>() && !variant.is<int>() && !variant.is<long>()) {
    return false;
  }
  out = variant.as<float>();
  return true;
}

void handleLine(const char* line) {
  JsonDocument doc;
  DeserializationError error = deserializeJson(doc, line);
  if (error) {
    sendErr("bad json");
    return;
  }

  const char* kind = doc["t"] | "";
  lastCmdMs = millis();

  if (!strcmp(kind, "pose")) {
    JsonArray angles = doc["a"].as<JsonArray>();
    if (angles.isNull() || angles.size() != NUM_JOINTS) {
      sendErr("pose: need a[6]");
      return;
    }
    float values[NUM_JOINTS];
    float maxDelta = 0.0f;
    for (int i = 0; i < NUM_JOINTS; i++) {
      float value;
      if (!readNumber(angles[i], value)) {
        sendErr("pose: angle is not a number");
        return;
      }
      values[i] = clampf(value, CFG[i].minDeg, CFG[i].maxDeg);
      maxDelta = max(maxDelta, fabsf(values[i] - cur[i]));
    }
    long msIn = doc["ms"] | -1L;
    uint32_t ms = (msIn < 0) ? durationMs(maxDelta) : (uint32_t)msIn;
    for (int i = 0; i < NUM_JOINTS; i++) {
      setTarget(i, values[i], ms);
    }

  } else if (!strcmp(kind, "move")) {
    int channel = doc["ch"] | -1;
    if (channel < 0 || channel >= NUM_JOINTS) {
      sendErr("move: bad ch");
      return;
    }
    float value;
    if (!readNumber(doc["a"], value)) {
      sendErr("move: bad angle");
      return;
    }
    value = clampf(value, CFG[channel].minDeg, CFG[channel].maxDeg);
    long msIn = doc["ms"] | -1L;
    uint32_t ms = (msIn < 0) ? durationMs(fabsf(value - cur[channel])) : (uint32_t)msIn;
    setTarget(channel, value, ms);

  } else if (!strcmp(kind, "relax")) {
    bool all = doc["all"] | false;
    if (all) {
      for (int i = 0; i < NUM_JOINTS; i++) relaxJoint(i);
    } else {
      int channel = doc["ch"] | -1;
      if (channel < 0 || channel >= NUM_JOINTS) {
        sendErr("relax: bad ch");
        return;
      }
      relaxJoint(channel);
    }

  } else if (!strcmp(kind, "stop") || !strcmp(kind, "estop")) {
    stopAll();

  } else if (!strcmp(kind, "home")) {
    long msIn = doc["ms"] | -1L;
    float maxDelta = 0.0f;
    for (int i = 0; i < NUM_JOINTS; i++) {
      maxDelta = max(maxDelta, fabsf(HOME_ANGLES[i] - cur[i]));
    }
    uint32_t ms = (msIn < 0) ? durationMs(maxDelta) : (uint32_t)msIn;
    for (int i = 0; i < NUM_JOINTS; i++) {
      setTarget(i, HOME_ANGLES[i], ms);
    }

  } else if (!strcmp(kind, "drive")) {
    float left, right;
    if (!readNumber(doc["l"], left) || !readNumber(doc["r"], right)) {
      sendErr("drive: l/r expected");
      return;
    }
    motorTgt[0] = clampf(left, -1.0f, 1.0f);
    motorTgt[1] = clampf(right, -1.0f, 1.0f);

  } else if (!strcmp(kind, "speed")) {
    float value;
    if (readNumber(doc["deg_s"], value)) {
      defaultSpeed = clampf(value, 20.0f, 300.0f);
    }

  } else if (!strcmp(kind, "ping")) {
    sendLine("{\"t\":\"pong\"}");

  } else if (!strcmp(kind, "state")) {
    sendState();

  } else {
    sendErr("unknown cmd");
  }
}

void readLink() {
  while (LINK.available()) {
    char symbol = (char)LINK.read();
    if (symbol == '\n') {
      lineBuf[lineLen] = '\0';
      if (lineLen > 0 && lineBuf[lineLen - 1] == '\r') {
        lineBuf[lineLen - 1] = '\0';
      }
      if (lineLen > 0) {
        handleLine(lineBuf);
      }
      lineLen = 0;
    } else if (lineLen < sizeof(lineBuf) - 1) {
      lineBuf[lineLen++] = symbol;
    } else {
      lineLen = 0;  // переполнение буфера — строку выбрасываем
    }
  }
}

// ------------------------------------------------------------- анимация
void updateMotion(uint32_t now) {
  for (int i = 0; i < NUM_JOINTS; i++) {
    if (!moving[i]) continue;
    float progress = moveDur[i]
                       ? (float)(now - moveStart[i]) / (float)moveDur[i]
                       : 1.0f;
    if (progress >= 1.0f) {
      cur[i] = target[i];
      moving[i] = false;
    } else {
      float smooth = progress * progress * (3.0f - 2.0f * progress);
      cur[i] = startPos[i] + (target[i] - startPos[i]) * smooth;
    }
    applyJoint(i);
  }
}

// ------------------------------------------------------------- setup/loop
void setup() {
  DBG.begin(115200);
#if USE_USB_LINK
  LINK.begin(115200);
#else
  LINK.begin(115200, SERIAL_8N1, LINK_RX, LINK_TX);
#endif

  Wire.begin(I2C_SDA, I2C_SCL);
  Wire.setClock(400000);

  pwm.begin();
  pwm.setOscillatorFrequency(27000000);  // у большинства модулей кварц 27 МГц
  pwm.setPWMFreq(SERVO_FREQ);
  delay(20);

  for (int i = 0; i < NUM_JOINTS; i++) {
    cur[i] = startPos[i] = target[i] = HOME_ANGLES[i];
    moveStart[i] = millis();
    moveDur[i] = 0;
    moving[i] = false;
    applyJoint(i);
  }

#if MOTOR_ENABLED
  pinMode(PIN_AIN1, OUTPUT);
  pinMode(PIN_AIN2, OUTPUT);
  pinMode(PIN_BIN1, OUTPUT);
  pinMode(PIN_BIN2, OUTPUT);
#if MOTOR_DRIVER == 0
  pinMode(PIN_PWMA, OUTPUT);
  pinMode(PIN_PWMB, OUTPUT);
  analogWrite(PIN_PWMA, 0);
  analogWrite(PIN_PWMB, 0);
#endif
#endif

  lastCmdMs = millis();
  lastUpdateMs = millis();
  lastStateMs = millis();

  DBG.println();
  DBG.println("LoL Arm ready");
  scanI2C();

  sendLine("{\"t\":\"ready\",\"fw\":\"1.0\"}");
  sendState();
}

void loop() {
  readLink();
  uint32_t now = millis();

  if (now - lastUpdateMs >= UPDATE_MS) {
    lastUpdateMs = now;
    updateMotion(now);
#if MOTOR_ENABLED
    updateMotors();
#endif
    if (now - lastCmdMs > LINK_TIMEOUT_MS) {
      motorTgt[0] = 0.0f;
      motorTgt[1] = 0.0f;
    }
  }

  if (now - lastStateMs >= STATE_MS) {
    lastStateMs = now;
    sendState();
  }
}
