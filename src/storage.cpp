#include "storage.h"

void ConfigStorage::load(RobotState &state) {
    if (!prefs_.begin(NVS_NAMESPACE, true)) {
        return;
    }

    // Pose & Gait parameters (exact legacy NVS keys preserved)
    state.pose.initX = prefs_.getFloat("initX", state.pose.initX);
    state.pose.initY = prefs_.getFloat("initY", state.pose.initY);
    state.pose.initZ = prefs_.getFloat("initZ", state.pose.initZ);

    state.gait.servoSpeedDegPerSec = prefs_.getFloat("srvSpeed",  state.gait.servoSpeedDegPerSec);
    state.gait.swingSpeedDegPerSec = prefs_.getFloat("swgSpeed",  state.gait.swingSpeedDegPerSec);
    state.gait.trotSwingDuty       = prefs_.getFloat("swgDuty",   state.gait.trotSwingDuty);
    state.gait.swingTimeMs         = prefs_.getFloat("swgTimeMs", state.gait.swingTimeMs);
    state.gait.swingCurve          = prefs_.getInt("swgCurve",    state.gait.swingCurve);
    state.gait.inputEase           = prefs_.getFloat("inEase",    state.gait.inputEase);
    state.gait.walkStepHeight      = prefs_.getFloat("stepH",     state.gait.walkStepHeight);
    state.gait.walkStrideLength    = prefs_.getFloat("stride",    state.gait.walkStrideLength);
    state.gait.creepOverlapPct     = prefs_.getFloat("crpOv",     state.gait.creepOverlapPct);
    state.gait.creepCustomPhases   = prefs_.getBool("crpCust",    state.gait.creepCustomPhases);
    state.gait.creepPhase[0]       = prefs_.getFloat("crpP0",     state.gait.creepPhase[0]);
    state.gait.creepPhase[1]       = prefs_.getFloat("crpP1",     state.gait.creepPhase[1]);
    state.gait.creepPhase[2]       = prefs_.getFloat("crpP2",     state.gait.creepPhase[2]);
    state.gait.creepPhase[3]       = prefs_.getFloat("crpP3",     state.gait.creepPhase[3]);

    // 4-Bar Linkage & Chassis dimensions
    state.linkage.coxa       = prefs_.getFloat("l_coxa",    state.linkage.coxa);
    state.linkage.femur      = prefs_.getFloat("l_femur",   state.linkage.femur);
    state.linkage.tibia      = prefs_.getFloat("l_tibia",   state.linkage.tibia);
    state.linkage.horn       = prefs_.getFloat("l_horn",    state.linkage.horn);
    state.linkage.rod        = prefs_.getFloat("l_rod",     state.linkage.rod);
    state.linkage.cowbell    = prefs_.getFloat("l_cowbell", state.linkage.cowbell);
    state.linkage.s2x        = prefs_.getFloat("l_s2x",     state.linkage.s2x);
    state.linkage.s2y        = prefs_.getFloat("l_s2y",     state.linkage.s2y);
    state.linkage.bodyLength = prefs_.getFloat("l_bodyL",   state.linkage.bodyLength);
    state.linkage.bodyWidth  = prefs_.getFloat("l_bodyW",   state.linkage.bodyWidth);

    // Persistent Controller Binding
    state.binding.boundControllerId = prefs_.getString("boundCtrl", "");

    // OLED Screen & Animated Eye settings
    state.screen.page       = prefs_.getInt("scr_page",  state.screen.page);
    state.screen.flip       = prefs_.getBool("scr_flip", state.screen.flip);
    state.screen.scanlines  = prefs_.getBool("eye_scan", state.screen.scanlines);
    state.screen.eyeMood    = prefs_.getInt("eye_mood",  state.screen.eyeMood);
    state.screen.eyeWidth   = prefs_.getInt("eye_w",     state.screen.eyeWidth);
    state.screen.eyeHeight  = prefs_.getInt("eye_h",     state.screen.eyeHeight);
    state.screen.eyeRadius  = prefs_.getInt("eye_r",     state.screen.eyeRadius);
    state.screen.eyeSpacing = prefs_.getInt("eye_sp",    state.screen.eyeSpacing);

    // MPU6050 IMU Auto-Balance & Push Recovery settings
    state.imu.balanceEnabled      = prefs_.getBool("imu_bal",   state.imu.balanceEnabled);
    state.imu.pushRecoveryEnabled = prefs_.getBool("imu_push",  state.imu.pushRecoveryEnabled);
    state.imu.balanceGain         = prefs_.getFloat("imu_gain", state.imu.balanceGain);
    state.imu.balanceDamp         = prefs_.getFloat("imu_damp", state.imu.balanceDamp);
    state.imu.pushThreshDeg       = prefs_.getFloat("imu_pth",  state.imu.pushThreshDeg);
    state.imu.mountRot            = prefs_.getInt("imu_rot",    state.imu.mountRot);
    state.imu.mountFlip           = prefs_.getBool("imu_flip",  state.imu.mountFlip);
    state.imu.pitchOffsetDeg      = prefs_.getFloat("imu_poff", state.imu.pitchOffsetDeg);
    state.imu.rollOffsetDeg       = prefs_.getFloat("imu_roff", state.imu.rollOffsetDeg);

    // 12-Servo Calibration
    for (int i = 0; i < NUM_LEGS; i++) {
        for (int j = 0; j < NUM_JOINTS; j++) {
            ServoConfig &sc = state.getServoConfig(i, j);
            char key[16];
            snprintf(key, sizeof(key), "l%dj%d_off", i, j);
            sc.offset = prefs_.getFloat(key, sc.offset);
            snprintf(key, sizeof(key), "l%dj%d_min", i, j);
            sc.minUs = prefs_.getInt(key, sc.minUs);
            snprintf(key, sizeof(key), "l%dj%d_max", i, j);
            sc.maxUs = prefs_.getInt(key, sc.maxUs);
            snprintf(key, sizeof(key), "l%dj%d_inv", i, j);
            sc.invert = prefs_.getBool(key, sc.invert);
        }
    }
    prefs_.end();
}

