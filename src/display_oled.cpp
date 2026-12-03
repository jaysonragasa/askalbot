#include "display_oled.h"
#include <WiFi.h>

OledDisplay::OledDisplay(TwoWire &bus, uint8_t i2cAddr)
    : wire_(bus),
      addr_(i2cAddr),
      display_(SCREEN_WIDTH, SCREEN_HEIGHT, &bus, OLED_RESET, 400000UL, 400000UL) {}

bool OledDisplay::begin(RobotState &state) {
    state_ = &state;
    if (!bufferMutex_) {
        bufferMutex_ = xSemaphoreCreateMutex();
    }

    wire_.beginTransmission(addr_);
    if (wire_.endTransmission() == 0) {
        if (display_.begin(SSD1306_SWITCHCAPVCC, addr_, true, false)) {
            connected_ = true;
            state.telemetry.oledConnected = true;
            return true;
        }
    }

    connected_ = false;
    state.telemetry.oledConnected = false;
    return false;
}

void OledDisplay::drawBootProgress(int step, int totalSteps, const char *statusLine) {
    if (!connected_) return;
    display_.clearDisplay();
    display_.setTextSize(1);
    display_.setTextColor(SSD1306_WHITE);

    display_.setCursor(0, 0);
    if (state_) {
        display_.printf("ASKAL-BOT [ID:%s]", state_->binding.robotId);
    } else {
        display_.println(F("ASKAL-BOT 3DOF DOG"));
    }
    display_.drawLine(0, 10, 127, 10, SSD1306_WHITE);

    display_.setCursor(0, 16);
    display_.printf("Boot Step [%d/%d]", step, totalSteps);

    display_.setCursor(0, 28);
    display_.println(statusLine);

    int barWidth = (step * 120) / totalSteps;
    display_.drawRect(3, 46, 122, 12, SSD1306_WHITE);
    display_.fillRect(5, 48, barWidth, 8, SSD1306_WHITE);

    display_.display();
}

void OledDisplay::renderTelemetryFrame(const RobotState &state) {
    unsigned long nowMs = millis();
    bool identifying = (state.binding.identifyUntilMs != 0) &&
                       ((long)(state.binding.identifyUntilMs - nowMs) > 0);
    display_.invertDisplay(identifying ? (((nowMs / 150) % 2) == 0) : false);

    display_.clearDisplay();
    display_.setTextSize(1);
    display_.setTextColor(SSD1306_WHITE);

    // Header: Unique Robot ID + Mode + Fleet Tag (<= 21 chars)
    bool isBound = state.binding.boundControllerId.length() > 0;
    const char *tag = "[FREE]";
    if (isBound) {
        if (state.binding.groupActive)         tag = "[GRP]";
        else if (state.binding.selectedActive) tag = "[ACT]";
        else                                   tag = "[BND]";
    }
    display_.setCursor(0, 0);
    display_.printf("ID:%s %-5s %s",
                    state.binding.robotId,
                    modeToShortString(state.currentMode),
                    tag);
    display_.drawLine(0, 9, 127, 9, SSD1306_WHITE);

    display_.setCursor(0, 13);
    display_.printf("IP:%s", state.telemetry.activeIpStr.c_str());

    display_.setCursor(0, 24);
    if (identifying) {
        display_.print(F(">> IDENTIFY BLINK <<"));
    } else if (!state.armed) {
        display_.print(F("PWM:OFF  Hold CSC ARM"));
    } else if (state.disarmingPending) {
        display_.print(F("DISARMING -> SLEEP..."));
    } else {
        display_.printf("Loop:%4.0fHz (%3.1fms)", state.telemetry.loopHz, state.telemetry.loopTimeMs);
    }

    unsigned int freeHeapKb  = (unsigned int)(ESP.getFreeHeap() / 1024);
    unsigned int freePsramKb = (unsigned int)(ESP.getFreePsram() / 1024);
    display_.setCursor(0, 35);
    display_.printf("Mem:%uKB | PS:%uK", freeHeapKb, freePsramKb);

    display_.setCursor(0, 46);
    display_.printf("Pose: X%.0f Y%.0f Z%.0f", state.pose.initX, state.pose.initY, state.pose.initZ);

    display_.setCursor(0, 56);
    const char *stLabel = !state.armed ? "SAFE" : (state.telemetry.anyServoMoving ? "MOVE" : "IDLE");
    display_.printf("Spd:%3.0fd/s [%s]", state.gait.servoSpeedDegPerSec, stLabel);
}

void OledDisplay::taskEntry(void *param) {
    static_cast<OledDisplay *>(param)->taskLoop();
}

void OledDisplay::taskLoop() {
    for (;;) {
        if (state_ && !state_->telemetry.isOTAUpdating && connected_) {
            if (WiFi.status() == WL_CONNECTED) {
                state_->telemetry.activeIpStr = WiFi.localIP().toString();
            }

            if (SHARED_I2C_BUS) {
                if (!frameReady_ && bufferMutex_ &&
                    xSemaphoreTake(bufferMutex_, pdMS_TO_TICKS(20)) == pdTRUE) {
                    renderTelemetryFrame(*state_);
                    frameReady_ = true;
                    xSemaphoreGive(bufferMutex_);
                }
            } else {
                renderTelemetryFrame(*state_);
                display_.display();
            }
        }
        vTaskDelay(pdMS_TO_TICKS(150));
    }
}

void OledDisplay::startTask(RobotState &state) {
    state_ = &state;
    // Pin LCD formatting task to Core 0 with 8KB stack (Arduino loop() runs on Core 1)
    xTaskCreatePinnedToCore(
        OledDisplay::taskEntry,
        "LCD_Task",
        8192,
        this,
        1,
        &taskHandle_,
        0
    );
}

void OledDisplay::flushIfShared() {
    if (SHARED_I2C_BUS && connected_ && frameReady_) {
        if (bufferMutex_ && xSemaphoreTake(bufferMutex_, 0) == pdTRUE) {
            display_.display();
            frameReady_ = false;
            xSemaphoreGive(bufferMutex_);
        }
    }
}
