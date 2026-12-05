#include "discovery.h"
#include "display_oled.h"
#include "gait_engine.h"
#include "imu_sensor.h"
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
ImuSensor        imu(oledWire, Wire);
ServoDriver      servos(Wire, 0x40);
GaitEngine       gaitEngine;
DiscoveryService discovery(DISCOVERY_UDP_PORT);
WebApi           webApi(robot, servos, storage, 80);

// Fixed 50Hz loop timing & profiling
unsigned long lastUpdateMs   = 0;
unsigned long lastHzUpdateMs = 0;
unsigned long wifiLostSinceMs = 0;
int           loopCounter    = 0;

void initI2CBuses() {
    Wire.setPins(PCA_SDA_PIN, PCA_SCL_PIN);
    Wire.begin(PCA_SDA_PIN, PCA_SCL_PIN, 400000UL);
    Wire.setTimeOut(20);

    if (!SHARED_I2C_BUS) {
        Wire1.setPins(OLED_SDA_PIN, OLED_SCL_PIN);
        // 400 kHz Fast I2C on Wire1 for silky 25 FPS EVE eyes + rapid MPU6050 polling
        Wire1.begin(OLED_SDA_PIN, OLED_SCL_PIN, 400000UL);
        Wire1.setTimeOut(20);
    }
}

bool connectToSingleSSID(const char *targetSsid, const char *targetPass, const char *label,
                         unsigned long timeoutMs, bool showBootOled) {
    WiFi.persistent(false);
    WiFi.softAPdisconnect(true);
    WiFi.disconnect(true, true);
    delay(80);
    WiFi.mode(WIFI_STA);
    WiFi.setSleep(false);
    WiFi.setAutoReconnect(true);

    WiFi.begin(targetSsid, targetPass);
    // MUST be called AFTER WiFi.begin() on ESP32-S3 SuperMini so RF doesn't saturate crystal
    WiFi.setTxPower(WIFI_POWER_8_5dBm);

    unsigned long wifiStart = millis();
    int attempt = 0;
    while (WiFi.status() != WL_CONNECTED && (millis() - wifiStart) < timeoutMs) {
        delay(250);
        attempt++;
        if (showBootOled) {
            char statusMsg[32];
            snprintf(statusMsg, sizeof(statusMsg), "%s (%ds)", label,
                     (int)((millis() - wifiStart) / 1000));
            oled.drawBootProgress(3, 4, statusMsg);
        }
        if (attempt == 24 && WiFi.status() != WL_CONNECTED) {
            WiFi.disconnect();
            delay(50);
            WiFi.begin(targetSsid, targetPass);
            WiFi.setTxPower(WIFI_POWER_8_5dBm);
        }
    }

    if (WiFi.status() == WL_CONNECTED) {
        robot.telemetry.isFallbackAP = false;
        robot.telemetry.activeIpStr = WiFi.localIP().toString();
        return true;
    }
    return false;
}

void startFallbackSoftAP() {
    WiFi.disconnect(true, true);
    delay(80);
    WiFi.mode(WIFI_AP);
    WiFi.softAP(robot.binding.robotName.c_str(), ROBOT_FALLBACK_AP_PASS);
    WiFi.setTxPower(WIFI_POWER_8_5dBm);
    robot.telemetry.isFallbackAP = true;
    robot.telemetry.activeIpStr = WiFi.softAPIP().toString();
}

void connectWiFiWithBootProgress() {
    oled.drawBootProgress(3, 4, "Scanning WiFi...");
    WiFi.persistent(false);
    WiFi.disconnect(true, true);
    delay(80);
    WiFi.mode(WIFI_STA);
    WiFi.setSleep(false);
    WiFi.setTxPower(WIFI_POWER_8_5dBm);

    // Quick active scan so outdoor boot joins ASKAL-CTRL immediately without waiting 15s for Home WiFi!
    bool foundHome = false;
    bool foundCtrlAP = false;
    int n = WiFi.scanNetworks(false, false, false, 180);
    for (int i = 0; i < n; i++) {
        String s = WiFi.SSID(i);
        if (s == ssid) foundHome = true;
        if (s == CTRL_AP_SSID) foundCtrlAP = true;
    }
    WiFi.scanDelete();

    // Priority at home: Home WiFi first (preserves OTA at 192.168.1.42!);
    // Outdoors: joins Anbernic AP (ASKAL-CTRL) automatically;
    // If neither exists: opens fallback robot AP (ASKAL-xxxx @ 192.168.4.1) for phone Web UI!
    if (foundHome && connectToSingleSSID(ssid, password, "Home WiFi", 12000, true)) {
        return;
    }
    if (foundCtrlAP && connectToSingleSSID(CTRL_AP_SSID, CTRL_AP_PASS, "Anbernic AP", 10000, true)) {
        return;
    }
    // Hidden-SSID fallback attempt for Home WiFi if scan missed it
    if (!foundHome && !foundCtrlAP && connectToSingleSSID(ssid, password, "Home WiFi", 6000, true)) {
        return;
    }
    // Final fallback: start Robot SoftAP so phone or handheld can connect directly anywhere!
    oled.drawBootProgress(3, 4, "AP: 192.168.4.1");
    startFallbackSoftAP();
}

