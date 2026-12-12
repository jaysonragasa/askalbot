#include "web_api.h"
#include "index_html.h"
#include <Wire.h>

WebApi::WebApi(RobotState &state, ServoDriver &servos, ConfigStorage &storage, uint16_t port)
    : state_(state), servos_(servos), storage_(storage), server_(port) {}

void WebApi::begin() {
    server_.on("/", HTTP_GET, [this]() { handleRoot(); });
    server_.on("/api/config", HTTP_GET, [this]() { handleGetConfig(); });

    server_.on("/api/ping", HTTP_GET, [this]() { handlePing(); });
    server_.on("/api/ping", HTTP_POST, [this]() { handlePing(); });

    server_.on("/api/disconnect", HTTP_GET, [this]() { handleDisconnect(); });
    server_.on("/api/disconnect", HTTP_POST, [this]() { handleDisconnect(); });

    server_.on("/api/bind", HTTP_POST, [this]() { handleBind(); });
    server_.on("/api/unbind", HTTP_POST, [this]() { handleUnbind(); });
    server_.on("/api/arm", HTTP_POST, [this]() { handleArm(); });
    server_.on("/api/identify", HTTP_POST, [this]() { handleIdentify(); });
    server_.on("/api/identify", HTTP_GET, [this]() { handleIdentify(); });

    server_.on("/api/mode", HTTP_POST, [this]() { handleMode(); });
    server_.on("/api/control", HTTP_POST, [this]() { handleControl(); });
    server_.on("/api/pose", HTTP_POST, [this]() { handlePose(); });
    server_.on("/api/linkage", HTTP_POST, [this]() { handleLinkage(); });
    server_.on("/api/screen", HTTP_POST, [this]() { handleScreen(); });
    server_.on("/api/imu", HTTP_GET, [this]() { handleImu(); });
    server_.on("/api/imu", HTTP_POST, [this]() { handleImu(); });
    server_.on("/api/i2c", HTTP_GET, [this]() { handleI2cScan(); });
    server_.on("/api/calib", HTTP_POST, [this]() { handleCalib(); });
    server_.on("/api/calib/save", HTTP_POST, [this]() { handleCalibSave(); });
    server_.on("/api/calib/reset", HTTP_POST, [this]() { handleCalibReset(); });

    server_.begin();
}

void WebApi::handleClient() {
    server_.handleClient();
}

void WebApi::checkWatchdog(unsigned long nowMs) {
    // Controller Heartbeat Dead-Man's Switch Watchdog:
    // Use signed delta so 1ms tick jitter (lastControllerHeartbeatMs > nowMs) never underflows!
    unsigned long currentMs = millis();
    (void)nowMs;
    if (state_.controllerConnected &&
        (long)(currentMs - state_.lastControllerHeartbeatMs) > (long)CONTROLLER_TIMEOUT_MS) {
        state_.controllerConnected = false;
        state_.triggerEmergencyStopToStand();
    }
}

bool WebApi::isAuthorizedController() {
    // If robot is not bound to any specific controller, allow control (e.g. Web UI)
    if (state_.binding.boundControllerId.length() == 0) {
        return true;
    }
    if (!server_.hasArg("ctrl")) {
        return false;
    }
    return server_.arg("ctrl") == state_.binding.boundControllerId;
}

void WebApi::sendUnauthorized() {
    String resp = "{\"ok\":false,\"error\":\"BOUND_TO_OTHER\",\"boundTo\":\"" +
                  state_.binding.boundControllerId + "\"}";
    server_.send(403, "application/json", resp);
}

void WebApi::handleRoot() {
    server_.send_P(200, "text/html", INDEX_HTML);
}

