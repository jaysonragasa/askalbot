#include "gait_engine.h"
#include "kinematics.h"

namespace {
// Even 4-Beat Diagonal-Wave CREEP Gait (FL=0, FR=1, RL=2, RR=3)
// Exact quarter-cycle 1-2-3-4 spacing: FR (0.00) -> RL (0.25) -> FL (0.50) -> RR (0.75)
// Every leg gets its own unmistakable beat at all speeds (never collapses into 2-beat TROT even at low AirT!)
constexpr float WALK_PHASE_OFFSET[NUM_LEGS] = {0.50f, 0.00f, 0.75f, 0.25f};

// 2-Beat Diagonal Trot Gait Phase Offsets (FL=0, FR=1, RL=2, RR=3)
// Diagonal Pair A: FL + RR (0.00) | Diagonal Pair B: FR + RL (0.50)
constexpr float TROT_PHASE_OFFSET[NUM_LEGS] = {0.00f, 0.50f, 0.50f, 0.00f};
} // namespace

void GaitEngine::evalSwingCurve(int curveIdx, float s, float &sHoriz, float &zArch) {
    float sinPi = fmaxf(0.0f, sinf(s * (float)M_PI));
    sHoriz = s;
    zArch  = sinPi;

    if (curveIdx == 1) {
        // Smoothstep X + full half-circle Z arch (smooth start/stop without squashing lift)
        sHoriz = s * s * (3.0f - 2.0f * s);
        zArch  = sinPi;
    } else if (curveIdx == 2) {
        // True Half-Circle / Semi-Ellipse (exact x=-cos(pi*s), z=sin(pi*s))
        sHoriz = 0.5f - 0.5f * cosf(s * (float)M_PI);
        zArch  = sinPi;
    } else if (curveIdx == 3) {
        // 9g Lead-Compensated Snap-Arch: shoots to 100% Z immediately (0..18%), holds high (18..62%),
        // then drops early (62..100%) to cancel physical 9g servo phase lag!
        if (s < 0.15f)      sHoriz = 0.0f;
        else if (s > 0.85f) sHoriz = 1.0f;
        else                sHoriz = (s - 0.15f) / 0.70f;

        if (s < 0.18f)      zArch = s / 0.18f;
        else if (s < 0.62f) zArch = 1.0f;
        else                zArch = fmaxf(0.0f, (1.0f - s) / 0.38f);
    } else if (curveIdx == 4) {
        // Cycloid X + Lift-First High-Clearance Arch (gives physical servos max peak time!)
        float twoPiS = 2.0f * (float)M_PI * s;
        sHoriz = s - sinf(twoPiS) / (2.0f * (float)M_PI);
        zArch  = sqrtf(sinPi);
    }
}

void GaitEngine::applyInputEasing(ControlInput &in, float inputEase) {
    float easeAlpha = 1.0f - constrain(inputEase, 0.0f, 1.0f) * 0.88f;
    // Crisp stop deceleration when locomotion stick returns to center so the dog never takes
    // an unwanted phantom half-step after you let go (while preserving smooth acceleration & tilt!).
    float stopAlpha = fmaxf(easeAlpha, 0.34f);
    float fwdAlpha    = (fabsf(in.joyFwd)    < 0.02f) ? stopAlpha : easeAlpha;
    float turnAlpha   = (fabsf(in.joyTurn)   < 0.02f) ? stopAlpha : easeAlpha;
    float strafeAlpha = (fabsf(in.joyStrafe) < 0.02f) ? stopAlpha : easeAlpha;

    in.smoothFwd    += (in.joyFwd     - in.smoothFwd)    * fwdAlpha;
    in.smoothTurn   += (in.joyTurn    - in.smoothTurn)   * turnAlpha;
    in.smoothStrafe += (in.joyStrafe  - in.smoothStrafe) * strafeAlpha;
    in.smoothPitch  += (in.joyPitch   - in.smoothPitch)  * easeAlpha;
    in.smoothRoll   += (in.joyRoll    - in.smoothRoll)   * easeAlpha;
    in.smoothShiftX += (in.bodyShiftX - in.smoothShiftX) * easeAlpha;
    in.smoothShiftY += (in.bodyShiftY - in.smoothShiftY) * easeAlpha;
    in.smoothShiftZ += (in.bodyShiftZ - in.smoothShiftZ) * easeAlpha;
    in.smoothYaw    += (in.bodyYawDeg - in.smoothYaw)    * easeAlpha;
    for (int i = 0; i < NUM_LEGS; i++) {
        in.smoothLift[i]  += (in.legLift[i] - in.smoothLift[i])  * easeAlpha;
        in.smoothFootX[i] += (in.footX[i]   - in.smoothFootX[i]) * easeAlpha;
        in.smoothFootY[i] += (in.footY[i]   - in.smoothFootY[i]) * easeAlpha;
        if (fabsf(in.smoothLift[i])  < 0.05f && fabsf(in.legLift[i]) < 0.05f) in.smoothLift[i]  = 0.0f;
        if (fabsf(in.smoothFootX[i]) < 0.05f && fabsf(in.footX[i])   < 0.05f) in.smoothFootX[i] = 0.0f;
        if (fabsf(in.smoothFootY[i]) < 0.05f && fabsf(in.footY[i])   < 0.05f) in.smoothFootY[i] = 0.0f;
    }

    if (fabsf(in.smoothFwd)    < 0.005f && fabsf(in.joyFwd)    < 0.005f) in.smoothFwd    = 0.0f;
    if (fabsf(in.smoothTurn)   < 0.005f && fabsf(in.joyTurn)   < 0.005f) in.smoothTurn   = 0.0f;
    if (fabsf(in.smoothStrafe) < 0.005f && fabsf(in.joyStrafe) < 0.005f) in.smoothStrafe = 0.0f;
    if (fabsf(in.smoothPitch)  < 0.005f && fabsf(in.joyPitch)  < 0.005f) in.smoothPitch  = 0.0f;
    if (fabsf(in.smoothRoll)   < 0.005f && fabsf(in.joyRoll)   < 0.005f) in.smoothRoll   = 0.0f;
    if (fabsf(in.smoothShiftX) < 0.05f  && fabsf(in.bodyShiftX) < 0.05f) in.smoothShiftX = 0.0f;
    if (fabsf(in.smoothShiftY) < 0.05f  && fabsf(in.bodyShiftY) < 0.05f) in.smoothShiftY = 0.0f;
    if (fabsf(in.smoothShiftZ) < 0.05f  && fabsf(in.bodyShiftZ) < 0.05f) in.smoothShiftZ = 0.0f;
    if (fabsf(in.smoothYaw)    < 0.05f  && fabsf(in.bodyYawDeg) < 0.05f) in.smoothYaw    = 0.0f;
}