void handlePendingWifiSwitch() {
    WifiSwitchTarget target = robot.telemetry.pendingWifiSwitch;
    if (target == WIFI_SWITCH_NONE) {
        return;
    }
    robot.telemetry.pendingWifiSwitch = WIFI_SWITCH_NONE;

    // Safely park motion before switching networks
    robot.zeroMotionInputs();
    delay(650); // Give Anbernic a moment to spin up ASKAL-CTRL or restore Home WiFi!

    if (target == WIFI_SWITCH_CTRL_AP) {
        robot.telemetry.activeIpStr = "Join AP...";
        if (!connectToSingleSSID(CTRL_AP_SSID, CTRL_AP_PASS, "Anbernic AP", 12000, false)) {
            // If Anbernic AP didn't come up, fall back cleanly to Home WiFi
            if (!connectToSingleSSID(ssid, password, "Home WiFi", 8000, false)) {
                startFallbackSoftAP();
            }
        }
    } else if (target == WIFI_SWITCH_HOME) {
        robot.telemetry.activeIpStr = "Join Home...";
        if (!connectToSingleSSID(ssid, password, "Home WiFi", 12000, false)) {
            if (!connectToSingleSSID(CTRL_AP_SSID, CTRL_AP_PASS, "Anbernic AP", 8000, false)) {
                startFallbackSoftAP();
            }
        }
    }

    // Re-bind UDP socket cleanly on the new Wi-Fi interface!
    discovery.begin();
    wifiLostSinceMs = 0;
}

void pollWifiAutoRescan(unsigned long nowMs) {
    if (robot.telemetry.isFallbackAP) {
        return;
    }
    if (WiFi.status() == WL_CONNECTED) {
        wifiLostSinceMs = 0;
        return;
    }
    if (wifiLostSinceMs == 0) {
        wifiLostSinceMs = nowMs;
        return;
    }
    // If current AP/router disappeared for >8s (e.g. Anbernic exited AP back to Home WiFi),
    // automatically scan and reconnect to whichever known network is available!
    if ((long)(nowMs - wifiLostSinceMs) >= 8000L) {
        wifiLostSinceMs = nowMs;
        robot.zeroMotionInputs();
        robot.telemetry.activeIpStr = "Rescan...";
        bool foundHome = false;
        bool foundCtrlAP = false;
        int n = WiFi.scanNetworks(false, false, false, 150);
        for (int i = 0; i < n; i++) {
            String s = WiFi.SSID(i);
            if (s == ssid) foundHome = true;
            if (s == CTRL_AP_SSID) foundCtrlAP = true;
        }
        WiFi.scanDelete();

        if (foundHome && connectToSingleSSID(ssid, password, "Home WiFi", 10000, false)) {
            discovery.begin();
            wifiLostSinceMs = 0;
            return;
        }
        if (foundCtrlAP && connectToSingleSSID(CTRL_AP_SSID, CTRL_AP_PASS, "Anbernic AP", 10000, false)) {
            discovery.begin();
            wifiLostSinceMs = 0;
            return;
        }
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

    // Step 1: I2C Buses, OLED Display & MPU6050 IMU (all on Wire1 -> Core 0!)
    initI2CBuses();
    oled.begin(robot);
    bool imuOk = imu.begin(robot);
    oled.drawBootProgress(1, 4, imuOk ? "I2C + MPU6050 OK" : "Dual I2C (No IMU)");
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

    // Step 4: Launch Core 0 Wire1 (IMU + OLED) Task (Robot stays DISARMED until armed!)
    oled.drawBootProgress(4, 4, "Ready (DISARMED)");
    delay(200);
    lastUpdateMs = millis();

    oled.startTask(robot, imu.isOnSecondaryBus() ? nullptr : &imu);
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
    handlePendingWifiSwitch();
    pollWifiAutoRescan(nowMs);
    webApi.checkWatchdog(nowMs);

    // Fixed 50Hz (20ms) Real-Time Kinematics & Speed-Limited Servo Update
    if (nowMs - lastUpdateMs >= (unsigned long)UPDATE_INTERVAL_MS) {
        unsigned long ikStartUs = micros();
        float dtSec = (nowMs - lastUpdateMs) / 1000.0f;
        lastUpdateMs = nowMs;
        if (dtSec > 0.1f) dtSec = 0.02f;

        if (imu.isConnected() && imu.isOnSecondaryBus()) {
            imu.poll(robot);
        }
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

    // Debounced Auto-Save to NVS Flash (+ immediate save when IMU Auto-Tuner completes!)
    if (robot.imu.autoTuneSavePending) {
        robot.imu.autoTuneSavePending = false;
        storage.savePose(robot);
    }
    storage.pollAutoSave(robot, nowMs);

    // Yield briefly to keep WiFi/TCP stack responsive
    delayMicroseconds(200);
}