void WebApi::handleGetConfig() {
    if (isAuthorizedController()) {
        state_.touchHeartbeat();
    }

    String json = "{";
    json += "\"id\":\"" + String(state_.binding.robotId) + "\",";
    json += "\"name\":\"" + state_.binding.robotName + "\",";
    json += "\"armed\":" + String(state_.armed ? "true" : "false") + ",";
    json += "\"disarming\":" + String(state_.disarmingPending ? "true" : "false") + ",";
    json += "\"boundTo\":\"" + state_.binding.boundControllerId + "\",";
    json += "\"mode\":\"" + String(modeToString(state_.currentMode)) + "\",";
    json += "\"initX\":" + String(state_.pose.initX, 1) + ",";
    json += "\"initY\":" + String(state_.pose.initY, 1) + ",";
    json += "\"initZ\":" + String(state_.pose.initZ, 1) + ",";
    json += "\"servoSpeed\":" + String(state_.gait.servoSpeedDegPerSec, 0) + ",";
    json += "\"swingSpeed\":" + String(state_.gait.swingSpeedDegPerSec, 0) + ",";
    json += "\"swingDuty\":" + String(state_.gait.trotSwingDuty, 2) + ",";
    json += "\"swingTimeMs\":" + String(state_.gait.swingTimeMs, 0) + ",";
    json += "\"swingCurve\":" + String(state_.gait.swingCurve) + ",";
    json += "\"swingEasing\":" + String(state_.gait.swingCurve > 0 ? "true" : "false") + ",";
    json += "\"inputEase\":" + String(state_.gait.inputEase, 2) + ",";
    json += "\"stepHeight\":" + String(state_.gait.walkStepHeight, 0) + ",";
    json += "\"strideLength\":" + String(state_.gait.walkStrideLength, 0) + ",";
    json += "\"creepOverlap\":" + String(state_.gait.creepOverlapPct, 0) + ",";
    json += "\"creepCustom\":" + String(state_.gait.creepCustomPhases ? "true" : "false") + ",";
    json += "\"creepPhases\":[" +
            String(state_.gait.creepPhase[0], 2) + "," +
            String(state_.gait.creepPhase[1], 2) + "," +
            String(state_.gait.creepPhase[2], 2) + "," +
            String(state_.gait.creepPhase[3], 2) + "],";
    json += "\"linkage\":{";
    json += "\"coxa\":" + String(state_.linkage.coxa, 2) + ",";
    json += "\"femur\":" + String(state_.linkage.femur, 1) + ",";
    json += "\"tibia\":" + String(state_.linkage.tibia, 1) + ",";
    json += "\"horn\":" + String(state_.linkage.horn, 1) + ",";
    json += "\"rod\":" + String(state_.linkage.rod, 1) + ",";
    json += "\"cowbell\":" + String(state_.linkage.cowbell, 1) + ",";
    json += "\"s2x\":" + String(state_.linkage.s2x, 1) + ",";
    json += "\"s2y\":" + String(state_.linkage.s2y, 1) + ",";
    json += "\"bodyL\":" + String(state_.linkage.bodyLength, 1) + ",";
    json += "\"bodyW\":" + String(state_.linkage.bodyWidth, 1) + "},";
    json += "\"screen\":{";
    json += "\"page\":" + String((int)state_.screen.page) + ",";
    json += "\"flip\":" + String(state_.screen.flip ? "true" : "false") + ",";
    json += "\"scanlines\":" + String(state_.screen.scanlines ? "true" : "false") + ",";
    json += "\"mood\":" + String((int)state_.screen.eyeMood) + ",";
    json += "\"eyeW\":" + String((int)state_.screen.eyeWidth) + ",";
    json += "\"eyeH\":" + String((int)state_.screen.eyeHeight) + ",";
    json += "\"eyeR\":" + String((int)state_.screen.eyeRadius) + ",";
    json += "\"eyeSp\":" + String((int)state_.screen.eyeSpacing) + "},";
    json += "\"imu\":{";
    json += "\"ok\":" + String(state_.imu.connected ? "true" : "false") + ",";
    json += "\"pitch\":" + String((float)state_.imu.pitchDeg, 1) + ",";
    json += "\"roll\":" + String((float)state_.imu.rollDeg, 1) + ",";
    json += "\"pRate\":" + String((float)state_.imu.pitchRateDps, 1) + ",";
    json += "\"rRate\":" + String((float)state_.imu.rollRateDps, 1) + ",";
    json += "\"bal\":" + String(state_.imu.balanceEnabled ? "true" : "false") + ",";
    json += "\"push\":" + String(state_.imu.pushRecoveryEnabled ? "true" : "false") + ",";
    json += "\"gain\":" + String((float)state_.imu.balanceGain, 2) + ",";
    json += "\"damp\":" + String((float)state_.imu.balanceDamp, 2) + ",";
    json += "\"pThresh\":" + String((float)state_.imu.pushThreshDeg, 1) + ",";
    json += "\"rot\":" + String((int)state_.imu.mountRot) + ",";
    json += "\"flip\":" + String(state_.imu.mountFlip ? "true" : "false") + ",";
    json += "\"tipped\":" + String(state_.imu.tippedOver ? "true" : "false") + "},";
    json += "\"legs\":[";
    for (int i = 0; i < NUM_LEGS; i++) {
        if (i > 0) json += ",";
        json += "[";
        for (int j = 0; j < NUM_JOINTS; j++) {
            if (j > 0) json += ",";
            const ServoConfig &sc = state_.getServoConfig(i, j);
            json += "{\"pin\":" + String(sc.pin) +
                    ",\"minUs\":" + String(sc.minUs) +
                    ",\"maxUs\":" + String(sc.maxUs) +
                    ",\"offset\":" + String(sc.offset, 1) +
                    ",\"angle\":" + String(state_.calibAngle[i][j], 0) +
                    ",\"invert\":" + String(sc.invert ? "true" : "false") + "}";
        }
        json += "]";
    }
    json += "]}";
    server_.send(200, "application/json", json);
}

