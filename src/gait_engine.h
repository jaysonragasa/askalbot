#pragma once

#include "robot_types.h"

class GaitEngine {
public:
    // Evaluates normalized swing arch progress s in [0..1] into horizontal sHoriz and vertical zArch
    static void evalSwingCurve(int curveIdx, float s, float &sHoriz, float &zArch);

    // Advances gait phase, applies pitch/roll & trajectories, solves IK into state.servoRuntime target angles
    void update(RobotState &state, float dtSec);

private:
    void applyInputEasing(ControlInput &in, float inputEase);
};
