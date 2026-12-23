#pragma once
#include <Arduino.h>
#include "config.h"

class Indicators {
public:
  void begin() {
    pinMode(PIN_GREEN_LED, OUTPUT);
    pinMode(PIN_RED_LED, OUTPUT);
    pinMode(PIN_BUZZER, OUTPUT);
    pinMode(PIN_BTN_TAP, INPUT_PULLUP);
    off();
  }

  void off() {
    digitalWrite(PIN_GREEN_LED, LOW);
    digitalWrite(PIN_RED_LED, LOW);
    digitalWrite(PIN_BUZZER, LOW);
  }

  void signalGranted() {
    digitalWrite(PIN_RED_LED, LOW);
    digitalWrite(PIN_GREEN_LED, HIGH);
    digitalWrite(PIN_BUZZER, HIGH);
    delay(120);
    digitalWrite(PIN_BUZZER, LOW);
    delay(1500);
    off();
  }

  void signalDenied() {
    digitalWrite(PIN_GREEN_LED, LOW);
    digitalWrite(PIN_RED_LED, HIGH);
    digitalWrite(PIN_BUZZER, HIGH);
    delay(550);
    digitalWrite(PIN_BUZZER, LOW);
    delay(1500);
    off();
  }

  bool tapButtonPressed() {
    return digitalRead(PIN_BTN_TAP) == LOW;
  }
};