void WebApi::handlePing() {
    if (isAuthorizedController()) {
        state_.touchHeartbeat();
    }
    unsigned long nowMs = millis();
    bool pushed = (state_.imu.pushFlashUntilMs != 0 && (long)(state_.imu.pushFlashUntilMs - nowMs) > 0);
    String json = "{\"ok\":true,\"id\":\"" + String(state_.binding.robotId) +
                  "\",\"mode\":\"" + String(modeToString(state_.currentMode)) +
                  "\",\"armed\":" + String(state_.armed ? "true" : "false") +
                  ",\"disarming\":" + String(state_.disarmingPending ? "true" : "false") +
                  ",\"boundTo\":\"" + state_.binding.boundControllerId +
                  "\",\"hz\":" + String(state_.telemetry.loopHz, 0) +
                  ",\"imuOk\":" + String(state_.imu.connected ? "true" : "false") +
                  ",\"imuP\":" + String((float)state_.imu.pitchDeg, 1) +
                  ",\"imuR\":" + String((float)state_.imu.rollDeg, 1) +
                  ",\"imuBal\":" + String(state_.imu.balanceEnabled ? "true" : "false") +
                  ",\"imuPush\":" + String(state_.imu.pushRecoveryEnabled ? "true" : "false") +
                  ",\"imuPushed\":" + String(pushed ? "true" : "false") +
                  ",\"imuTip\":" + String(state_.imu.tippedOver ? "true" : "false") + "}";
    server_.send(200, "application/json", json);
}

void WebApi::handleDisconnect() {
    if (!isAuthorizedController()) {
        sendUnauthorized();
        return;
    }
    state_.controllerConnected = false;
    // Release binding cleanly on controller exit and soft-disarm if armed
    if (server_.hasArg("unbind") && server_.arg("unbind").toInt() != 0) {
        state_.binding.boundControllerId = "";
    }
    if (state_.armed) {
        state_.beginSoftDisarm(millis());
    } else {
        state_.triggerEmergencyStopToStand();
    }
    server_.send(200, "application/json",
                 "{\"ok\":true,\"mode\":\"" + String(modeToString(state_.currentMode)) + "\"}");
}

void WebApi::handleBind() {
    String ctrl = server_.hasArg("ctrl") ? server_.arg("ctrl") : "";
    ctrl.trim();
    if (ctrl.length() == 0) {
        server_.send(400, "application/json", "{\"ok\":false,\"error\":\"MISSING_CTRL\"}");
        return;
    }
    bool force = server_.hasArg("force") && (server_.arg("force").toInt() != 0);
    bool isFree = (state_.binding.boundControllerId.length() == 0);
    bool isOwner = (state_.binding.boundControllerId == ctrl);
    bool canSteal = force && (!state_.armed || !state_.controllerConnected);

    if (isFree || isOwner || canSteal) {
        state_.binding.boundControllerId = ctrl;
        state_.binding.selectedActive = true;
        state_.binding.groupActive = false;
        storage_.saveBinding(state_);
        state_.touchHeartbeat();
        String resp = "{\"ok\":true,\"id\":\"" + String(state_.binding.robotId) +
                      "\",\"name\":\"" + state_.binding.robotName +
                      "\",\"boundTo\":\"" + state_.binding.boundControllerId +
                      "\",\"armed\":" + String(state_.armed ? "true" : "false") +
                      ",\"mode\":\"" + String(modeToString(state_.currentMode)) + "\"}";
        server_.send(200, "application/json", resp);
    } else {
        String resp = "{\"ok\":false,\"error\":\"BOUND_TO_OTHER\",\"boundTo\":\"" +
                      state_.binding.boundControllerId + "\"}";
        server_.send(409, "application/json", resp);
    }
}

