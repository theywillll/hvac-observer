// ELEGOO UNO R3 + three-pin DHT11 module. Bench only. No HVAC connections.
// DATA -> D2, VCC -> 5V, GND -> GND. Use the module's printed labels.
#include <Arduino.h>

constexpr uint8_t DATA_PIN = 2;
uint32_t sequence = 0;

// The DHT11 replies with a low/high preamble followed by 40 pulse widths.
// Each wait is bounded so a disconnected sensor cannot stall the logger.
bool waitForLevel(uint8_t level) {
  const uint32_t start = micros();
  while (digitalRead(DATA_PIN) != level) {
    if (uint32_t(micros() - start) > 150) return false;
  }
  return true;
}

bool readDht11(uint8_t *bytes) {
  digitalWrite(DATA_PIN, LOW);
  pinMode(DATA_PIN, OUTPUT);
  delay(20);
  pinMode(DATA_PIN, INPUT_PULLUP);
  if (!waitForLevel(HIGH) || !waitForLevel(LOW) ||
      !waitForLevel(HIGH) || !waitForLevel(LOW)) return false;
  for (uint8_t i = 0; i < 40; ++i) {
    if (!waitForLevel(HIGH)) return false;
    const uint32_t start = micros();
    if (!waitForLevel(LOW)) return false;
    const uint32_t width = micros() - start;
    if (width < 8 || width > 100) return false;
    bytes[i / 8] = (bytes[i / 8] << 1) | (width > 48);
  }
  const uint8_t sum = bytes[0] + bytes[1] + bytes[2] + bytes[3];
  return sum == bytes[4] && bytes[0] > 0 && bytes[1] <= 9 && bytes[3] <= 9 &&
         (bytes[0] * 10 + bytes[1]) <= 1000 && (bytes[2] * 10 + bytes[3]) <= 500;
}

void setup() {
  pinMode(DATA_PIN, INPUT_PULLUP);
  Serial.begin(9600);
}

void loop() {
  delay(2500);
  uint8_t data[5] = {};
  const bool valid = readDht11(data);
  Serial.print(F("DHT11,"));
  Serial.print(++sequence);
  if (!valid) {
    Serial.println(F(",ERROR"));
    return;
  }
  Serial.print(',');
  Serial.print(data[2]);
  Serial.print('.');
  Serial.print(data[3]);
  Serial.print(',');
  Serial.print(data[0]);
  Serial.print('.');
  Serial.println(data[1]);
}
