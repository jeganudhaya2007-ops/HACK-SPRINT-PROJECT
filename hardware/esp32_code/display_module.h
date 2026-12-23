#pragma once
#include <Wire.h>
#include <Adafruit_GFX.h>
#include <Adafruit_SSD1306.h>
#include "config.h"

class DisplayModule {
  Adafruit_SSD1306 oled;
  bool ok = false;

public:
  DisplayModule() : oled(128, 64, &Wire, -1) {}

  bool begin() {
    Wire.begin(PIN_I2C_SDA, PIN_I2C_SCL);
    ok = oled.begin(SSD1306_SWITCHCAPVCC, OLED_ADDR);
    if (!ok) Serial.println("[OLED] SSD1306 not found at 0x3C");
    return ok;
  }

  void show(const char* line1, const char* line2 = "") {
    if (!ok) return;
    oled.clearDisplay();
    oled.setTextColor(SSD1306_WHITE);
    oled.setTextSize(1);
    oled.setCursor(0, 0);
    oled.println("GenoSecure Edge");
    oled.setTextSize(2);
    oled.setCursor(0, 18);
    oled.println(line1);
    oled.setTextSize(1);
    oled.setCursor(0, 52);
    oled.println(line2);
    oled.display();
  }
};