void WebApi::handleUnbind() {
    String ctrl = server_.hasArg("ctrl") ? server_.arg("ctrl") : "";
    bool force = server_.hasArg("force") && (server_.arg("force").toInt() != 0);
    bool isOwner = (state_.binding.boundControllerId.length() == 0 ||
                    state_.binding.boundControllerId == ctrl);

    if (isOwner || (force && !state_.armed)) {
        state_.binding.boundControllerId = "";
        state_.binding.selectedActive = false;
        state_.binding.groupActive = false;
        storage_.saveBinding(state_);
        state_.controllerConnected = false;
        if (state_.armed) {
            state_.beginSoftDisarm(millis());
        }
        server_.send(200, "application/json", "{\"ok\":true,\"boundTo\":\"\"}");
    } else {
        sendUnauthorized();
    }
}

void WebApi::handleArm() {
    if (!isAuthorizedController()) {
        sendUnauthorized();
        return;
    }
    state_.touchHeartbeat();

    bool wantArm = server_.hasArg("armed") ? (server_.arg("armed").toInt() != 0) : !state_.armed;
    bool forceCut = server_.hasArg("force") && (server_.arg("force").toInt() != 0);

    if (wantArm) {
        // Option 2: Energize servos directly at SLEEP posture and wait for R2: STAND
        if (!state_.armed || state_.disarmingPending) {
            state_.armIntoSleep();
        }
    } else {
        if (forceCut) {
            servos_.disableAll(state_);
        } else {
            state_.beginSoftDisarm(millis());
        }
    }

    String resp = "{\"ok\":true,\"armed\":" + String(state_.armed ? "true" : "false") +
                  ",\"disarming\":" + String(state_.disarmingPending ? "true" : "false") +
                  ",\"mode\":\"" + String(modeToString(state_.currentMode)) + "\"}";
    server_.send(200, "application/json", resp);
}

void WebApi::handleIdentify() {
    // Blink OLED inverted for 2.5 seconds (allowed even while unbound/disarmed!)
    state_.binding.identifyUntilMs = millis() + 2500;
    String resp = "{\"ok\":true,\"id\":\"" + String(state_.binding.robotId) + "\"}";
    server_.send(200, "application/json", resp);
}

void WebApi::handleMode() {
    if (!isAuthorizedController()) {
        sendUnauthorized();
        return;
    }
    state_.touchHeartbeat();

    if (server_.hasArg("mode")) {
        String m = server_.arg("mode");
        m.toUpperCase();

        if (m == "DISARMED") {
            state_.beginSoftDisarm(millis());
        } else if (!state_.armed) {
            // Safety lock: ignore STAND/WALK/TROT/SLEEP while DISARMED!
            // (Allow CALIB only if user explicitly opens calibration — or require ARM first)
            if (m == "CALIB") {
                state_.armIntoSleep();
                state_.currentMode = MODE_CALIB;
                if (server_.hasArg("reset90") && server_.arg("reset90").toInt() == 1) {
                    for (int i = 0; i < NUM_LEGS; i++) {
                        for (int j = 0; j < NUM_JOINTS; j++) {
                            state_.calibAngle[i][j] = 90.0f;
                            state_.calibIgnoreOffset[i][j] = false;
                            state_.servoRuntime[i][j].targetAngle = 90.0f;
                        }
                    }
                }
                state_.forceServoRefresh = true;
            }
        } else {
            state_.disarmingPending = false;
            if (m == "STAND") {
                state_.currentMode = MODE_STAND;
                if (state_.screen.eyeMood == EYE_MOOD_SLEEP) {
                    state_.screen.eyeMood = EYE_MOOD_NORMAL;
                }
            } else if (m == "WALK") {
                state_.currentMode = MODE_WALK;
                state_.lastActiveGait = MODE_WALK;
                if (state_.screen.eyeMood == EYE_MOOD_SLEEP) {
                    state_.screen.eyeMood = EYE_MOOD_NORMAL;
                }
            } else if (m == "TROT") {
                state_.currentMode = MODE_TROT;
                state_.lastActiveGait = MODE_TROT;
                if (state_.screen.eyeMood == EYE_MOOD_SLEEP) {
                    state_.screen.eyeMood = EYE_MOOD_NORMAL;
                }
            } else if (m == "SLEEP") {
                state_.currentMode = MODE_SLEEP;
                state_.screen.eyeMood = EYE_MOOD_SLEEP;
            } else if (m == "CALIB") {
                state_.currentMode = MODE_CALIB;
                if (server_.hasArg("reset90") && server_.arg("reset90").toInt() == 1) {
                    for (int i = 0; i < NUM_LEGS; i++) {
                        for (int j = 0; j < NUM_JOINTS; j++) {
                            state_.calibAngle[i][j] = 90.0f;
                            state_.calibIgnoreOffset[i][j] = false;
                            state_.servoRuntime[i][j].targetAngle = 90.0f;
                        }
                    }
                }
                state_.forceServoRefresh = true;
            }
        }
    }
    String resp = "{\"mode\":\"" + String(modeToString(state_.currentMode)) +
                  "\",\"armed\":" + String(state_.armed ? "true" : "false") + "}";
    server_.send(200, "application/json", resp);
}

