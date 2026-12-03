#pragma once

#include "robot_types.h"

namespace Kinematics {

// 3-DOF Serial Linkage Math (Coxa, Femur, Tibia) — returns radians
void calc3DOF_IK(const LinkageConfig &lnk, float x, float y, float z,
                 float &coxaRad, float &femurRad, float &tibiaRad);

// 2D 4-Bar Parallel Linkage Solver (Femur & Tibia Plane) — returns world degrees
LegAngles solveLegIK(const LinkageConfig &lnk, float footX, float footY,
                     bool kneeForward = true, bool hornSidePositive = true);

// Converts 3D foot coordinate (x, y, z) in mm into servo target angles (deg, 90 = ZERO)
bool calculateIK(const LinkageConfig &lnk, LinkageType linkageType,
                 LegDegreesOfFreedom dof, float x, float y, float z,
                 float &coxaDeg, float &femurDeg, float &tibiaDeg);

} // namespace Kinematics
