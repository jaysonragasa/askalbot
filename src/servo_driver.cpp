#include "servo_driver.h"

ServoDriver::ServoDriver(TwoWire &bus, uint8_t i2cAddr)
    : wire_(bus), addr_(i2cAddr), pwm_(i2cAddr, bus) {}

bool ServoDriver::begin(RobotState &state) {
    wire_.beginTransmission(addr_);
    if (wire_.endTransmission() != 0) {
        state.telemetry.pcaConnected = false;
        return false;
    }

    state.telemetry.pcaConnected = true;
    pwm_.begin();
    pwm_.setPWMFreq(SERVO_FREQ);
    // Re-ensure I2C clock is 400kHz after pwm.begin()
    wire_.setClock(400000);

    // Keep ALL 16 channels completely silent (PWM OFF) on boot until explicitly ARMED!
    // Prevents any sudden stand-up or twitch on MG996R, MG90S, and smaller bots.
    disableAll(state);
    return true;
}

void ServoDriver::disableAll(RobotState &state) {
    if (state.telemetry.pcaConnected) {
        for (uint8_t ch = 0; ch < 16; ch++) {
            pwm_.setPWM(ch, 0, 0);
        }
    }
    for (int i = 0; i < NUM_LEGS; i++) {
        state.legInSwing[i] = false;
        for (int j = 0; j < NUM_JOINTS; j++) {
            state.servoRuntime[i][j].lastPulseUs = -1;
            state.servoRuntime[i][j].moving = false;
        }
    }
    state.armed = false;
    state.disarmingPending = false;
    state.currentMode = MODE_DISARMED;
    state.gaitCurrentlyWalking = false;
    state.telemetry.anyServoMoving = false;
    state.forceServoRefresh = true;
}

void ServoDriver::setAngle(RobotState &state, const ServoConfig &servo, float angle,
                           int legIndex, int jointIndex, bool applyOffset) {
    // Hard safety lock: never send PWM pulses while DISARMED
    if (!state.armed) {
        return;
    }

    // 1. Apply manual tuning offset around 90-deg ZERO (skipped when testing raw 0..180 Test Angle)
    float desiredAngle = applyOffset ? (angle + servo.offset) : angle;

    // 2. Invert direction if mounted mirrored (flips symmetrically around 90 deg)
    if (servo.invert) {
        desiredAngle = 180.0f - desiredAngle;
    }

    // 3. Convert angle into microsecond pulse width and strictly constrain to [minUs, maxUs]
    int pulseUs = (int)(desiredAngle * (servo.maxUs - servo.minUs) / 180.0f + servo.minUs);
    pulseUs = constrain(pulseUs, servo.minUs, servo.maxUs);

    // 4. Only write over I2C if the pulse width changed (or force refresh requested)
    if (!state.forceServoRefresh && state.servoRuntime[legIndex][jointIndex].lastPulseUs == pulseUs) {
        return;
    }

    // 5. Write-only setPWM() avoids readPrescale() I2C reads on every call
    if (state.telemetry.pcaConnected) {
        uint16_t offTick = (uint16_t)constrain((pulseUs * 4096L) / 20000L, 0L, 4095L);
        pwm_.setPWM(servo.pin, 0, offTick);
    }
    state.servoRuntime[legIndex][jointIndex].lastPulseUs = pulseUs;
}

void ServoDriver::stepWithSpeedLimit(RobotState &state, float dtSec, unsigned long nowMs) {
    // While DISARMED, keep all servos limp (PWM OFF)
    if (!state.armed || state.currentMode == MODE_DISARMED) {
        state.telemetry.anyServoMoving = false;
        return;
    }

    bool movingNow = false;

    for (int i = 0; i < NUM_LEGS; i++) {
        // Gentle 140 deg/s for SLEEP and stationary STAND/wake transitions,
        // fast swingSpeedDegPerSec when lifted in the air, servoSpeedDegPerSec on ground or during live dance!
        bool danceFootActive = state.legInSwing[i] ||
                               (fabsf(state.input.smoothFootX[i]) > 0.25f) ||
                               (fabsf(state.input.smoothFootY[i]) > 0.25f) ||
                               (fabsf(state.input.smoothYaw) > 0.3f);
        bool gentlePoseTransition =
            (state.currentMode == MODE_SLEEP) ||
            ((state.currentMode == MODE_STAND ||
              state.currentMode == MODE_TROT ||
              state.currentMode == MODE_WALK) &&
             !state.gaitCurrentlyWalking && !danceFootActive);

        float effectiveSpeed = gentlePoseTransition
                                   ? fminf(state.gait.servoSpeedDegPerSec, 140.0f)
                                   : (state.legInSwing[i] ? state.gait.swingSpeedDegPerSec
                                                          : state.gait.servoSpeedDegPerSec);
        float maxStepDeg = effectiveSpeed * dtSec;

        // Direct unthrottled air-snap for fast 9g servos when Arch >= 750 deg/s (zero software slew lag in air!)
        bool directAirSnap = (!gentlePoseTransition && state.legInSwing[i] && state.gait.swingSpeedDegPerSec >= 750.0f);

        // Coordinated per-leg slew limiting: scale all 3 joints proportionally so Femur and Tibia
        // arrive in lockstep instead of Tibia lagging behind and flattening the 4-bar foot arch!
        float maxLegDiff = 0.0f;
        for (int j = 0; j < NUM_JOINTS; j++) {
            float ad = fabsf(state.servoRuntime[i][j].targetAngle - state.servoRuntime[i][j].currentAngle);
            if (ad > maxLegDiff) maxLegDiff = ad;
        }
        float legScale = (!directAirSnap && maxLegDiff > maxStepDeg && maxLegDiff > 0.15f)
                             ? (maxStepDeg / maxLegDiff)
                             : 1.0f;

        for (int j = 0; j < NUM_JOINTS; j++) {
            ServoRuntime &sr = state.servoRuntime[i][j];
            float diff = sr.targetAngle - sr.currentAngle;

            if (fabsf(diff) <= 0.15f) {
                sr.currentAngle = sr.targetAngle;
                sr.moving = false;
            } else {
                if (legScale < 1.0f) {
                    sr.currentAngle += diff * legScale;
                } else {
                    sr.currentAngle = sr.targetAngle;
                }
                sr.moving = true;
                movingNow = true;
            }

            bool useOffset = !(state.currentMode == MODE_CALIB && state.calibIgnoreOffset[i][j]);
            setAngle(state, state.getServoConfig(i, j), sr.currentAngle, i, j, useOffset);
        }
    }

    state.forceServoRefresh = false;
    state.telemetry.anyServoMoving = movingNow;

    // Complete Soft-Disarm once all 12 servos have gently folded into SLEEP (or safety timeout)
    if (state.disarmingPending) {
        long elapsed = (long)(nowMs - state.disarmStartMs);
        if ((!movingNow && elapsed >= 250L) || elapsed >= (long)DISARM_FOLD_TIMEOUT_MS) {
            disableAll(state);
        }
    }
}
