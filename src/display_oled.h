#pragma once

#include "imu_sensor.h"
#include "robot_types.h"
#include <Adafruit_GFX.h>
#include <Adafruit_SSD1306.h>
#include <Wire.h>

class OledDisplay {
public:
    explicit OledDisplay(TwoWire &bus, uint8_t i2cAddr = 0x3C);

    bool begin(RobotState &state);
    void drawBootProgress(int step, int totalSteps, const char *statusLine);
    void startTask(RobotState &state, ImuSensor *imu = nullptr);
    void flushIfShared();

private:
    static constexpr int SCREEN_WIDTH  = 128;
    static constexpr int SCREEN_HEIGHT = 64;
    static constexpr int OLED_RESET    = -1;

    static void taskEntry(void *param);
    void taskLoop();
    void renderActivePage(const RobotState &state);
    void renderTelemetryFrame(const RobotState &state);
    void renderEyeFrame(const RobotState &state);

    TwoWire &wire_;
    uint8_t addr_;
    Adafruit_SSD1306 display_;
    RobotState *state_ = nullptr;
    ImuSensor  *imu_   = nullptr;
    TaskHandle_t taskHandle_ = nullptr;
    SemaphoreHandle_t bufferMutex_ = nullptr;
    volatile bool frameReady_ = false;
    bool connected_ = false;

    // Animated Eye state (runs exclusively on Core 0!)
    float lookX_ = 0.0f;
    float lookY_ = 0.0f;
    float rollTilt_ = 0.0f;
    float sleepOpen_ = 1.0f;
    unsigned long nextBlinkMs_ = 0;
    unsigned long blinkStartMs_ = 0;
    bool blinking_ = false;
    bool doubleBlinkPending_ = false;
};