void WebApi::handleControl() {
    if (!isAuthorizedController()) {
        sendUnauthorized();
        return;
    }
    state_.touchHeartbeat();
    if (!state_.armed || state_.disarmingPending) {
        state_.zeroMotionInputs();
        server_.send(200, "application/json", "{\"ok\":true,\"armed\":false}");
        return;
    }
    if (server_.hasArg("fwd"))    state_.input.joyFwd      = constrain(server_.arg("fwd").toFloat(), -1.0f, 1.0f);
    if (server_.hasArg("turn"))   state_.input.joyTurn     = constrain(server_.arg("turn").toFloat(), -1.0f, 1.0f);
    if (server_.hasArg("strafe")) state_.input.joyStrafe   = constrain(server_.arg("strafe").toFloat(), -1.0f, 1.0f);
    if (server_.hasArg("pitch"))  state_.input.joyPitch    = constrain(server_.arg("pitch").toFloat(), -1.0f, 1.0f);
    if (server_.hasArg("roll"))   state_.input.joyRoll     = constrain(server_.arg("roll").toFloat(), -1.0f, 1.0f);
    if (server_.hasArg("step"))   state_.input.stepInPlace = (server_.arg("step").toInt() != 0);
    server_.send(200, "application/json", "{\"ok\":true,\"armed\":true}");
}

void WebApi::handlePose() {
    if (!isAuthorizedController()) {
        sendUnauthorized();
        return;
    }
    state_.touchHeartbeat();
    if (server_.hasArg("x"))          state_.pose.initX = constrain(server_.arg("x").toFloat(), -50.0f, 50.0f);
    if (server_.hasArg("y"))          state_.pose.initY = constrain(server_.arg("y").toFloat(), 5.0f, 55.0f);
    if (server_.hasArg("z"))          state_.pose.initZ = constrain(server_.arg("z").toFloat(), -135.0f, -45.0f);
    if (server_.hasArg("speed"))      state_.gait.servoSpeedDegPerSec = constrain(server_.arg("speed").toFloat(), 40.0f, 800.0f);
    if (server_.hasArg("swingSpeed")) state_.gait.swingSpeedDegPerSec = constrain(server_.arg("swingSpeed").toFloat(), 60.0f, 800.0f);
    if (server_.hasArg("swingDuty"))  state_.gait.trotSwingDuty = constrain(server_.arg("swingDuty").toFloat(), 0.20f, 0.50f);
    if (server_.hasArg("swingTimeMs")) state_.gait.swingTimeMs = constrain(server_.arg("swingTimeMs").toFloat(), 80.0f, 450.0f);
    if (server_.hasArg("swingCurve")) state_.gait.swingCurve = constrain(server_.arg("swingCurve").toInt(), 0, 4);
    else if (server_.hasArg("swingEasing")) state_.gait.swingCurve = (server_.arg("swingEasing").toInt() != 0) ? 1 : 0;
    if (server_.hasArg("inputEase"))  state_.gait.inputEase = constrain(server_.arg("inputEase").toFloat(), 0.0f, 1.0f);
    if (server_.hasArg("stepH"))      state_.gait.walkStepHeight = constrain(server_.arg("stepH").toFloat(), 5.0f, 35.0f);
    if (server_.hasArg("stride"))     state_.gait.walkStrideLength = constrain(server_.arg("stride").toFloat(), 5.0f, 100.0f);
    if (server_.hasArg("creepOv"))    state_.gait.creepOverlapPct = constrain(server_.arg("creepOv").toFloat(), 0.0f, 100.0f);
    if (server_.hasArg("creepCust"))  state_.gait.creepCustomPhases = (server_.arg("creepCust").toInt() != 0);
    if (server_.hasArg("cp0"))        state_.gait.creepPhase[0] = constrain(server_.arg("cp0").toFloat(), 0.0f, 0.99f);
    if (server_.hasArg("cp1"))        state_.gait.creepPhase[1] = constrain(server_.arg("cp1").toFloat(), 0.0f, 0.99f);
    if (server_.hasArg("cp2"))        state_.gait.creepPhase[2] = constrain(server_.arg("cp2").toFloat(), 0.0f, 0.99f);
    if (server_.hasArg("cp3"))        state_.gait.creepPhase[3] = constrain(server_.arg("cp3").toFloat(), 0.0f, 0.99f);

    // Only auto-switch to STAND for live pose preview if the robot is ARMED
    if (state_.armed && !state_.disarmingPending &&
        (state_.currentMode == MODE_SLEEP || state_.currentMode == MODE_CALIB)) {
        state_.currentMode = MODE_STAND;
    }

    if (server_.hasArg("save") && server_.arg("save").toInt() == 1) {
        storage_.savePose(state_);
    } else {
        storage_.markPoseDirty(millis());
    }
    server_.send(200, "application/json", "{\"ok\":true}");
}

