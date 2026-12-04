#include "gait_engine.h"
#include "kinematics.h"

namespace {
// 4-Beat Walk Gait Phase Offsets (FL=0, FR=1, RL=2, RR=3)
// Order: FL (0.00) -> RR (0.25) -> FR (0.50) -> RL (0.75) keeps 3 legs supporting at all times
constexpr float WALK_PHASE_OFFSET[NUM_LEGS] = {0.00f, 0.50f, 0.75f, 0.25f};

// 2-Beat Diagonal Trot Gait Phase Offsets (FL=0, FR=1, RL=2, RR=3)
// Diagonal Pair A: FL + RR (0.00) | Diagonal Pair B: FR + RL (0.50)
constexpr float TROT_PHASE_OFFSET[NUM_LEGS] = {0.00f, 0.50f, 0.50f, 0.00f};
} // namespace

void GaitEngine::evalSwingCurve(int curveIdx, float s, float &sHoriz, float &zArch) {
    sHoriz = s;
    zArch  = sinf(s * (float)M_PI);

    if (curveIdx == 1) {
        // Smoothstep (Zero velocity at lift-off & touchdown)
        sHoriz = s * s * (3.0f - 2.0f * s);
        zArch  = zArch * zArch;
    } else if (curveIdx == 2) {
        // Sine Ease-In-Out
        sHoriz = 0.5f - 0.5f * cosf(s * (float)M_PI);
        zArch  = powf(fmaxf(0.0f, zArch), 1.5f);
    } else if (curveIdx == 3) {
        // Quintic (Ultra-soft landing + rapid mid-air snap)
        sHoriz = s * s * s * (s * (s * 6.0f - 15.0f) + 10.0f);
        zArch  = zArch * zArch * zArch;
    } else if (curveIdx == 4) {
        // Cycloid (Classic Spot / MIT Cheetah foot trajectory)
        float twoPiS = 2.0f * (float)M_PI * s;
        sHoriz = s - sinf(twoPiS) / (2.0f * (float)M_PI);
        zArch  = 0.5f * (1.0f - cosf(twoPiS));
    }
}

void GaitEngine::applyInputEasing(ControlInput &in, float inputEase) {
    float easeAlpha = 1.0f - constrain(inputEase, 0.0f, 1.0f) * 0.88f;
    in.smoothFwd    += (in.joyFwd     - in.smoothFwd)    * easeAlpha;
    in.smoothTurn   += (in.joyTurn    - in.smoothTurn)   * easeAlpha;
    in.smoothStrafe += (in.joyStrafe  - in.smoothStrafe) * easeAlpha;
    in.smoothPitch  += (in.joyPitch   - in.smoothPitch)  * easeAlpha;
    in.smoothRoll   += (in.joyRoll    - in.smoothRoll)   * easeAlpha;
    in.smoothShiftX += (in.bodyShiftX - in.smoothShiftX) * easeAlpha;
    in.smoothShiftY += (in.bodyShiftY - in.smoothShiftY) * easeAlpha;
    in.smoothShiftZ += (in.bodyShiftZ - in.smoothShiftZ) * easeAlpha;
    for (int i = 0; i < NUM_LEGS; i++) {
        in.smoothLift[i] += (in.legLift[i] - in.smoothLift[i]) * easeAlpha;
        if (fabsf(in.smoothLift[i]) < 0.05f && fabsf(in.legLift[i]) < 0.05f) in.smoothLift[i] = 0.0f;
    }

    if (fabsf(in.smoothFwd)    < 0.005f && fabsf(in.joyFwd)    < 0.005f) in.smoothFwd    = 0.0f;
    if (fabsf(in.smoothTurn)   < 0.005f && fabsf(in.joyTurn)   < 0.005f) in.smoothTurn   = 0.0f;
    if (fabsf(in.smoothStrafe) < 0.005f && fabsf(in.joyStrafe) < 0.005f) in.smoothStrafe = 0.0f;
    if (fabsf(in.smoothPitch)  < 0.005f && fabsf(in.joyPitch)  < 0.005f) in.smoothPitch  = 0.0f;
    if (fabsf(in.smoothRoll)   < 0.005f && fabsf(in.joyRoll)   < 0.005f) in.smoothRoll   = 0.0f;
    if (fabsf(in.smoothShiftX) < 0.05f  && fabsf(in.bodyShiftX) < 0.05f) in.smoothShiftX = 0.0f;
    if (fabsf(in.smoothShiftY) < 0.05f  && fabsf(in.bodyShiftY) < 0.05f) in.smoothShiftY = 0.0f;
    if (fabsf(in.smoothShiftZ) < 0.05f  && fabsf(in.bodyShiftZ) < 0.05f) in.smoothShiftZ = 0.0f;
}