void ConfigStorage::savePose(const RobotState &state) {
    prefs_.begin(NVS_NAMESPACE, false);
    prefs_.putFloat("initX",     state.pose.initX);
    prefs_.putFloat("initY",     state.pose.initY);
    prefs_.putFloat("initZ",     state.pose.initZ);
    prefs_.putFloat("srvSpeed",  state.gait.servoSpeedDegPerSec);
    prefs_.putFloat("swgSpeed",  state.gait.swingSpeedDegPerSec);
    prefs_.putFloat("swgDuty",   state.gait.trotSwingDuty);
    prefs_.putFloat("swgTimeMs", state.gait.swingTimeMs);
    prefs_.putInt("swgCurve",    state.gait.swingCurve);
    prefs_.putFloat("inEase",    state.gait.inputEase);
    prefs_.putFloat("stepH",     state.gait.walkStepHeight);
    prefs_.putFloat("stride",    state.gait.walkStrideLength);
    prefs_.putFloat("crpOv",     state.gait.creepOverlapPct);
    prefs_.putBool("crpCust",    state.gait.creepCustomPhases);
    prefs_.putFloat("crpP0",     state.gait.creepPhase[0]);
    prefs_.putFloat("crpP1",     state.gait.creepPhase[1]);
    prefs_.putFloat("crpP2",     state.gait.creepPhase[2]);
    prefs_.putFloat("crpP3",     state.gait.creepPhase[3]);
    prefs_.putFloat("l_coxa",    state.linkage.coxa);
    prefs_.putFloat("l_femur",   state.linkage.femur);
    prefs_.putFloat("l_tibia",   state.linkage.tibia);
    prefs_.putFloat("l_horn",    state.linkage.horn);
    prefs_.putFloat("l_rod",     state.linkage.rod);
    prefs_.putFloat("l_cowbell", state.linkage.cowbell);
    prefs_.putFloat("l_s2x",     state.linkage.s2x);
    prefs_.putFloat("l_s2y",     state.linkage.s2y);
    prefs_.putFloat("l_bodyL",   state.linkage.bodyLength);
    prefs_.putFloat("l_bodyW",   state.linkage.bodyWidth);
    prefs_.putInt("scr_page",    state.screen.page);
    prefs_.putBool("scr_flip",   state.screen.flip);
    prefs_.putBool("eye_scan",   state.screen.scanlines);
    prefs_.putInt("eye_mood",    state.screen.eyeMood);
    prefs_.putInt("eye_w",       state.screen.eyeWidth);
    prefs_.putInt("eye_h",       state.screen.eyeHeight);
    prefs_.putInt("eye_r",       state.screen.eyeRadius);
    prefs_.putInt("eye_sp",      state.screen.eyeSpacing);
    prefs_.putBool("imu_bal",    state.imu.balanceEnabled);
    prefs_.putBool("imu_push",   state.imu.pushRecoveryEnabled);
    prefs_.putFloat("imu_gain",  state.imu.balanceGain);
    prefs_.putFloat("imu_damp",  state.imu.balanceDamp);
    prefs_.putFloat("imu_pth",   state.imu.pushThreshDeg);
    prefs_.putInt("imu_rot",     state.imu.mountRot);
    prefs_.putBool("imu_flip",   state.imu.mountFlip);
    prefs_.putFloat("imu_poff",  state.imu.pitchOffsetDeg);
    prefs_.putFloat("imu_roff",  state.imu.rollOffsetDeg);
    prefs_.end();
    poseDirty_ = false;
    state.screen.saveBlinkStartMs = millis() | 1UL;
}