void WebApi::handleLinkage() {
    if (!isAuthorizedController()) {
        sendUnauthorized();
        return;
    }
    state_.touchHeartbeat();
    if (server_.hasArg("coxa"))    state_.linkage.coxa    = constrain(server_.arg("coxa").toFloat(), 10.0f, 50.0f);
    if (server_.hasArg("femur"))   state_.linkage.femur   = constrain(server_.arg("femur").toFloat(), 40.0f, 140.0f);
    if (server_.hasArg("tibia"))   state_.linkage.tibia   = constrain(server_.arg("tibia").toFloat(), 40.0f, 150.0f);
    if (server_.hasArg("horn"))    state_.linkage.horn    = constrain(server_.arg("horn").toFloat(), 10.0f, 50.0f);
    if (server_.hasArg("rod"))     state_.linkage.rod     = constrain(server_.arg("rod").toFloat(), 40.0f, 160.0f);
    if (server_.hasArg("cowbell")) state_.linkage.cowbell = constrain(server_.arg("cowbell").toFloat(), 15.0f, 80.0f);
    if (server_.hasArg("s2x"))     state_.linkage.s2x        = constrain(server_.arg("s2x").toFloat(), -50.0f, 50.0f);
    if (server_.hasArg("s2y"))     state_.linkage.s2y        = constrain(server_.arg("s2y").toFloat(), -50.0f, 50.0f);
    if (server_.hasArg("bodyL"))   state_.linkage.bodyLength = constrain(server_.arg("bodyL").toFloat(), 80.0f, 400.0f);
    if (server_.hasArg("bodyW"))   state_.linkage.bodyWidth  = constrain(server_.arg("bodyW").toFloat(), 50.0f, 280.0f);

    state_.forceServoRefresh = true;
    if (server_.hasArg("save") && server_.arg("save").toInt() == 1) {
        storage_.savePose(state_);
    } else {
        storage_.markPoseDirty(millis());
    }
    server_.send(200, "application/json", "{\"ok\":true}");
}

