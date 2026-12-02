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
uint8_t crc(const uint8_t* bytes) {
  uint8_t value = 0xff;
  for (int i = 0; i < 2; ++i) {
    value ^= bytes[i];
    for (int bit = 0; bit < 8; ++bit)
      value = (value & 0x80) ? (value << 1) ^ 0x31 : value << 1;
  }
  return value;
}

void sample() {
  Wire.beginTransmission(0x44);
  Wire.write(0x24); Wire.write(0x00);  // SHT31 high repeatability, no clock stretching
  if (Wire.endTransmission() != 0) { Serial.println("SHT31 unavailable"); return; }
  delay(16);
  if (Wire.requestFrom(uint8_t(0x44), size_t(6)) != 6) return;
  uint8_t b[6];
  for (auto &v : b) v = Wire.read();
  if (crc(b) != b[2] || crc(b + 3) != b[5]) { Serial.println("SHT31 CRC error"); return; }
  float t = -45 + 175.0f * ((b[0] << 8) | b[1]) / 65535;
  float h = 100.0f * ((b[3] << 8) | b[4]) / 65535;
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
  bool connected = WiFi.status() == WL_CONNECTED;
  if (connected && !wasConnected) Serial.println(WiFi.localIP());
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
