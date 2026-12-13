#include "display_oled.h"
#include <WiFi.h>
#include <esp_system.h>
#include <math.h>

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
            display_.setRotation(state.screen.flip ? 2 : 0);
            nextBlinkMs_ = millis() + 2500;
            return true;
        }
    }

    connected_ = false;
    state.telemetry.oledConnected = false;
    return false;
}

void OledDisplay::drawBootProgress(int step, int totalSteps, const char *statusLine) {
    if (!connected_) return;
    if (state_) {
        display_.setRotation(state_->screen.flip ? 2 : 0);
    }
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
    display_.clearDisplay();
    display_.setTextSize(1);
    display_.setTextColor(SSD1306_WHITE);

    unsigned long nowMs = millis();
    bool identifying = (state.binding.identifyUntilMs != 0) &&
                       ((long)(state.binding.identifyUntilMs - nowMs) > 0);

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

    bool saveBlinking = (state.screen.saveBlinkStartMs != 0) &&
                        ((long)(nowMs - state.screen.saveBlinkStartMs) >= 0) &&
                        ((nowMs - state.screen.saveBlinkStartMs) < 660UL);

    display_.setCursor(0, 24);
    if (saveBlinking) {
        display_.print(F(">> SAVED TO FLASH <<"));
    } else if (identifying) {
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

void OledDisplay::renderEyeFrame(const RobotState &state) {
    unsigned long nowMs = millis();

    int eyeW  = constrain((int)state.screen.eyeWidth, 12, 48);
    int eyeH  = constrain((int)state.screen.eyeHeight, 12, 52);
    int eyeR  = constrain((int)state.screen.eyeRadius, 0, 20);
    int eyeSp = constrain((int)state.screen.eyeSpacing, 4, 44);

    // 1. Attitude-Responsive Gaze Tracking (joystick + live MPU6050 physical tilt!)
    float imuPitchNorm = state.imu.connected ? constrain(state.imu.pitchDeg / 22.0f, -0.75f, 0.75f) : 0.0f;
    float imuRollNorm  = state.imu.connected ? constrain(state.imu.rollDeg  / 22.0f, -0.75f, 0.75f) : 0.0f;

    // Pitch UP (>0) -> eyes shift UP (-Y); Pitch DOWN (<0) -> eyes shift DOWN (+Y)
    float targetLookY = -constrain(state.input.smoothPitch + imuPitchNorm * 0.65f, -1.0f, 1.0f) * 14.0f;
    // Horizontal gaze follows Roll + Turn + Strafe + real physical Roll smoothly.
    // Front-facing OLED perspective: Robot's LEFT is screen +X (viewer's right),
    // so negate horizCmd so turning/strafing LEFT makes the robot look to its own LEFT!
    float horizCmd = constrain(
        state.input.smoothRoll * 0.65f +
        state.input.smoothTurn * 0.55f +
        state.input.smoothStrafe * 0.55f +
        imuRollNorm * 0.55f,
        -1.0f, 1.0f
    );
    float targetLookX = -horizCmd * 15.0f;
    float targetRollTilt = constrain(state.input.smoothRoll + imuRollNorm * 0.65f, -1.0f, 1.0f) * 5.0f;

    lookX_    += (targetLookX - lookX_) * 0.28f;
    lookY_    += (targetLookY - lookY_) * 0.28f;
    rollTilt_ += (targetRollTilt - rollTilt_) * 0.28f;

    // 2. Active Emotion: MODE_SLEEP / disarming forces SLEEP eyes automatically;
    //    getting pushed flashes ANGRY eyes briefly; returning to STAND wakes back to Normal!
    int activeMood = constrain((int)state.screen.eyeMood, 0, 3);
    if (state.currentMode == MODE_SLEEP || state.disarmingPending) {
        activeMood = EYE_MOOD_SLEEP;
    } else if (state.imu.pushFlashUntilMs != 0 && (long)(state.imu.pushFlashUntilMs - nowMs) > 0) {
        activeMood = EYE_MOOD_ANGRY;
    }

    bool isSleepy = (activeMood == EYE_MOOD_SLEEP);
    float targetOpen = isSleepy ? 0.16f : 1.0f;
    sleepOpen_ += (targetOpen - sleepOpen_) * 0.20f;

    // 3. Natural Randomized Blinking (every 2.4s .. 5.2s, with occasional double-blink!)
    float blinkFactor = 1.0f;
    if (!isSleepy) {
        if (!blinking_ && (long)(nowMs - nextBlinkMs_) >= 0) {
            blinking_ = true;
            blinkStartMs_ = nowMs;
        }
        if (blinking_) {
            unsigned long elapsed = nowMs - blinkStartMs_;
            constexpr unsigned long BLINK_CLOSE_MS = 75;
            constexpr unsigned long BLINK_HOLD_MS  = 25;
            constexpr unsigned long BLINK_OPEN_MS  = 75;
            constexpr unsigned long BLINK_TOTAL_MS = BLINK_CLOSE_MS + BLINK_HOLD_MS + BLINK_OPEN_MS;

            if (elapsed < BLINK_CLOSE_MS) {
                blinkFactor = 1.0f - (float)elapsed / (float)BLINK_CLOSE_MS;
            } else if (elapsed < BLINK_CLOSE_MS + BLINK_HOLD_MS) {
                blinkFactor = 0.0f;
            } else if (elapsed < BLINK_TOTAL_MS) {
                blinkFactor = (float)(elapsed - BLINK_CLOSE_MS - BLINK_HOLD_MS) / (float)BLINK_OPEN_MS;
            } else {
                blinking_ = false;
                blinkFactor = 1.0f;
                if (doubleBlinkPending_) {
                    doubleBlinkPending_ = false;
                    nextBlinkMs_ = nowMs + 130;
                } else {
                    uint32_t rnd = esp_random();
                    doubleBlinkPending_ = ((rnd % 5) == 0); // 20% cute double-blink!
                    nextBlinkMs_ = nowMs + 2400 + (rnd % 2800);
                }
            }
        }
    } else {
        blinking_ = false;
    }

    // 4. Compute exact eye bounding boxes & clamp cleanly inside 128x64
    int curH = max(4, (int)roundf(eyeH * sleepOpen_ * blinkFactor));
    int effR = min(eyeR, min(eyeW / 2, curH / 2));

    int totalW = 2 * eyeW + eyeSp;
    int maxShiftX = max(0, (SCREEN_WIDTH - totalW) / 2 - 2);
    int maxShiftY = max(0, (SCREEN_HEIGHT - eyeH) / 2 - 2);

    int gx = constrain((int)roundf(lookX_), -maxShiftX, maxShiftX);
    int gy = constrain((int)roundf(lookY_), -maxShiftY, maxShiftY);

    int cx = SCREEN_WIDTH / 2 + gx;
    int cy = SCREEN_HEIGHT / 2 + gy;

    int leftX  = constrain(cx - eyeSp / 2 - eyeW, 1, SCREEN_WIDTH - eyeW - 1);
    int rightX = constrain(cx + (eyeSp + 1) / 2,  1, SCREEN_WIDTH - eyeW - 1);

    int tiltPx = (int)roundf(rollTilt_);
    int leftY  = constrain(cy - curH / 2 - tiltPx, 1, SCREEN_HEIGHT - curH - 1);
    int rightY = constrain(cy - curH / 2 + tiltPx, 1, SCREEN_HEIGHT - curH - 1);

    display_.clearDisplay();
    display_.fillRoundRect(leftX,  leftY,  eyeW, curH, effR, SSD1306_WHITE);
    display_.fillRoundRect(rightX, rightY, eyeW, curH, effR, SSD1306_WHITE);

    // 5. Emotion Lid / Brow Masks (only when eyes are open enough to read cleanly!)
    if (curH >= 12) {
        if (activeMood == EYE_MOOD_HAPPY) {
            // WALL-E EVE joyful crescent smile eyes: carve curved cheek arc from bottom!
            int arcR = max(eyeW / 2 + 2, (int)(eyeW * 0.65f));
            int lCx = leftX + eyeW / 2;
            int rCx = rightX + eyeW / 2;
            int cutOff = (int)(curH * 0.46f);
            display_.fillCircle(lCx, leftY + cutOff + arcR, arcR, SSD1306_BLACK);
            display_.fillCircle(rCx, rightY + cutOff + arcR, arcR, SSD1306_BLACK);
            display_.fillRect(leftX - 1,  leftY + cutOff + arcR,  eyeW + 2, curH, SSD1306_BLACK);
            display_.fillRect(rightX - 1, rightY + cutOff + arcR, eyeW + 2, curH, SSD1306_BLACK);
        } else if (activeMood == EYE_MOOD_ANGRY) {
            // Fierce inward-slanted V-brow triangles across the top inner corners!
            int browDrop = max(6, (int)(curH * 0.44f));
            // Left eye: slants down toward right (inner) edge
            display_.fillTriangle(
                leftX - 1, leftY - 1,
                leftX + eyeW + 1, leftY - 1,
                leftX + eyeW + 1, leftY + browDrop,
                SSD1306_BLACK
            );
            // Right eye: slants down toward left (inner) edge
            display_.fillTriangle(
                rightX - 1, rightY - 1,
                rightX + eyeW + 1, rightY - 1,
                rightX - 1, rightY + browDrop,
                SSD1306_BLACK
            );
        }
    }

    // 6. Optional WALL-E EVE Scanlines (crisp horizontal CRT/LED scanline stripes!)
    if (state.screen.scanlines) {
        for (int sy = 0; sy < SCREEN_HEIGHT; sy += 3) {
            display_.drawFastHLine(0, sy, SCREEN_WIDTH, SSD1306_BLACK);
        }
    }
}

void OledDisplay::renderActivePage(const RobotState &state) {
    unsigned long nowMs = millis();
    bool identifying = (state.binding.identifyUntilMs != 0) &&
                       ((long)(state.binding.identifyUntilMs - nowMs) > 0);

    bool saveBlinking = false;
    bool saveInvertOn = false;
    if (state.screen.saveBlinkStartMs != 0) {
        unsigned long elapsed = nowMs - state.screen.saveBlinkStartMs;
        if (elapsed < 660UL) {
            saveBlinking = true;
            // Exact 3 crisp blinks: 3x (110ms inverted + 110ms normal) = 660ms
            saveInvertOn = (((elapsed / 110UL) % 2UL) == 0UL);
        } else {
            state.screen.saveBlinkStartMs = 0;
        }
    }

    display_.setRotation(state.screen.flip ? 2 : 0);
    if (saveBlinking) {
        display_.invertDisplay(saveInvertOn);
    } else if (identifying) {
        display_.invertDisplay(((nowMs / 150) % 2) == 0);
    } else {
        display_.invertDisplay(false);
    }

    if (state.screen.page == OLED_PAGE_EYE) {
        renderEyeFrame(state);
    } else {
        renderTelemetryFrame(state);
    }
}

void OledDisplay::taskEntry(void *param) {
    static_cast<OledDisplay *>(param)->taskLoop();
}

void OledDisplay::taskLoop() {
    unsigned long lastOledMs = 0;
    for (;;) {
        if (state_ && !state_->telemetry.isOTAUpdating) {
            // 1. Poll MPU6050 on Wire1 at ~100 Hz right here on Core 0 (zero cross-core I2C contention!)
            if (imu_ && imu_->isConnected()) {
                imu_->poll(*state_);
            }

            // 2. Render & flush OLED at 25 FPS (Eye page or active Save Blink) or ~6.6 Hz (Status page)
            unsigned long nowMs = millis();
            bool isEye = (state_->screen.page == OLED_PAGE_EYE);
            bool saveBlinking = (state_->screen.saveBlinkStartMs != 0) &&
                                ((nowMs - state_->screen.saveBlinkStartMs) < 700UL);
            unsigned long oledPeriodMs = (isEye || saveBlinking) ? 40 : 150;

            if (connected_ && (nowMs - lastOledMs >= oledPeriodMs)) {
                lastOledMs = nowMs;
                if (WiFi.status() == WL_CONNECTED) {
                    state_->telemetry.activeIpStr = WiFi.localIP().toString();
                }

                if (SHARED_I2C_BUS) {
                    if (!frameReady_ && bufferMutex_ &&
                        xSemaphoreTake(bufferMutex_, pdMS_TO_TICKS(20)) == pdTRUE) {
                        renderActivePage(*state_);
                        frameReady_ = true;
                        xSemaphoreGive(bufferMutex_);
                    }
                } else {
                    renderActivePage(*state_);
                    display_.display();
                }
            }
        }
        vTaskDelay(pdMS_TO_TICKS(10));
    }
}

void OledDisplay::startTask(RobotState &state, ImuSensor *imu) {
    state_ = &state;
    imu_   = imu;
    // Pin Wire1 IMU + LCD task to Core 0 (Arduino loop() + PCA9685 run untouched on Core 1!)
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