void ConfigStorage::saveCalibration(const RobotState &state) {
    prefs_.begin(NVS_NAMESPACE, false);
    for (int i = 0; i < NUM_LEGS; i++) {
        for (int j = 0; j < NUM_JOINTS; j++) {
            const ServoConfig &sc = state.getServoConfig(i, j);
            char key[16];
            snprintf(key, sizeof(key), "l%dj%d_off", i, j);
            prefs_.putFloat(key, sc.offset);
            snprintf(key, sizeof(key), "l%dj%d_min", i, j);
            prefs_.putInt(key, sc.minUs);
            snprintf(key, sizeof(key), "l%dj%d_max", i, j);
            prefs_.putInt(key, sc.maxUs);
            snprintf(key, sizeof(key), "l%dj%d_inv", i, j);
            prefs_.putBool(key, sc.invert);
        }
    }
    prefs_.end();
    calibDirty_ = false;
    state.screen.saveBlinkStartMs = millis() | 1UL;
}

void ConfigStorage::saveBinding(const RobotState &state) {
    prefs_.begin(NVS_NAMESPACE, false);
    prefs_.putString("boundCtrl", state.binding.boundControllerId);
    prefs_.end();
    state.screen.saveBlinkStartMs = millis() | 1UL;
}

void ConfigStorage::clearAll() {
    prefs_.begin(NVS_NAMESPACE, false);
    prefs_.clear();
    prefs_.end();
    poseDirty_  = false;
    calibDirty_ = false;
}

void ConfigStorage::markPoseDirty(unsigned long nowMs) {
    poseDirty_    = true;
    lastChangeMs_ = nowMs;
}

void ConfigStorage::markCalibDirty(unsigned long nowMs) {
    calibDirty_   = true;
    lastChangeMs_ = nowMs;
}

void ConfigStorage::pollAutoSave(const RobotState &state, unsigned long nowMs) {
    if ((poseDirty_ || calibDirty_) &&
        (long)(nowMs - lastChangeMs_) >= (long)AUTOSAVE_DEBOUNCE_MS) {
        if (poseDirty_)  savePose(state);
        if (calibDirty_) saveCalibration(state);
    }
}