void WebApi::handleScreen() {
    if (!isAuthorizedController()) {
        sendUnauthorized();
        return;
    }
    state_.touchHeartbeat();
    if (server_.hasArg("page"))      state_.screen.page       = constrain(server_.arg("page").toInt(), 0, 1);
    if (server_.hasArg("flip"))      state_.screen.flip       = (server_.arg("flip").toInt() != 0);
    if (server_.hasArg("scanlines")) state_.screen.scanlines  = (server_.arg("scanlines").toInt() != 0);
    if (server_.hasArg("mood"))      state_.screen.eyeMood    = constrain(server_.arg("mood").toInt(), 0, 3);
    if (server_.hasArg("eyeW"))      state_.screen.eyeWidth   = constrain(server_.arg("eyeW").toInt(), 12, 48);
    if (server_.hasArg("eyeH"))      state_.screen.eyeHeight  = constrain(server_.arg("eyeH").toInt(), 12, 52);
    if (server_.hasArg("eyeR"))      state_.screen.eyeRadius  = constrain(server_.arg("eyeR").toInt(), 0, 20);
    if (server_.hasArg("eyeSp"))     state_.screen.eyeSpacing = constrain(server_.arg("eyeSp").toInt(), 4, 44);

    if (server_.hasArg("save") && server_.arg("save").toInt() == 1) {
        storage_.savePose(state_);
    } else {
        storage_.markPoseDirty(millis());
    }
    server_.send(200, "application/json", "{\"ok\":true}");
}

void WebApi::handleImu() {
    if (server_.method() == HTTP_POST) {
        if (!isAuthorizedController()) {
            sendUnauthorized();
            return;
        }
        state_.touchHeartbeat();

        bool changed = false;
        if (server_.hasArg("bal"))     { state_.imu.balanceEnabled      = (server_.arg("bal").toInt() != 0); changed = true; }
        if (server_.hasArg("push"))    { state_.imu.pushRecoveryEnabled = (server_.arg("push").toInt() != 0); changed = true; }
        if (server_.hasArg("gain"))    { state_.imu.balanceGain         = constrain(server_.arg("gain").toFloat(), 0.2f, 3.0f); changed = true; }
        if (server_.hasArg("damp"))    { state_.imu.balanceDamp         = constrain(server_.arg("damp").toFloat(), 0.0f, 0.30f); changed = true; }
        if (server_.hasArg("pThresh")) { state_.imu.pushThreshDeg       = constrain(server_.arg("pThresh").toFloat(), 5.0f, 20.0f); changed = true; }
        if (server_.hasArg("rot"))     { state_.imu.mountRot            = constrain(server_.arg("rot").toInt(), 0, 3); changed = true; }
        if (server_.hasArg("flip"))    { state_.imu.mountFlip           = (server_.arg("flip").toInt() != 0); changed = true; }
        if (server_.hasArg("calib") && server_.arg("calib").toInt() != 0) {
            state_.imu.pitchOffsetDeg = state_.imu.rawPitchDeg;
            state_.imu.rollOffsetDeg  = state_.imu.rawRollDeg;
            state_.imu.balPitchDeg    = 0.0f;
            state_.imu.balRollDeg     = 0.0f;
            state_.imu.calibRequested = true;
            changed = true;
        }
        if (server_.hasArg("autotune") && server_.arg("autotune").toInt() != 0) {
            if (state_.imu.connected && state_.armed && state_.currentMode == MODE_STAND) {
                state_.imu.balanceEnabled  = true;
                state_.imu.balPitchDeg     = 0.0f;
                state_.imu.balRollDeg      = 0.0f;
                state_.imu.autoTuneStartMs = millis();
                state_.imu.autoTuneStage   = 1;
            }
        }

        if (server_.hasArg("save") && server_.arg("save").toInt() == 1) {
            storage_.savePose(state_);
        } else if (changed) {
            storage_.markPoseDirty(millis());
        }
    }

    unsigned long nowMs = millis();
    bool pushed = (state_.imu.pushFlashUntilMs != 0 && (long)(state_.imu.pushFlashUntilMs - nowMs) > 0);
    String json = "{\"ok\":true,\"connected\":" + String(state_.imu.connected ? "true" : "false") +
                  ",\"addr\":" + String((int)state_.imu.i2cAddr) +
                  ",\"pitch\":" + String((float)state_.imu.pitchDeg, 1) +
                  ",\"roll\":" + String((float)state_.imu.rollDeg, 1) +
                  ",\"pRate\":" + String((float)state_.imu.pitchRateDps, 1) +
                  ",\"rRate\":" + String((float)state_.imu.rollRateDps, 1) +
                  ",\"linX\":" + String((float)state_.imu.linAccX, 2) +
                  ",\"linY\":" + String((float)state_.imu.linAccY, 2) +
                  ",\"bal\":" + String(state_.imu.balanceEnabled ? "true" : "false") +
                  ",\"push\":" + String(state_.imu.pushRecoveryEnabled ? "true" : "false") +
                  ",\"gain\":" + String((float)state_.imu.balanceGain, 2) +
                  ",\"damp\":" + String((float)state_.imu.balanceDamp, 2) +
                  ",\"pThresh\":" + String((float)state_.imu.pushThreshDeg, 1) +
                  ",\"rot\":" + String((int)state_.imu.mountRot) +
                  ",\"flip\":" + String(state_.imu.mountFlip ? "true" : "false") +
                  ",\"pushed\":" + String(pushed ? "true" : "false") +
                  ",\"tipped\":" + String(state_.imu.tippedOver ? "true" : "false") +
                  ",\"atStage\":" + String((int)state_.imu.autoTuneStage) + "}";
    server_.send(200, "application/json", json);
}

