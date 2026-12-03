#pragma once

#include "robot_types.h"
#include <Preferences.h>

class ConfigStorage {
public:
    void load(RobotState &state);
    void savePose(const RobotState &state);
    void saveCalibration(const RobotState &state);
    void saveBinding(const RobotState &state);
    void clearAll();

    void markPoseDirty(unsigned long nowMs);
    void markCalibDirty(unsigned long nowMs);
    void pollAutoSave(const RobotState &state, unsigned long nowMs);

private:
    static constexpr const char *NVS_NAMESPACE = "askalbot";
    static constexpr unsigned long AUTOSAVE_DEBOUNCE_MS = 1500;

    Preferences prefs_;
    volatile bool poseDirty_  = false;
    volatile bool calibDirty_ = false;
    unsigned long lastChangeMs_ = 0;
};
