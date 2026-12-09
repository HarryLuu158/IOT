#include <Arduino.h>
#include <HTTPClient.h>
#include <WebServer.h>
#include <WiFi.h>
#include <Wire.h>
#include <cmath>
#if __has_include("config.h")
#include "config.h"
#else
#include "config.example.h"
#endif
#include "model.h"

WebServer web(80);
uint32_t lastPoll, lastContact;
bool fanOn = true;
String post(const char* path, const String& body) {
  HTTPClient client;
  client.setTimeout(1800);
  client.setConnectTimeout(1000);
  client.begin(String(GATEWAY_URL) + path);
  client.addHeader("X-Node-Key", NODE_KEY);
  client.addHeader("Content-Type", "application/json");
  int status = client.POST(body);
  String result = status == 200 ? client.getString() : "";
  client.end();
  if (result.isEmpty()) Serial.printf("Gateway %s status=%d\n", path, status);
  return result;
}

#ifdef SENSOR_NODE
constexpr uint8_t DHT20_ADDR = 0x38;
bool dht20Ready = false;

uint8_t crc(const uint8_t* bytes, size_t len) {
  uint8_t value = 0xff;
  for (size_t i = 0; i < len; ++i) {
    value ^= bytes[i];
    for (int bit = 0; bit < 8; ++bit)
      value = (value & 0x80) ? (value << 1) ^ 0x31 : value << 1;
  }
  return value;
}

bool ensureSensorReady() {
  if (dht20Ready) return true;
  if (Wire.requestFrom(DHT20_ADDR, size_t(1)) != 1) {
    Serial.println("DHT20/AHT20 unavailable");
    return false;
  }
  uint8_t status = Wire.read();
  if ((status & 0x08) == 0) {
    Wire.beginTransmission(DHT20_ADDR);
    Wire.write(0xBE); Wire.write(0x08); Wire.write(0x00);  // DHT20/AHT20 calibration init
    if (Wire.endTransmission() != 0) { Serial.println("DHT20/AHT20 init failed"); return false; }
    delay(10);
  }
  dht20Ready = true;
  return true;
}

void sample() {
  if (!ensureSensorReady()) return;
  Wire.beginTransmission(DHT20_ADDR);
  Wire.write(0xAC); Wire.write(0x33); Wire.write(0x00);  // DHT20/AHT20 trigger measurement
  if (Wire.endTransmission() != 0) { Serial.println("DHT20/AHT20 unavailable"); dht20Ready = false; return; }
  delay(80);
  uint8_t b[7]{};
  for (int attempt = 0; attempt < 5; ++attempt) {
    if (Wire.requestFrom(DHT20_ADDR, size_t(7)) != 7) {
      Serial.println("DHT20/AHT20 read failed");
      return;
    }
    for (auto &v : b) v = Wire.read();
    if ((b[0] & 0x80) == 0) break;
    delay(10);
  }
  if ((b[0] & 0x80) != 0) { Serial.println("DHT20/AHT20 busy timeout"); return; }
  if (crc(b, 6) != b[6]) { Serial.println("DHT20/AHT20 CRC error"); return; }
  uint32_t rawH = (uint32_t(b[1]) << 12) | (uint32_t(b[2]) << 4) | (b[3] >> 4);
  uint32_t rawT = (uint32_t(b[3] & 0x0F) << 16) | (uint32_t(b[4]) << 8) | b[5];
  float h = 100.0f * rawH / 1048576.0f;
  float t = 200.0f * rawT / 1048576.0f - 50.0f;
  int best = 0;
  float minDistance = INFINITY;
  for (int i = 0; i < 3; ++i) {
    float x = (t - MODEL_CENTERS[i][0]) / MODEL_SCALE[0];
    float y = (h - MODEL_CENTERS[i][1]) / MODEL_SCALE[1];
    float distance = x*x + y*y;
    if (distance < minDistance) { best = i; minDistance = distance; }
  }
  String data = "{\"temperature\":" + String(t, 2) + ",\"humidity\":" + String(h, 2)
                + ",\"condition\":\"" + MODEL_LABELS[best] + "\"}";
  Serial.println(data);
  post("/api/sensor", data);
}
#else
void drive(bool on) {
  fanOn = on;
  digitalWrite(FAN_GPIO, on ? HIGH : LOW);
}
void pollFan() {
  String result = post("/api/fan", fanOn ? "{\"fan\":true}" : "{\"fan\":false}");
  if (result == "1" || result == "0") {
    lastContact = millis();
    drive(result == "1");
  }
}
void setupWeb() {
  web.on("/", HTTP_GET, [] {
    if (!web.authenticate("operator", NODE_KEY)) return web.requestAuthentication();
    String page = "<!doctype html><meta name=viewport content='width=device-width'><h1>Cabinet fan</h1><p>GPIO output: ";
    page += fanOn ? "ON" : "OFF";
    page += "</p><form method=post action='/mode'><button name=m value=auto>Auto</button> <button name=m value=on>On</button> <button name=m value=off>Off</button></form>";
    web.send(200, "text/html", page);
  });
  web.on("/mode", HTTP_POST, [] {
    if (!web.authenticate("operator", NODE_KEY)) return web.requestAuthentication();
    String mode = web.arg("m");
    if (mode != "on" && mode != "off" && mode != "auto") return web.send(400, "text/plain", "Invalid mode");
    if (post("/api/mode", "{\"mode\":\"" + mode + "\"}").isEmpty())
      return web.send(503, "text/plain", "Gateway unavailable");
    pollFan();
    web.sendHeader("Location", "/"); web.send(303);
  });
  web.begin();
}
#endif

void setup() {
  Serial.begin(115200);
  delay(800);
  Serial.println("Booting node, connecting WiFi...");
#ifdef SENSOR_NODE
  Wire.begin(SENSOR_SDA, SENSOR_SCL);
#else
  pinMode(FAN_GPIO, OUTPUT);
  drive(true);
#endif
  WiFi.mode(WIFI_STA);
  WiFi.setAutoReconnect(true);
  WiFi.begin(WIFI_SSID, WIFI_PASS);
#ifndef SENSOR_NODE
  setupWeb();
#endif
}
void loop() {
  static bool wasConnected = false;
  static uint32_t lastWaitLog = 0;
  bool connected = WiFi.status() == WL_CONNECTED;
  if (connected && !wasConnected) Serial.println(WiFi.localIP());
  if (!connected && millis() - lastWaitLog >= 5000) {
    lastWaitLog = millis();
    Serial.printf("Waiting WiFi (status=%d)...\n", WiFi.status());
  }
  wasConnected = connected;
#ifdef SENSOR_NODE
  if (connected && millis() - lastPoll >= 5000) { lastPoll = millis(); sample(); }
#else
  web.handleClient();
  if (connected && millis() - lastPoll >= 1000) { lastPoll = millis(); pollFan(); }
  if (millis() - lastContact > 15000) drive(true);
#endif
  delay(2);
}