void GaitEngine::update(RobotState &state, float dtSec) {
    // 0. Disarmed Mode (PWM OFF — legs stay completely limp/relaxed on boot & after disarm)
    if (!state.armed || state.currentMode == MODE_DISARMED) {
        state.gaitCurrentlyWalking = false;
        state.gaitBlend            = 0.0f;
        state.imu.balPitchDeg = 0.0f;
        state.imu.balRollDeg  = 0.0f;
        state.imu.pushShiftX  = 0.0f;
        state.imu.pushShiftY  = 0.0f;
        state.imu.recoveryUntilMs = 0;
        for (int i = 0; i < NUM_LEGS; i++) {
            state.legInSwing[i] = false;
            state.lastGaitX[i] = state.lastGaitY[i] = state.lastGaitZ[i] = 0.0f;
        }
        return;
    }

    // 1. Calibration Mode (Each servo follows its individual 0..180 deg test slider)
    if (state.currentMode == MODE_CALIB) {
        state.gaitCurrentlyWalking = false;
        state.gaitBlend            = 0.0f;
        state.imu.balPitchDeg = 0.0f;
        state.imu.balRollDeg  = 0.0f;
        state.imu.pushShiftX  = 0.0f;
        state.imu.pushShiftY  = 0.0f;
        state.imu.recoveryUntilMs = 0;
        for (int i = 0; i < NUM_LEGS; i++) {
            state.lastGaitX[i] = state.lastGaitY[i] = state.lastGaitZ[i] = 0.0f;
            for (int j = 0; j < NUM_JOINTS; j++) {
                state.servoRuntime[i][j].targetAngle = state.calibAngle[i][j];
            }
        }
        return;
    }

    // 2. Sleep Pose Mode (Direct safe servo parking angles — respects offset & invert)
    if (state.currentMode == MODE_SLEEP) {
        state.gaitCurrentlyWalking = false;
        state.gaitBlend            = 0.0f;
        state.imu.balPitchDeg = 0.0f;
        state.imu.balRollDeg  = 0.0f;
        state.imu.pushShiftX  = 0.0f;
        state.imu.pushShiftY  = 0.0f;
        state.imu.recoveryUntilMs = 0;
        for (int i = 0; i < NUM_LEGS; i++) {
            state.legInSwing[i] = false;
            state.lastGaitX[i] = state.lastGaitY[i] = state.lastGaitZ[i] = 0.0f;
            state.servoRuntime[i][0].targetAngle = state.pose.sleepCoxaDeg;
            state.servoRuntime[i][1].targetAngle = state.pose.sleepFemurDeg;
            state.servoRuntime[i][2].targetAngle = state.pose.sleepTibiaDeg;
        }
        return;
    }

    // 3. Apply Optional Input & Attitude Easing (Low-Pass Exponential Ramp)
    applyInputEasing(state.input, state.gait.inputEase);

    unsigned long nowMs = millis();

    // User Body Attitude Targets from Right Joystick (Max +/- 15 degrees)
    float tgtPitchDeg = state.input.smoothPitch * 15.0f;
    float tgtRollDeg  = state.input.smoothRoll  * 15.0f;

    float userMoveMag = sqrtf(state.input.smoothFwd * state.input.smoothFwd +
                              state.input.smoothTurn * state.input.smoothTurn +
                              state.input.smoothStrafe * state.input.smoothStrafe);
    if (userMoveMag > 1.0f) userMoveMag = 1.0f;

    // 3a. Optional 3.4-Second Closed-Loop Step-Response Auto-Tuner (runs safely in STAND)
    if (state.imu.autoTuneStage >= 1 && state.imu.autoTuneStage <= 3) {
        if (!state.imu.connected || state.imu.tippedOver || userMoveMag > 0.10f) {
            state.imu.autoTuneStage = 0; // Abort cleanly if user drives or IMU missing
        } else {
            float elapsed = (nowMs - state.imu.autoTuneStartMs) / 1000.0f;
            if (elapsed < 0.7f) {
                state.imu.autoTuneStage = 1;
                tgtPitchDeg = 0.0f;
                tgtRollDeg  = 0.0f;
                state.imu.atPeakPitch = 0.0f;
                state.imu.atReachedTarget = false;
                state.imu.atOscCount = 0;
                state.imu.atRiseTimeSec = 0.45f;
                state.imu.atPrevErr = 0.0f;
            } else if (elapsed < 2.1f) {
                state.imu.autoTuneStage = 2;
                tgtPitchDeg = 6.0f; // Gentle +6 deg test pulse
                tgtRollDeg  = 0.0f;
                float p = state.imu.pitchDeg;
                if (p > state.imu.atPeakPitch) state.imu.atPeakPitch = p;
                if (!state.imu.atReachedTarget && p >= 4.5f) {
                    state.imu.atReachedTarget = true;
                    state.imu.atRiseTimeSec = fmaxf(0.08f, elapsed - 0.7f);
                }
                float e = p - 6.0f;
                if ((e * state.imu.atPrevErr) < -0.25f) state.imu.atOscCount++;
                state.imu.atPrevErr = e;
            } else if (elapsed < 3.3f) {
                state.imu.autoTuneStage = 3;
                tgtPitchDeg = 0.0f; // Return smoothly to 0 deg & count settling ring
                tgtRollDeg  = 0.0f;
                float e = state.imu.pitchDeg;
                if ((e * state.imu.atPrevErr) < -0.25f) state.imu.atOscCount++;
                state.imu.atPrevErr = e;
            } else {
                // Compute critically-damped Gain & Damp tailored to THIS robot's servos & inertia!
                float overshoot = fmaxf(0.0f, state.imu.atPeakPitch - 6.0f);
                float rise = constrain(state.imu.atRiseTimeSec, 0.10f, 0.90f);
                // Slower servos need lower gain to avoid phase-lag shake; overshoot/oscillations reduce gain
                float baseGain = 0.95f - (rise - 0.15f) * 0.45f;
                baseGain -= overshoot * 0.08f;
                baseGain -= (float)state.imu.atOscCount * 0.06f;
                state.imu.balanceGain = constrain(roundf(baseGain * 20.0f) / 20.0f, 0.35f, 1.15f);

                // Keep gyro damping gentle on 50Hz analog servos so footsteps never kick back
                float baseDamp = (state.imu.atOscCount >= 2 || overshoot > 1.5f) ? 0.02f : 0.03f;
                if (rise > 0.45f) baseDamp = 0.01f;
                state.imu.balanceDamp = constrain(baseDamp, 0.01f, 0.05f);

                state.imu.balPitchDeg = 0.0f;
                state.imu.balRollDeg  = 0.0f;
                state.imu.oscScore    = 0.0f;
                state.imu.autoTuneStage = 4; // Done!
                state.imu.autoTuneSavePending = true;
            }
        }
    }

    // 3b. Closed-Loop MPU6050 Auto-Balance (Dual-Regime Stand vs Walk + Live Anti-Shake) & Push Recovery
    float effFwd    = state.input.smoothFwd;
    float effTurn   = state.input.smoothTurn;
    float effStrafe = state.input.smoothStrafe;
    bool  recoveryStepping = false;
    bool  isMovingGait = (userMoveMag > 0.08f) || state.input.stepInPlace || (state.imu.recoveryUntilMs != 0);

    float dampPitchDeg = 0.0f;
    float dampRollDeg  = 0.0f;

    if (state.imu.connected && state.imu.balanceEnabled && !state.disarmingPending) {
        if (state.imu.tippedOver) {
            state.imu.recoveryUntilMs = 0;
            state.imu.pushShiftX *= 0.85f;
            state.imu.pushShiftY *= 0.85f;
        } else {
            // Heavy low-pass filter on pitch/roll during walking so footsteps NEVER fight the balance loop!
            float lpfAlpha = isMovingGait ? 0.09f : 0.35f;
            state.imu.walkPitchFilt += (state.imu.pitchDeg - state.imu.walkPitchFilt) * lpfAlpha;
            state.imu.walkRollFilt  += (state.imu.rollDeg  - state.imu.walkRollFilt)  * lpfAlpha;

            // Live Anti-Shake Oscillation Detector: spots rapid gyro sign-reversals & auto-softens gain!
            bool pFlip = (state.imu.pitchRateDps * state.imu.prevPitchRate < -140.0f);
            bool rFlip = (state.imu.rollRateDps  * state.imu.prevRollRate  < -140.0f);
            state.imu.prevPitchRate = state.imu.pitchRateDps;
            state.imu.prevRollRate  = state.imu.rollRateDps;
            if (pFlip || rFlip) {
                state.imu.oscScore = fminf(1.0f, state.imu.oscScore + 0.16f);
            } else {
                state.imu.oscScore = fmaxf(0.0f, state.imu.oscScore - 0.65f * dtSec);
            }
            float antiShakeScale = 1.0f - 0.65f * state.imu.oscScore;

            float measPitch = isMovingGait ? state.imu.walkPitchFilt : state.imu.pitchDeg;
            float measRoll  = isMovingGait ? state.imu.walkRollFilt  : state.imu.rollDeg;
            float rawErrP   = measPitch - tgtPitchDeg;
            float rawErrR   = measRoll  - tgtRollDeg;

            // Wider deadband while walking (3.8 deg) ignores normal stride sway; tight (1.5 deg) in STAND
            float deadband = isMovingGait ? 3.8f : 1.5f;
            float errP = (fabsf(rawErrP) > deadband) ? (rawErrP > 0 ? rawErrP - deadband : rawErrP + deadband) : 0.0f;
            float errR = (fabsf(rawErrR) > deadband) ? (rawErrR > 0 ? rawErrR - deadband : rawErrR + deadband) : 0.0f;

            // Velocity-form Integral self-leveler (smooth slope hold while walking; crisp self-level in STAND)
            float gaitScale = isMovingGait ? 0.22f : 1.0f;
            float rateGain  = constrain(state.imu.balanceGain, 0.2f, 3.0f) * 1.65f * gaitScale * antiShakeScale;
            float maxBal    = isMovingGait ? 10.0f : 18.0f;
            state.imu.balPitchDeg = constrain(state.imu.balPitchDeg - errP * rateGain * dtSec, -maxBal, maxBal);
            state.imu.balRollDeg  = constrain(state.imu.balRollDeg  - errR * rateGain * dtSec, -maxBal, maxBal);

            // Filtered gyro damping: active smoothly in STAND, muted during WALK/TROT so foot impacts never jerk!
            float kd = constrain(state.imu.balanceDamp, 0.0f, 0.30f) * (isMovingGait ? 0.0f : antiShakeScale);
            float tgtDampP = -constrain(state.imu.pitchRateDps * kd, -4.0f, 4.0f);
            float tgtDampR = -constrain(state.imu.rollRateDps  * kd, -4.0f, 4.0f);
            state.imu.dampPitchFilt += (tgtDampP - state.imu.dampPitchFilt) * 0.25f;
            state.imu.dampRollFilt  += (tgtDampR - state.imu.dampRollFilt)  * 0.25f;
            dampPitchDeg = state.imu.dampPitchFilt;
            dampRollDeg  = state.imu.dampRollFilt;

            // Rough-Terrain Assist (while walking): Virtual Shock Absorber + Auto High-Step + Cadence Ease
            if (isMovingGait) {
                float bumpP = state.imu.pitchDeg - tgtPitchDeg;
                float bumpR = state.imu.rollDeg  - tgtRollDeg;
                float bumpMag = fmaxf(fabsf(bumpP), fabsf(bumpR));

                if (bumpMag > 4.2f) {
                    state.imu.roughScore = fminf(1.0f, state.imu.roughScore + 1.4f * dtSec);
                } else {
                    state.imu.roughScore = fmaxf(0.0f, state.imu.roughScore - 0.45f * dtSec);
                }
                float tgtBoost = state.imu.roughScore * 12.0f; // Up to +12 mm extra rock clearance!
                state.imu.stepBoostMm += (tgtBoost - state.imu.stepBoostMm) * fminf(1.0f, 4.5f * dtSec);

                // Soft Virtual Shock Absorber: gentle proportional relief for sudden bumps beyond +/-4.2 deg
                float exP = (fabsf(bumpP) > 4.2f) ? (bumpP > 0 ? bumpP - 4.2f : bumpP + 4.2f) : 0.0f;
                float exR = (fabsf(bumpR) > 4.2f) ? (bumpR > 0 ? bumpR - 4.2f : bumpR + 4.2f) : 0.0f;
                float tgtShockP = constrain(-exP * 0.38f * antiShakeScale, -5.5f, 5.5f);
                float tgtShockR = constrain(-exR * 0.38f * antiShakeScale, -5.5f, 5.5f);
                state.imu.shockPitchFilt += (tgtShockP - state.imu.shockPitchFilt) * 0.18f;
                state.imu.shockRollFilt  += (tgtShockR - state.imu.shockRollFilt)  * 0.18f;
            } else {
                state.imu.roughScore     = fmaxf(0.0f, state.imu.roughScore - 1.2f * dtSec);
                state.imu.stepBoostMm    *= 0.85f;
                state.imu.shockPitchFilt *= 0.82f;
                state.imu.shockRollFilt  *= 0.82f;
            }

            // Track ANY user stick activity (Left throttle/turn/strafe, Right pitch/roll, Height shift, March)
            // and require 850ms of quiet settling after release so stopping or releasing sticks NEVER false-triggers Push React!
            bool userAttitudeActive = (fabsf(state.input.joyPitch) > 0.05f) || (fabsf(state.input.joyRoll) > 0.05f) ||
                                      (fabsf(state.input.smoothPitch) > 0.05f) || (fabsf(state.input.smoothRoll) > 0.05f) ||
                                      (fabsf(state.input.smoothYaw) > 0.4f) ||
                                      (fabsf(state.input.smoothShiftX) > 0.5f) || (fabsf(state.input.smoothShiftY) > 0.5f);
            bool userDanceFeetActive = false;
            for (int k = 0; k < NUM_LEGS; k++) {
                if (fabsf(state.input.smoothLift[k]) > 0.5f ||
                    fabsf(state.input.smoothFootX[k]) > 0.5f ||
                    fabsf(state.input.smoothFootY[k]) > 0.5f ||
                    fabsf(state.lastGaitX[k]) > 0.2f ||
                    fabsf(state.lastGaitY[k]) > 0.2f ||
                    fabsf(state.lastGaitZ[k]) > 0.2f) {
                    userDanceFeetActive = true;
                    break;
                }
            }
            bool userHeightMoving   = (fabsf(state.input.smoothShiftZ - state.imu.prevSmoothShiftZ) > 0.15f);
            state.imu.prevSmoothShiftZ = state.input.smoothShiftZ;
            bool userAnyInput = (userMoveMag > 0.04f) || (state.gaitBlend > 0.02f) ||
                                state.input.stepInPlace || userAttitudeActive || userDanceFeetActive || userHeightMoving;
            if (userAnyInput) {
                state.imu.lastUserInputMs = nowMs;
            }
            bool settledAfterInput = !userAnyInput && ((long)(nowMs - state.imu.lastUserInputMs) > 1050L);

            // Push Reaction ("Counter the Push" COG Brace + Flat-Slide Counter-Step — settled STAND only!)
            if (state.imu.pushRecoveryEnabled && settledAfterInput && state.imu.autoTuneStage == 0) {
                float pRate = state.imu.pitchRateDps;
                float rRate = state.imu.rollRateDps;
                float linX  = state.imu.linAccX; // +m/s^2 = slid FORWARD
                float linY  = state.imu.linAccY; // +m/s^2 = slid LEFT
                float threshDeg  = constrain(state.imu.pushThreshDeg, 5.0f, 20.0f);
                float rateThresh = threshDeg * 6.5f;
                // Linear-accel slide thresholds scale cleanly with Push° slider (at 10 deg: 0.13g brace, 0.19g step!)
                float slideScale       = threshDeg / 10.0f;
                float slideBraceThresh = constrain(1.25f * slideScale, 0.85f, 2.5f);
                float slideStepThresh  = constrain(1.90f * slideScale, 1.35f, 3.8f);

                bool cooldownOk = (long)(nowMs - state.imu.lastRecoveryEndMs) > 650L;

                // Level 1A: Tilt/Gyro Counter-Lean COG Brace
                float targetBraceX = constrain(rawErrP * 0.85f + pRate * 0.06f, -15.0f, 15.0f);
                float targetBraceY = constrain(rawErrR * 0.85f + rRate * 0.06f, -15.0f, 15.0f);
                if (fabsf(rawErrP) < 3.5f && fabsf(pRate) < 22.0f) targetBraceX = 0.0f;
                if (fabsf(rawErrR) < 3.5f && fabsf(rRate) < 22.0f) targetBraceY = 0.0f;

                // Level 1B: Flat Slippery-Floor Slide Detection (triggers even at 0 deg tilt!)
                float linMag = sqrtf(linX * linX + linY * linY);
                if (linMag > slideBraceThresh && state.imu.recoveryUntilMs == 0 && cooldownOk) {
                    // Lean COG strongly opposite to slide direction + subtle 4mm athletic stance drop
                    state.imu.slideHoldX = constrain(-linX * 6.5f, -18.0f, 18.0f);
                    state.imu.slideHoldY = constrain(-linY * 6.5f, -18.0f, 18.0f);
                    state.imu.slideBraceUntilMs = nowMs + 650;
                    state.imu.pushFlashUntilMs  = nowMs + 1200;
                }

                bool slideBracing = (state.imu.slideBraceUntilMs != 0 && (long)(state.imu.slideBraceUntilMs - nowMs) > 0);
                float targetCrouchZ = 0.0f;
                if (slideBracing) {
                    targetBraceX  = constrain(targetBraceX + state.imu.slideHoldX, -18.0f, 18.0f);
                    targetBraceY  = constrain(targetBraceY + state.imu.slideHoldY, -18.0f, 18.0f);
                    targetCrouchZ = 4.0f; // Subtle 4 mm drop (lean + counter-step does the work, not squatting!)
                } else {
                    state.imu.slideBraceUntilMs = 0;
                    state.imu.slideHoldX = 0.0f;
                    state.imu.slideHoldY = 0.0f;
                }

                state.imu.pushShiftX += (targetBraceX  - state.imu.pushShiftX) * 0.25f;
                state.imu.pushShiftY += (targetBraceY  - state.imu.pushShiftY) * 0.25f;
                state.imu.pushShiftZ += (targetCrouchZ - state.imu.pushShiftZ) * 0.22f;

                if (fabsf(pRate) > (rateThresh * 0.60f) || fabsf(rRate) > (rateThresh * 0.60f)) {
                    state.imu.pushFlashUntilMs = nowMs + 1100;
                }

                // Level 2: Hard-Push / Slide Counter-Step
                bool hardTiltPush  = (fabsf(rawErrP) > threshDeg) || (fabsf(rawErrR) > threshDeg) ||
                                     (fabsf(pRate) > rateThresh)  || (fabsf(rRate) > rateThresh);
                bool hardSlidePush = (linMag > slideStepThresh);
                if ((hardTiltPush || hardSlidePush) && state.imu.recoveryUntilMs == 0 && cooldownOk) {
                    float dirFwd = 0.0f;
                    float dirStr = 0.0f;
                    if (hardTiltPush) {
                        if (fabsf(rawErrP) > threshDeg * 0.65f || fabsf(pRate) > rateThresh * 0.75f) {
                            dirFwd = (rawErrP + pRate * 0.12f < 0.0f) ? 0.65f : -0.65f;
                        }
                        if (fabsf(rawErrR) > threshDeg * 0.65f || fabsf(rRate) > rateThresh * 0.75f) {
                            dirStr = (rawErrR + rRate * 0.12f > 0.0f) ? 0.70f : -0.70f;
                        }
                    } else if (hardSlidePush) {
                        // Slid flat -> dig in & counter-step decisively opposite to the slide!
                        if (fabsf(linX) > slideStepThresh * 0.40f) {
                            dirFwd = (linX > 0.0f) ? -0.75f : 0.75f; // Slid forward -> step back!
                        }
                        if (fabsf(linY) > slideStepThresh * 0.40f) {
                            dirStr = (linY > 0.0f) ? 0.78f : -0.78f; // Slid left (+Y) -> strafe right (+strafe)!
                        }
                    }
                    if (fabsf(dirFwd) > 0.1f || fabsf(dirStr) > 0.1f) {
                        state.imu.recFwd    = dirFwd;
                        state.imu.recStrafe = dirStr;
                        state.imu.recoveryUntilMs  = nowMs + 680;
                        state.imu.pushFlashUntilMs = nowMs + 1400;
                    }
                }
            } else {
                state.imu.pushShiftX *= 0.85f;
                state.imu.pushShiftY *= 0.85f;
                state.imu.pushShiftZ *= 0.85f;
                state.imu.slideBraceUntilMs = 0;
                if (userMoveMag >= 0.08f) state.imu.recoveryUntilMs = 0;
            }
        }
    } else {
        state.imu.balPitchDeg    *= 0.86f;
        state.imu.balRollDeg     *= 0.86f;
        state.imu.dampPitchFilt  *= 0.80f;
        state.imu.dampRollFilt   *= 0.80f;
        state.imu.shockPitchFilt *= 0.80f;
        state.imu.shockRollFilt  *= 0.80f;
        state.imu.roughScore     *= 0.85f;
        state.imu.stepBoostMm    *= 0.85f;
        state.imu.pushShiftX     *= 0.86f;
        state.imu.pushShiftY     *= 0.86f;
        state.imu.pushShiftZ     *= 0.86f;
        state.imu.oscScore       *= 0.85f;
        state.imu.slideBraceUntilMs = 0;
        if (fabsf(state.imu.balPitchDeg) < 0.05f) state.imu.balPitchDeg = 0.0f;
        if (fabsf(state.imu.balRollDeg)  < 0.05f) state.imu.balRollDeg  = 0.0f;
        if (fabsf(state.imu.pushShiftZ)  < 0.05f) state.imu.pushShiftZ  = 0.0f;
        state.imu.recoveryUntilMs = 0;
    }

    if (state.imu.recoveryUntilMs != 0) {
        if ((long)(state.imu.recoveryUntilMs - nowMs) > 0 && !state.imu.tippedOver && userMoveMag < 0.08f) {
            recoveryStepping = true;
            effFwd    = state.imu.recFwd;
            effStrafe = state.imu.recStrafe;
            effTurn   = 0.0f;
        } else {
            state.imu.recoveryUntilMs   = 0;
            state.imu.lastRecoveryEndMs = nowMs;
        }
    }

    float pitchRad = degToRad(constrain(tgtPitchDeg + state.imu.balPitchDeg + dampPitchDeg + state.imu.shockPitchFilt, -22.0f, 22.0f));
    float rollRad  = degToRad(constrain(tgtRollDeg  + state.imu.balRollDeg  + dampRollDeg  + state.imu.shockRollFilt,  -22.0f, 22.0f));
    float yawRad   = degToRad(constrain(state.input.smoothYaw, -22.0f, 22.0f));

    // Determine if a Locomotion Gait (WALK or TROT) is active
    float moveMag = sqrtf(effFwd * effFwd + effTurn * effTurn + effStrafe * effStrafe);
    if (moveMag > 1.0f) moveMag = 1.0f;

    bool gaitAllowed = (state.currentMode == MODE_TROT ||
                        state.currentMode == MODE_WALK ||
                        state.currentMode == MODE_STAND);
    // Require raw stick OR active march/recovery to keep stepping; once sticks are released to 0,
    // NEVER fire a new step — immediately enter smooth per-leg soft-landing settle!
    float rawStickMag = sqrtf(state.input.joyFwd * state.input.joyFwd +
                              state.input.joyTurn * state.input.joyTurn +
                              state.input.joyStrafe * state.input.joyStrafe);
    bool wantsWalk = gaitAllowed && !state.imu.tippedOver &&
                     ((rawStickMag > 0.06f && moveMag > 0.04f) || state.input.stepInPlace || recoveryStepping);

    bool anyGaitResidual = false;
    for (int k = 0; k < NUM_LEGS; k++) {
        if (fabsf(state.lastGaitX[k]) > 0.15f ||
            fabsf(state.lastGaitY[k]) > 0.15f ||
            fabsf(state.lastGaitZ[k]) > 0.15f) {
            anyGaitResidual = true;
            break;
        }
    }

    if (wantsWalk) {
        state.gaitBlend = fminf(1.0f, state.gaitBlend + 10.0f * dtSec);
    } else {
        state.gaitBlend = 0.0f;
    }
    bool walkingActive = wantsWalk;
    state.gaitCurrentlyWalking = walkingActive;

    // Select TROT (2-beat diagonal) vs WALK (4-beat crawl); recovery steps always use nimble TROT!
    RobotMode activeGait = recoveryStepping
                               ? MODE_TROT
                               : ((state.currentMode == MODE_WALK || state.currentMode == MODE_TROT)
                                      ? (RobotMode)state.currentMode
                                      : (RobotMode)state.lastActiveGait);
    bool isTrot = (activeGait == MODE_TROT);
    // In CREEP, cap swingDuty at 0.34 (supports smooth diagonal overlap while respecting AirT)
    float maxSwingDuty = isTrot ? constrain(state.gait.trotSwingDuty, 0.20f, 0.50f) : 0.34f;
    float swingDuty = maxSwingDuty;

    // Advance Gait Phase with Throttle-Independent Constant Air Time (swingTimeMs — respected by BOTH TROT & CREEP!)
    if (walkingActive) {
        float speedFactor = constrain(state.gait.servoSpeedDegPerSec / 300.0f, 0.25f, 2.5f);
        float cmdFactor = (moveMag < 0.08f && state.input.stepInPlace)
                              ? 0.65f
                              : constrain(moveMag, 0.25f, 1.0f);
        float baseCycleHz = isTrot ? 1.30f : 0.95f;
        float terrainCadence = (state.imu.connected && state.imu.balanceEnabled)
                                   ? (1.0f - 0.18f * state.imu.roughScore)
                                   : 1.0f;
        float cycleHz = baseCycleHz * speedFactor * cmdFactor * terrainCadence;

        float swingTimeSec = constrain(state.gait.swingTimeMs, 95.0f, 450.0f) / 1000.0f;
        // Never let fast Push speed or low MaxDuty silently crush AirT below the configured lift window!
        float maxCycleForAir = maxSwingDuty / swingTimeSec;
        if (cycleHz > maxCycleForAir) {
            cycleHz = maxCycleForAir;
        }
        swingDuty = constrain(swingTimeSec * cycleHz, 0.14f, maxSwingDuty);

        state.gaitPhase += cycleHz * dtSec;
        if (state.gaitPhase >= 1.0f) {
            state.gaitPhase -= floorf(state.gaitPhase);
        }
    } else if (!anyGaitResidual) {
        state.gaitPhase = 0.0f;
    }

    // Resolve Per-Leg Lift Start Phases [0..1) for FL=0, FR=1, RL=2, RR=3
    float legStarts[NUM_LEGS];
    if (isTrot) {
        legStarts[0] = 0.00f; // FL
        legStarts[1] = 0.50f; // FR
        legStarts[2] = 0.50f; // RL
        legStarts[3] = 0.00f; // RR
    } else if (state.gait.creepCustomPhases) {
        for (int k = 0; k < NUM_LEGS; k++) {
            float p = fmodf(state.gait.creepPhase[k], 1.0f);
            if (p < 0.0f) p += 1.0f;
            legStarts[k] = p;
        }
    } else {
        // Auto Overlap % (0% = even 1-2-3-4 Crawl, 25% = Bittle Creep, 100% = Trot!)
        float ov = constrain(state.gait.creepOverlapPct, 0.0f, 100.0f) / 100.0f;
        float delayFrac = 0.25f * (1.0f - ov);
        legStarts[1] = 0.00f;               // FR
        legStarts[2] = delayFrac;           // RL
        legStarts[0] = 0.50f;               // FL
        legStarts[3] = 0.50f + delayFrac;   // RR
    }

    // 3c. Subtle Dynamic COG Balance Sway for Overlapping Diagonal-Wave CREEP
    // FR (0..0.30) -> RL (0.21..0.51) -> FL (0.50..0.80) -> RR (0.71..1.01)
    // Gentle counter-sway keeps each 3-foot triangle planted without bulky side-to-side waddling!
    float tgtCreepX = 0.0f;
    float tgtCreepY = 0.0f;
    if (walkingActive && !isTrot) {
        float ampY = constrain(state.linkage.bodyWidth  * 0.055f, 4.0f, 9.0f);
        float ampX = constrain(state.linkage.bodyLength * 0.030f, 3.0f, 7.0f);
        float twoPi  = 2.0f * (float)M_PI * state.gaitPhase;
        float fourPi = 4.0f * (float)M_PI * state.gaitPhase;
        // Subtle weight shift away from the active front leg (FR at 0.15 -> sway LEFT +Y; FL at 0.65 -> sway RIGHT -Y)
        tgtCreepY =  ampY * sinf(twoPi + 0.55f);
        // Subtle fore-aft shift (front lifting at 0.15/0.65 -> slightly BACK -X; rear lifting at 0.36/0.86 -> FWD +X)
        tgtCreepX = -ampX * sinf(fourPi + 0.45f);
    }
    state.imu.creepShiftX += (tgtCreepX - state.imu.creepShiftX) * 0.22f;
    state.imu.creepShiftY += (tgtCreepY - state.imu.creepShiftY) * 0.22f;
    if (fabsf(state.imu.creepShiftX) < 0.05f && tgtCreepX == 0.0f) state.imu.creepShiftX = 0.0f;
    if (fabsf(state.imu.creepShiftY) < 0.05f && tgtCreepY == 0.0f) state.imu.creepShiftY = 0.0f;

    // 4. Calculate target (X, Y, Z) and IK for each of the 4 legs
    for (int i = 0; i < NUM_LEGS; i++) {
        bool isFront = (i == 0 || i == 1);
        bool isLeft  = (i == 0 || i == 2);
        float frontSign = isFront ? 1.0f : -1.0f;
        float leftSign  = isLeft  ? 1.0f : -1.0f;

        // True 3D Inverse Body-Frame Attitude Rotation (Zero Foot-Slip Pitch & Roll)
        // World coords: +X = Forward (Head), +Y = Left, +Z = Up
        // Roll > 0 (Stick Right): Right shoulder DOWN, Left shoulder UP
        // Pitch > 0 (Stick Up)  : Front (Head) UP, Rear (Tail) DOWN
        const float halfL = state.linkage.bodyLength * 0.5f;
        const float halfW = state.linkage.bodyWidth * 0.5f;

        float fxW = frontSign * halfL + state.pose.initX - (state.input.smoothShiftX + state.imu.pushShiftX + state.imu.creepShiftX);
        float fyW = leftSign  * (halfW + state.pose.initY) - (state.input.smoothShiftY + state.imu.pushShiftY + state.imu.creepShiftY);
        float fzW = constrain(state.pose.initZ + state.input.smoothShiftZ + state.imu.pushShiftZ, -135.0f, -45.0f);

        // Inverse rotation: Rx(-rollRad) * Ry(+pitchRad) * Rz(-yawRad)
        float cy = cosf(-yawRad), sy = sinf(-yawRad);
        float x0 = fxW * cy - fyW * sy;
        float y0 = fxW * sy + fyW * cy;
        float z0 = fzW;

        float cp = cosf(pitchRad), sp = sinf(pitchRad);
        float x1 =  x0 * cp + z0 * sp;
        float y1 =  y0;
        float z1 = -x0 * sp + z0 * cp;

        float cr = cosf(-rollRad), sr = sinf(-rollRad);
        float x2 =  x1;
        float y2 =  y1 * cr - z1 * sr;
        float z2 =  y1 * sr + z1 * cr;

        // Subtract hip offset in body frame; legY is positive OUTWARD for both Left and Right legs
        float legX = x2 - frontSign * halfL;
        float legY = (y2 - leftSign * halfW) * leftSign;
        float legZ = z2;

        // Apply Walk / Trot Gait Trajectory (Smooth Car-Turn Blend + Lateral Strafe + Soft Stop Taper)
        if (walkingActive) {
            float fwdCmd    = effFwd;
            float turnCmd   = effTurn;
            float strafeCmd = effStrafe;

            // Continuous blend between spin-in-place and car-turn (eliminates the 0.12 cliff twitch!)
            float absTurn = constrain(fabsf(turnCmd), 0.0f, 1.0f);
            bool isInnerLeg = (turnCmd > 0.0f && !isLeft) || (turnCmd < 0.0f && isLeft);
            float carStride  = isInnerLeg ? (fwdCmd * (1.0f - absTurn)) : fwdCmd;
            float spinStride = isLeft ? (turnCmd * 0.75f) : (-turnCmd * 0.75f);
            float fwdBlend   = constrain(fabsf(fwdCmd) / 0.22f, 0.0f, 1.0f);
            float sideStrideScale = constrain(spinStride * (1.0f - fwdBlend) + carStride * fwdBlend, -1.0f, 1.0f);
            float halfStrideX = 0.5f * state.gait.walkStrideLength * sideStrideScale * state.gaitBlend;

            float worldRightSign = isLeft ? -1.0f : 1.0f;
            float ackermannLat = frontSign * turnCmd * fabsf(fwdCmd) * 0.30f;
            float latScale = constrain(strafeCmd + ackermannLat, -1.0f, 1.0f) * worldRightSign;
            float halfStrideY = 0.5f * (state.gait.walkStrideLength * 0.60f) * latScale * state.gaitBlend;

            // Taper step height smoothly as stick returns to center so legs settle gently instead of stomping & slamming!
            float magLiftScale = (state.input.stepInPlace || recoveryStepping)
                                     ? 1.0f
                                     : constrain((moveMag - 0.04f) / 0.22f, 0.0f, 1.0f);
            float liftEnvelope = state.gaitBlend * magLiftScale;

            float legPhase = fmodf(state.gaitPhase - legStarts[i] + 1.0f, 1.0f);
            float gaitX = 0.0f;
            float gaitY = 0.0f;
            float gaitZ = 0.0f;

            if (legPhase < swingDuty && liftEnvelope > 0.02f) {
                state.legInSwing[i] = true;
                float s = legPhase / swingDuty;
                float sHoriz = 0.0f;
                float zArch  = 0.0f;
                evalSwingCurve(state.gait.swingCurve, s, sHoriz, zArch);

                gaitX = -halfStrideX + (2.0f * halfStrideX) * sHoriz;
                gaitY = -halfStrideY + (2.0f * halfStrideY) * sHoriz;
                float effStepH = constrain(state.gait.walkStepHeight + state.imu.stepBoostMm, 8.0f, 42.0f) * liftEnvelope;
                gaitZ = effStepH * zArch;
            } else {
                state.legInSwing[i] = false;
                float s = (legPhase >= swingDuty)
                              ? ((legPhase - swingDuty) / (1.0f - swingDuty))
                              : 0.0f;
                gaitX = (halfStrideX - (2.0f * halfStrideX) * s) * liftEnvelope;
                gaitY = (halfStrideY - (2.0f * halfStrideY) * s) * liftEnvelope;
                gaitZ = 0.0f;
            }

            state.lastGaitX[i] = gaitX;
            state.lastGaitY[i] = gaitY;
            state.lastGaitZ[i] = gaitZ;
            legX += gaitX;
            legY += gaitY;
            legZ += gaitZ;
        } else if (anyGaitResidual) {
            // Silky soft-landing settle after stick release: smoothly glide every foot directly
            // from its exact last (gaitX, gaitY, gaitZ) down to (0, 0, 0) with ZERO new steps or snaps!
            state.legInSwing[i] = false;
            float decay = expf(-11.0f * dtSec); // Smooth ~200ms settle to neutral stance
            state.lastGaitX[i] *= decay;
            state.lastGaitY[i] *= decay;
            state.lastGaitZ[i] *= decay;
            if (fabsf(state.lastGaitX[i]) < 0.12f) state.lastGaitX[i] = 0.0f;
            if (fabsf(state.lastGaitY[i]) < 0.12f) state.lastGaitY[i] = 0.0f;
            if (fabsf(state.lastGaitZ[i]) < 0.12f) state.lastGaitZ[i] = 0.0f;
            legX += state.lastGaitX[i];
            legY += state.lastGaitY[i];
            legZ += state.lastGaitZ[i];
        } else if (state.input.smoothLift[i] > 0.5f ||
                   fabsf(state.input.smoothFootX[i]) > 0.25f ||
                   fabsf(state.input.smoothFootY[i]) > 0.25f) {
            // Live Dance / Spot Slide & Paw Lift (Per-Leg 3D Foot Offset + Skim Lift!)
            bool hasExplicitXY = (fabsf(state.input.smoothFootX[i]) > 0.25f) || (fabsf(state.input.smoothFootY[i]) > 0.25f);
            state.legInSwing[i] = (state.input.smoothLift[i] > 1.5f);
            legX += state.input.smoothFootX[i];
            legY += state.input.smoothFootY[i] * leftSign; // World +Y (Left) -> outward for Left legs, inward for Right legs
            legZ += state.input.smoothLift[i];
            // Classic paw wave auto-reach ONLY when lifting high with no explicit XY slide target
            if (!hasExplicitXY && state.input.smoothLift[i] > 22.0f) {
                legX += isFront ? (state.input.smoothLift[i] * 0.55f) : (-state.input.smoothLift[i] * 0.35f);
            }
        } else {
            state.legInSwing[i] = false;
        }

        // Clamp workspace coordinates to safe physical bounds before IK
        // Allow negative legY (inward) down to -35mm so small-coxa robots roll cleanly!
        // Allow lifted paw legZ up to -22mm when waving/stomping in Dance mode
        legY = constrain(legY, -35.0f, 55.0f);
        float maxLegZ = (state.input.smoothLift[i] > 0.5f) ? -22.0f : -45.0f;
        legZ = constrain(legZ, -135.0f, maxLegZ);

        float coxaDeg = 90.0f, femurDeg = 90.0f, tibiaDeg = 90.0f;
        if (Kinematics::calculateIK(state.linkage, state.currentLinkage, state.currentDOF,
                                    legX, legY, legZ, coxaDeg, femurDeg, tibiaDeg)) {
            state.servoRuntime[i][0].targetAngle = coxaDeg;
            state.servoRuntime[i][1].targetAngle = femurDeg;
            state.servoRuntime[i][2].targetAngle = tibiaDeg;
        }
    }
}
