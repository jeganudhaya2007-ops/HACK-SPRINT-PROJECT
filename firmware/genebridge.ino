/*
  GeneBridge NFC terminal  (ESP32 + PN532 over I2C + SSD1306 OLED + 2 LEDs + buzzer)

  Libraries (Arduino Library Manager):
    Adafruit PN532, Adafruit SSD1306, Adafruit GFX Library, ArduinoJson (v7)
  Board: "ESP32 Dev Module"

  Wiring:
    PN532  SDA->GPIO21  SCL->GPIO22  VCC->3V3  GND->GND   (set the board switches to I2C)
    OLED   SDA->GPIO21  SCL->GPIO22  VCC->3V3  GND->GND
    Green LED  GPIO26 -> 220R -> LED -> GND
    Red LED    GPIO27 -> 220R -> LED -> GND
    Buzzer (active) GPIO25 -> buzzer -> GND

  Modes (set ONE below):
    SIM_MODE 0 : real hardware, talks to the backend over Wi-Fi.
    SIM_MODE 1 : Wokwi simulation. A push button on GPIO4 stands in for the card tap and
                 cycles through three test cards. Decisions come from a small local table
                 that mirrors the backend seed data, because Wokwi cannot reach localhost.
*/
#define SIM_MODE 0

#include <Wire.h>
#include <Adafruit_GFX.h>
#include <Adafruit_SSD1306.h>
#if !SIM_MODE
#include <WiFi.h>
#include <HTTPClient.h>
#include <ArduinoJson.h>
#include <Adafruit_PN532.h>
#endif

// ---- settings to edit ----
const char* WIFI_SSID   = "YOUR_HOTSPOT";
const char* WIFI_PASS   = "YOUR_PASSWORD";
const char* SERVER_URL  = "http://192.168.1.10:8000/api/tap";  // laptop IP running uvicorn
const char* DEVICE_KEY  = "terminal-demo-key";                 // must match GB_DEVICE_KEY
const int   DOCTOR_ID   = 1;
// --------------------------

#define PIN_GREEN 26
#define PIN_RED   27
#define PIN_BUZZ  25
#define PIN_BTN    4   // SIM_MODE only

Adafruit_SSD1306 oled(128, 64, &Wire, -1);
#if !SIM_MODE
Adafruit_PN532 nfc(-1, -1, &Wire);  // no IRQ / reset pin used; we poll
#endif

void show(const char* l1, const char* l2 = "") {
  oled.clearDisplay();
  oled.setTextColor(SSD1306_WHITE);
  oled.setTextSize(1); oled.setCursor(0, 0);  oled.println("GeneBridge terminal");
  oled.setTextSize(2); oled.setCursor(0, 20); oled.println(l1);
  oled.setTextSize(1); oled.setCursor(0, 54); oled.println(l2);
  oled.display();
}

void signalResult(bool ok) {
  digitalWrite(ok ? PIN_GREEN : PIN_RED, HIGH);
  if (ok) { digitalWrite(PIN_BUZZ, HIGH); delay(120); digitalWrite(PIN_BUZZ, LOW); }
  else    { digitalWrite(PIN_BUZZ, HIGH); delay(600); digitalWrite(PIN_BUZZ, LOW); }
  delay(1500);
  digitalWrite(PIN_GREEN, LOW); digitalWrite(PIN_RED, LOW);
}

#if SIM_MODE
// Local copy of the backend seed data: card -> result for doctor 1
struct Card { const char* id; const char* result; const char* msg; };
Card cards[] = {
  {"04A1B2C3", "allowed", "ACCESS OK"},
  {"04D4E5F6", "expired", "CONSENT END"},
  {"04778899", "denied",  "NO CONSENT"},
};
int nextCard = 0;

void setup() {
  Serial.begin(115200);
  pinMode(PIN_GREEN, OUTPUT); pinMode(PIN_RED, OUTPUT); pinMode(PIN_BUZZ, OUTPUT);
  pinMode(PIN_BTN, INPUT_PULLUP);
  Wire.begin(21, 22);
  if (!oled.begin(SSD1306_SWITCHCAPVCC, 0x3C)) Serial.println("OLED not found");
  show("TAP CARD", "press button = tap");
}

void loop() {
  if (digitalRead(PIN_BTN) == LOW) {
    Card c = cards[nextCard]; nextCard = (nextCard + 1) % 3;
    Serial.printf("tap card=%s -> %s\n", c.id, c.result);
    show(c.msg, c.id);
    signalResult(strcmp(c.result, "allowed") == 0);
    show("TAP CARD", "press button = tap");
    while (digitalRead(PIN_BTN) == LOW) delay(10);
  }
  delay(20);
}

#else  // ---------------- real hardware ----------------

void wifiConnect() {
  show("WIFI...", WIFI_SSID);
  WiFi.begin(WIFI_SSID, WIFI_PASS);
  unsigned long t0 = millis();
  while (WiFi.status() != WL_CONNECTED && millis() - t0 < 20000) delay(300);
}

void setup() {
  Serial.begin(115200);
  pinMode(PIN_GREEN, OUTPUT); pinMode(PIN_RED, OUTPUT); pinMode(PIN_BUZZ, OUTPUT);
  Wire.begin(21, 22);
  if (!oled.begin(SSD1306_SWITCHCAPVCC, 0x3C)) Serial.println("OLED not found");
  nfc.begin();
  uint32_t ver = nfc.getFirmwareVersion();
  if (!ver) { show("NO PN532", "check wiring/I2C"); while (1) delay(1000); }
  nfc.SAMConfig();
  wifiConnect();
  show("TAP CARD", WiFi.status() == WL_CONNECTED ? "wifi ok" : "wifi FAILED");
}

String uidHex(uint8_t* uid, uint8_t len) {
  String s;
  for (uint8_t i = 0; i < len; i++) { if (uid[i] < 0x10) s += "0"; s += String(uid[i], HEX); }
  s.toUpperCase();
  return s;
}

void loop() {
  uint8_t uid[7] = {0}; uint8_t len = 0;
  if (!nfc.readPassiveTargetID(PN532_MIFARE_ISO14443A, uid, &len, 500)) return;
  String id = uidHex(uid, len);
  Serial.println("card " + id);
  show("CHECKING", id.c_str());

  if (WiFi.status() != WL_CONNECTED) wifiConnect();
  unsigned long t0 = millis();
  HTTPClient http;
  http.setTimeout(5000);
  http.begin(SERVER_URL);
  http.addHeader("Content-Type", "application/json");
  http.addHeader("x-device-key", DEVICE_KEY);
  String body = "{\"card_id\":\"" + id + "\",\"doctor_id\":" + String(DOCTOR_ID) + "}";
  int code = http.POST(body);

  if (code == 200) {
    JsonDocument doc;
    DeserializationError err = deserializeJson(doc, http.getString());
    if (err) {
      Serial.printf("json error: %s\n", err.c_str());
      show("BAD RESP", id.c_str());
      signalResult(false);
    } else {
      const char* res = doc["result"] | "error";
      const char* msg = doc["message"] | "ERROR";
      Serial.printf("%s in %lu ms\n", res, millis() - t0);   // use this for your latency test
      show(msg, id.c_str());
      signalResult(strcmp(res, "allowed") == 0);
    }
  } else {
    Serial.printf("http error %d\n", code);
    show("SERVER ERR", String(code).c_str());
    signalResult(false);
  }
  http.end();
  show("TAP CARD", "");
  delay(800);
}
#endif
