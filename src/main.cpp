#include "discovery.h"
#include "display_oled.h"
#include "gait_engine.h"
#include "robot_types.h"
#include "secrets.h"
#include "servo_driver.h"
#include "storage.h"
#include "web_api.h"

#include <Arduino.h>
#include <ArduinoOTA.h>
#include <ESPmDNS.h>
#include <WiFi.h>
#include <Wire.h>

// -----------------------------------------------------------------------------
// Composition Root — Wires all single-responsibility subsystems together
// -----------------------------------------------------------------------------
namespace {
TwoWire &oledWire = SHARED_I2C_BUS ? Wire : Wire1;

RobotState       robot;
ConfigStorage    storage;
OledDisplay      oled(oledWire, 0x3C);
ServoDriver      servos(Wire, 0x40);
GaitEngine       gaitEngine;
DiscoveryService discovery(DISCOVERY_UDP_PORT);
WebApi           webApi(robot, servos, storage, 80);

// Fixed 50Hz loop timing & profiling
unsigned long lastUpdateMs   = 0;
unsigned long lastHzUpdateMs = 0;
int           loopCounter    = 0;

void initI2CBuses() {
    Wire.setPins(PCA_SDA_PIN, PCA_SCL_PIN);
    Wire.begin(PCA_SDA_PIN, PCA_SCL_PIN, 400000UL);
    Wire.setTimeOut(20);

    if (!SHARED_I2C_BUS) {
        Wire1.setPins(OLED_SDA_PIN, OLED_SCL_PIN);
        Wire1.begin(OLED_SDA_PIN, OLED_SCL_PIN, 400000UL);
        Wire1.setTimeOut(20);
    }
}

void connectWiFiWithBootProgress() {
    oled.drawBootProgress(3, 4, "Connecting WiFi...");
    WiFi.persistent(false);
    WiFi.disconnect(true, true); // Clear stale cached network state from NVS
    delay(100);
    WiFi.mode(WIFI_STA);
    WiFi.setSleep(false);        // Disable WiFi modem sleep for reliable WPA2 handshake
    WiFi.setAutoReconnect(true);

    WiFi.begin(ssid, password);
    // MUST be called AFTER WiFi.begin() on ESP32-S3 SuperMini so RF doesn't saturate crystal
    WiFi.setTxPower(WIFI_POWER_8_5dBm);

    unsigned long wifiStart = millis();
    int attempt = 0;
    while (WiFi.status() != WL_CONNECTED && (millis() - wifiStart) < 15000) {
        delay(250);
        attempt++;
        char statusMsg[32];
        wl_status_t st = WiFi.status();
        const char *stName = (st == WL_NO_SSID_AVAIL) ? "No SSID" :
                             (st == WL_CONNECT_FAILED) ? "Auth Fail" :
                             (st == WL_CONNECTION_LOST) ? "Conn Lost" : "Wait DHCP";
        snprintf(statusMsg, sizeof(statusMsg), "WiFi:%s (%ds)", stName,
                 (int)((millis() - wifiStart) / 1000));
        oled.drawBootProgress(3, 4, statusMsg);

        if (attempt == 28 && WiFi.status() != WL_CONNECTED) {
            WiFi.disconnect();
            delay(50);
            WiFi.begin(ssid, password);
            WiFi.setTxPower(WIFI_POWER_8_5dBm);
        }
    }

    if (WiFi.status() == WL_CONNECTED) {
        robot.telemetry.activeIpStr = WiFi.localIP().toString();
    } else {
        robot.telemetry.activeIpStr = "No WiFi";
    }
}

void setupOTAAndMDNS() {
    if (MDNS.begin("askalbot-rc")) {
        MDNS.addService("http", "tcp", 80);
    }

    ArduinoOTA.setHostname("askalbot-rc");
    ArduinoOTA.onStart([]() {
        robot.telemetry.isOTAUpdating = true;
        servos.disableAll(robot);
    });
    ArduinoOTA.onEnd([]() { robot.telemetry.isOTAUpdating = false; });
    ArduinoOTA.onError([](ota_error_t) { robot.telemetry.isOTAUpdating = false; });
    ArduinoOTA.begin();
}
} // namespace

void setup() {
    Serial.begin(115200);

    robot.initRuntime();
    storage.load(robot);

    // Step 1: I2C Buses & OLED Display
    initI2CBuses();
    oled.begin(robot);
    oled.drawBootProgress(1, 4, SHARED_I2C_BUS ? "Shared I2C (6,7) OK" : "Dual I2C (6,7|4,5)");
    delay(200);

    // Step 2: PCA9685 16-Channel PWM Servo Driver (All channels OFF — DISARMED on boot!)
    oled.drawBootProgress(2, 4, "PCA9685 Safe PWM OFF");
    servos.begin(robot);
    delay(200);

    // Step 3: WiFi, mDNS, OTA, UDP Fleet Discovery, HTTP Web API
    connectWiFiWithBootProgress();
    setupOTAAndMDNS();
    discovery.begin();
    webApi.begin();

    // Step 4: Launch Core 0 OLED Telemetry Task (Robot stays DISARMED until armed!)
    oled.drawBootProgress(4, 4, "Ready (DISARMED)");
    delay(200);
    lastUpdateMs = millis();

    oled.startTask(robot);
}

void loop() {
    ArduinoOTA.handle();
    if (robot.telemetry.isOTAUpdating) {
        delay(1);
        return;
    }

    webApi.handleClient();
    oled.flushIfShared();

    unsigned long nowMs = millis();
    discovery.poll(robot, servos, nowMs);
    webApi.checkWatchdog(nowMs);

    // Fixed 50Hz (20ms) Real-Time Kinematics & Speed-Limited Servo Update
    if (nowMs - lastUpdateMs >= (unsigned long)UPDATE_INTERVAL_MS) {
        unsigned long ikStartUs = micros();
        float dtSec = (nowMs - lastUpdateMs) / 1000.0f;
        lastUpdateMs = nowMs;
        if (dtSec > 0.1f) dtSec = 0.02f;

        gaitEngine.update(robot, dtSec);
        servos.stepWithSpeedLimit(robot, dtSec, nowMs);

        unsigned long ikElapsedUs = micros() - ikStartUs;
        robot.telemetry.loopTimeMs =
            robot.telemetry.loopTimeMs * 0.8f + (ikElapsedUs / 1000.0f) * 0.2f;
    }

    // Measure Control Loop Frequency (Hz)
    loopCounter++;
    if (nowMs - lastHzUpdateMs >= 1000) {
        robot.telemetry.loopHz = (loopCounter * 1000.0f) / (float)(nowMs - lastHzUpdateMs);
        loopCounter = 0;
        lastHzUpdateMs = nowMs;
    }

    // Debounced Auto-Save to NVS Flash
    storage.pollAutoSave(robot, nowMs);

    // Yield briefly to keep WiFi/TCP stack responsive
    delayMicroseconds(200);
}
