// ELEGOO UNO R3 + DHT11 module and 10k NTC. Bench only. No HVAC connections.
// DHT11: S -> D2, + -> 5V, - -> GND. Follow the labels on the module.
// Fixed 10k from 5V to A0. NTC from A0 to GND. Use default AVcc reference.
// New to Arduino? Read setup() and loop() below first. The two functions
// above setup() handle the timing of the DHT11's messages.
#include <Arduino.h>

// D2 carries the DHT11's digital message. A0 measures a voltage.
constexpr uint8_t DATA_PIN = 2;
// Count each message so the laptop can spot gaps.
uint32_t sequence = 0;

// Wait until the wire goes HIGH or LOW, whichever we asked for.
// Give up after 150 microseconds so a bad connection can't freeze the Uno.
bool waitForLevel(uint8_t level) {
  const uint32_t start = micros();
  while (digitalRead(DATA_PIN) != level) {
    if (uint32_t(micros() - start) > 150) return false;
  }
  return true;
}

// Fill five small numbers (bytes) with the DHT11's reply.
// Return true if the reply passes our checks, false if we should skip it.
bool readDht11(uint8_t *bytes) {
  // Hold D2 low for 20 milliseconds to ask the sensor for a reading.
  digitalWrite(DATA_PIN, LOW);
  pinMode(DATA_PIN, OUTPUT);
  delay(20);
  // Let go of the wire and listen for the sensor's opening pulses.
  pinMode(DATA_PIN, INPUT_PULLUP);
  if (!waitForLevel(HIGH) || !waitForLevel(LOW) ||
      !waitForLevel(HIGH) || !waitForLevel(LOW)) return false;
  // The reply contains 40 bits (five groups of eight zeros and ones).
  for (uint8_t i = 0; i < 40; ++i) {
    // Measure how long the wire stays HIGH for this bit.
    if (!waitForLevel(HIGH)) return false;
    const uint32_t start = micros();
    if (!waitForLevel(LOW)) return false;
    const uint32_t width = micros() - start;
    if (width < 8 || width > 100) return false;
    // Short pulse = 0, long pulse = 1. Add this bit to its group of eight.
    bytes[i / 8] = (bytes[i / 8] << 1) | (width > 48);
  }
  // Bytes 0 and 1 give humidity, bytes 2 and 3 give temperature.
  // Byte 4 is a check number. Compare it with the last eight bits of
  // the sum, then reject values outside this room logger's expected range.
  const uint8_t sum = bytes[0] + bytes[1] + bytes[2] + bytes[3];
  return sum == bytes[4] && bytes[0] > 0 && bytes[1] <= 9 && bytes[3] <= 9 &&
         (bytes[0] * 10 + bytes[1]) <= 1000 && (bytes[2] * 10 + bytes[3]) <= 500;
}

// Runs once when you plug in or reset the Uno.
void setup() {
  // Listen on D2. A weak internal resistor keeps the idle wire HIGH.
  pinMode(DATA_PIN, INPUT_PULLUP);
  // Talk to the laptop over USB at the speed the logger expects.
  Serial.begin(9600);
}

// The Uno repeats this block for as long as it has power.
void loop() {
  // Give the DHT11 2.5 seconds between requests.
  delay(2500);
  // Start with five empty bytes and ask for a fresh reading.
  uint8_t data[5] = {};
  const bool valid = readDht11(data);

  // Read the thermistor even if the DHT11 failed.
  // A0 sees the voltage where the resistor and thermistor meet.
  // The Uno turns that voltage into a number from 0 to 1023.
  // With the NTC on the ground side, warming it lowers this number.
  // Add 16 readings, 1 millisecond apart, to smooth out noise.
  uint16_t total = 0;
  for (uint8_t i = 0; i < 16; ++i) {
    total += analogRead(A0);
    delay(1);
  }

  // Send one line per cycle. For example: DHT11,7,17.7,26.0,A0,596
  // That means message 7, 17.7 degrees C, 26.0% humidity and A0 count 596.
  Serial.print(F("DHT11,"));
  Serial.print(++sequence);
  if (valid) {
    Serial.print(',');
    // Print whole degrees, a decimal point and tenths of a degree.
    Serial.print(data[2]);
    Serial.print('.');
    Serial.print(data[3]);
    Serial.print(',');
    // Do the same for relative humidity.
    Serial.print(data[0]);
    Serial.print('.');
    Serial.print(data[1]);
  } else {
    // Tell the laptop the DHT11 failed instead of sending made-up zeros.
    Serial.print(F(",ERROR"));
  }
  Serial.print(F(",A0,"));
  // Divide by 16 to get the average. Adding 8 first rounds it to the
  // nearest whole count. println ends the line so the laptop can read it.
  // Python estimates temperature and saves the original count for later.
  Serial.println((total + 8) / 16);
}