void GaitEngine::update(RobotState &state, float dtSec) {
    // 0. Disarmed Mode (PWM OFF — legs stay completely limp/relaxed on boot & after disarm)
    if (!state.armed || state.currentMode == MODE_DISARMED) {
        state.gaitCurrentlyWalking = false;
        for (int i = 0; i < NUM_LEGS; i++) {
            state.legInSwing[i] = false;
        }
        return;
    }

    // 1. Calibration Mode (Each servo follows its individual 0..180 deg test slider)
    if (state.currentMode == MODE_CALIB) {
        state.gaitCurrentlyWalking = false;
        for (int i = 0; i < NUM_LEGS; i++) {
            for (int j = 0; j < NUM_JOINTS; j++) {
                state.servoRuntime[i][j].targetAngle = state.calibAngle[i][j];
            }
        }
        return;
    }

    // 2. Sleep Pose Mode (Direct safe servo parking angles — respects offset & invert)
    if (state.currentMode == MODE_SLEEP) {
        state.gaitCurrentlyWalking = false;
        for (int i = 0; i < NUM_LEGS; i++) {
            state.legInSwing[i] = false;
            state.servoRuntime[i][0].targetAngle = state.pose.sleepCoxaDeg;
            state.servoRuntime[i][1].targetAngle = state.pose.sleepFemurDeg;
            state.servoRuntime[i][2].targetAngle = state.pose.sleepTibiaDeg;
        }
        return;
    }

    // 3. Apply Optional Input & Attitude Easing (Low-Pass Exponential Ramp)
    applyInputEasing(state.input, state.gait.inputEase);

    // Body Attitude Offsets from Right Joystick (Max +/- 15 degrees)
    float pitchRad = degToRad(state.input.smoothPitch * 15.0f);
    float rollRad  = degToRad(state.input.smoothRoll * 15.0f);

    // Determine if a Locomotion Gait (WALK or TROT) is active
    float moveMag = sqrtf(state.input.smoothFwd * state.input.smoothFwd +
                          state.input.smoothTurn * state.input.smoothTurn +
                          state.input.smoothStrafe * state.input.smoothStrafe);
    if (moveMag > 1.0f) moveMag = 1.0f;

    bool gaitAllowed = (state.currentMode == MODE_TROT ||
                        state.currentMode == MODE_WALK ||
                        state.currentMode == MODE_STAND);
    bool walkingActive = gaitAllowed && ((moveMag > 0.08f) || state.input.stepInPlace);
    state.gaitCurrentlyWalking = walkingActive;

    // Select TROT (2-beat diagonal) vs WALK (4-beat crawl)
    RobotMode activeGait = (state.currentMode == MODE_WALK || state.currentMode == MODE_TROT)
                               ? (RobotMode)state.currentMode
                               : (RobotMode)state.lastActiveGait;
    bool isTrot = (activeGait == MODE_TROT);
    const float *phaseOffsets = isTrot ? TROT_PHASE_OFFSET : WALK_PHASE_OFFSET;
    float maxSwingDuty = isTrot ? constrain(state.gait.trotSwingDuty, 0.20f, 0.50f) : 0.25f;
    float swingDuty = maxSwingDuty;

    // Advance Gait Phase with Throttle-Independent Constant Air Time (swingTimeMs)
    if (walkingActive) {
        float speedFactor = constrain(state.gait.servoSpeedDegPerSec / 300.0f, 0.25f, 2.5f);
        float cmdFactor = (moveMag < 0.08f && state.input.stepInPlace)
                              ? 0.65f
                              : constrain(moveMag, 0.25f, 1.0f);
        float baseCycleHz = isTrot ? 1.30f : 0.85f;
        float cycleHz = baseCycleHz * speedFactor * cmdFactor;

        float swingTimeSec = constrain(state.gait.swingTimeMs, 80.0f, 450.0f) / 1000.0f;
        swingDuty = constrain(swingTimeSec * cycleHz, 0.06f, maxSwingDuty);

        state.gaitPhase += cycleHz * dtSec;
        if (state.gaitPhase >= 1.0f) {
            state.gaitPhase -= floorf(state.gaitPhase);
        }
    } else {
        state.gaitPhase = 0.0f;
    }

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

        float fxW = frontSign * halfL + state.pose.initX - state.input.smoothShiftX;
        float fyW = leftSign  * (halfW + state.pose.initY) - state.input.smoothShiftY;
        float fzW = constrain(state.pose.initZ + state.input.smoothShiftZ, -135.0f, -45.0f);

        // Inverse rotation: Rx(-rollRad) * Ry(+pitchRad)
        float cp = cosf(pitchRad), sp = sinf(pitchRad);
        float x1 =  fxW * cp + fzW * sp;
        float y1 =  fyW;
        float z1 = -fxW * sp + fzW * cp;

        float cr = cosf(-rollRad), sr = sinf(-rollRad);
        float x2 =  x1;
        float y2 =  y1 * cr - z1 * sr;
        float z2 =  y1 * sr + z1 * cr;

        // Subtract hip offset in body frame; legY is positive OUTWARD for both Left and Right legs
        float legX = x2 - frontSign * halfL;
        float legY = (y2 - leftSign * halfW) * leftSign;
        float legZ = z2;

        // Apply Walk / Trot Gait Trajectory (Car-Turn Radius + Lateral Strafe)
        if (walkingActive) {
            float fwdCmd    = state.input.smoothFwd;
            float turnCmd   = state.input.smoothTurn;
            float strafeCmd = state.input.smoothStrafe;

            float sideStrideScale = 0.0f;
            if (fabsf(fwdCmd) > 0.12f) {
                float absTurn = constrain(fabsf(turnCmd), 0.0f, 1.0f);
                bool isInnerLeg = (turnCmd > 0.0f && !isLeft) || (turnCmd < 0.0f && isLeft);
                sideStrideScale = isInnerLeg ? (fwdCmd * (1.0f - absTurn)) : fwdCmd;
            } else {
                sideStrideScale = isLeft ? (turnCmd * 0.75f) : (-turnCmd * 0.75f);
            }
            sideStrideScale = constrain(sideStrideScale, -1.0f, 1.0f);
            float halfStrideX = 0.5f * state.gait.walkStrideLength * sideStrideScale;

            float worldRightSign = isLeft ? -1.0f : 1.0f;
            float ackermannLat = frontSign * turnCmd * fabsf(fwdCmd) * 0.30f;
            float latScale = constrain(strafeCmd + ackermannLat, -1.0f, 1.0f) * worldRightSign;
            float halfStrideY = 0.5f * (state.gait.walkStrideLength * 0.60f) * latScale;

            float legPhase = fmodf(state.gaitPhase + phaseOffsets[i], 1.0f);
            float gaitX = 0.0f;
            float gaitY = 0.0f;
            float gaitZ = 0.0f;

            if (legPhase < swingDuty) {
                state.legInSwing[i] = true;
                float s = legPhase / swingDuty;
                float sHoriz = 0.0f;
                float zArch  = 0.0f;
                evalSwingCurve(state.gait.swingCurve, s, sHoriz, zArch);

                gaitX = -halfStrideX + (2.0f * halfStrideX) * sHoriz;
                gaitY = -halfStrideY + (2.0f * halfStrideY) * sHoriz;
                gaitZ = state.gait.walkStepHeight * zArch;
            } else {
                state.legInSwing[i] = false;
                float s = (legPhase - swingDuty) / (1.0f - swingDuty);
                gaitX = halfStrideX - (2.0f * halfStrideX) * s;
                gaitY = halfStrideY - (2.0f * halfStrideY) * s;
                gaitZ = 0.0f;
            }

            legX += gaitX;
            legY += gaitY;
            legZ += gaitZ;
        } else if (state.input.smoothLift[i] > 0.5f) {
            // Live Dance / Paw Lift (FL/FR extend forward like waving hello; RL/RR tuck cleanly)
            state.legInSwing[i] = true;
            legZ += state.input.smoothLift[i];
            legX += isFront ? (state.input.smoothLift[i] * 0.55f) : (-state.input.smoothLift[i] * 0.35f);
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