void WebApi::handleI2cScan() {
    auto scanBus = [](TwoWire &bus) -> String {
        String arr = "[";
        bool first = true;
        for (uint8_t a = 0x08; a <= 0x77; a++) {
            bus.beginTransmission(a);
            if (bus.endTransmission() == 0) {
                if (!first) arr += ",";
                first = false;
                char buf[8];
                snprintf(buf, sizeof(buf), "\"0x%02X\"", a);
                arr += buf;
            }
        }
        arr += "]";
        return arr;
    };

    // Scan Wire (Core 1 bus) only — never touch Wire1 from Core 1 while Core 0 owns OLED+IMU!
    String w0 = scanBus(Wire);
    String json = "{\"wire\":" + w0 +
                  ",\"oledConnected\":" + String(state_.telemetry.oledConnected ? "true" : "false") +
                  ",\"imuConnected\":" + String(state_.imu.connected ? "true" : "false") +
                  ",\"imuAddr\":" + String((int)state_.imu.i2cAddr) + "}";
    server_.send(200, "application/json", json);
}

void WebApi::handleCalib() {
    if (!isAuthorizedController()) {
        sendUnauthorized();
        return;
    }
    state_.touchHeartbeat();
    int legIdx = server_.arg("leg").toInt();
    int jIdx   = server_.arg("joint").toInt();
    if (legIdx >= 0 && legIdx < NUM_LEGS && jIdx >= 0 && jIdx < NUM_JOINTS) {
        // Energize for single-servo calibration if needed
        if (!state_.armed) {
            state_.armed = true;
            state_.disarmingPending = false;
        }
        state_.currentMode = MODE_CALIB;

        ServoConfig &sc = state_.getServoConfig(legIdx, jIdx);
        if (server_.hasArg("offset")) sc.offset = constrain(server_.arg("offset").toFloat(), -90.0f, 90.0f);
        if (server_.hasArg("minUs"))  sc.minUs  = constrain(server_.arg("minUs").toInt(), 350, 1500);
        if (server_.hasArg("maxUs"))  sc.maxUs  = constrain(server_.arg("maxUs").toInt(), 1500, 2700);
        if (server_.hasArg("invert")) sc.invert = (server_.arg("invert").toInt() != 0);
        if (server_.hasArg("angle"))  state_.calibAngle[legIdx][jIdx] = constrain(server_.arg("angle").toFloat(), 0.0f, 180.0f);
        if (server_.hasArg("raw"))    state_.calibIgnoreOffset[legIdx][jIdx] = (server_.arg("raw").toInt() != 0);

        state_.servoRuntime[legIdx][jIdx].targetAngle  = state_.calibAngle[legIdx][jIdx];
        state_.servoRuntime[legIdx][jIdx].currentAngle = state_.calibAngle[legIdx][jIdx];
        state_.forceServoRefresh = true;
        servos_.setAngle(state_, sc, state_.calibAngle[legIdx][jIdx], legIdx, jIdx,
                         !state_.calibIgnoreOffset[legIdx][jIdx]);

        storage_.markCalibDirty(millis());
    }
    server_.send(200, "application/json", "{\"ok\":true}");
}

void WebApi::handleCalibSave() {
    if (!isAuthorizedController()) {
        sendUnauthorized();
        return;
    }
    storage_.saveCalibration(state_);
    server_.send(200, "application/json", "{\"ok\":true}");
}

void WebApi::handleCalibReset() {
    if (!isAuthorizedController()) {
        sendUnauthorized();
        return;
    }
    storage_.clearAll();
    state_.forceServoRefresh = true;
    server_.send(200, "application/json", "{\"ok\":true}");
    delay(100);
    ESP.restart();
}
