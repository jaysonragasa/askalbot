#include "kinematics.h"

namespace Kinematics {

static inline float clampf(float v, float lo, float hi) {
    return v < lo ? lo : (v > hi ? hi : v);
}

void calc3DOF_IK(const LinkageConfig &lnk, float x, float y, float z,
                 float &coxaRad, float &femurRad, float &tibiaRad) {
    // 1. Coxa Angle in Y-Z plane
    float L_yz = sqrtf(y * y + z * z);
    float L_p = sqrtf(fmaxf(1.0f, L_yz * L_yz - lnk.coxa * lnk.coxa));
    float alpha_coxa = atan2f(y, -z);
    float beta_coxa = atan2f(lnk.coxa, L_p);
    coxaRad = alpha_coxa - beta_coxa;

    // 2. Tibia Angle
    float D_squared = x * x + L_p * L_p;
    float D = sqrtf(fmaxf(1.0f, D_squared));
    float cos_tibia = (D_squared - lnk.femur * lnk.femur - lnk.tibia * lnk.tibia) /
                      (2.0f * lnk.femur * lnk.tibia);
    cos_tibia = clampf(cos_tibia, -1.0f, 1.0f);
    tibiaRad = -acosf(cos_tibia);

    // 3. Femur Angle
    float alpha_femur = atan2f(x, L_p);
    float cos_femur = (lnk.femur * lnk.femur + D_squared - lnk.tibia * lnk.tibia) /
                      (2.0f * lnk.femur * D);
    cos_femur = clampf(cos_femur, -1.0f, 1.0f);
    float beta_femur = acosf(cos_femur);
    femurRad = alpha_femur + beta_femur;
}

LegAngles solveLegIK(const LinkageConfig &lnk, float footX, float footY,
                     bool kneeForward, bool hornSidePositive) {
    LegAngles result = {0.0f, 0.0f, false};

    // --- STAGE 1: Femur & Tibia ---
    float D = sqrtf(footX * footX + footY * footY);
    if (D < 1.0f) {
        footY = -80.0f;
        D = 80.0f;
    }

    // Clamp D smoothly to physical reach envelope instead of freezing when slightly out of bounds
    const float minReachD = fabsf(lnk.femur - lnk.tibia) + 0.5f;
    const float maxReachD = (lnk.femur + lnk.tibia) - 0.5f;
    if (D > maxReachD || D < minReachD) {
        float clampedD = clampf(D, minReachD, maxReachD);
        float scale = clampedD / D;
        footX *= scale;
        footY *= scale;
        D = clampedD;
    }

    float alpha = atan2f(footY, footX);
    float cosBeta = (lnk.femur * lnk.femur + D * D - lnk.tibia * lnk.tibia) /
                    (2.0f * lnk.femur * D);
    cosBeta = clampf(cosBeta, -1.0f, 1.0f);
    float beta = acosf(cosBeta);

    // World angle of Femur (Bottom Servo)
    float theta_f = kneeForward ? (alpha + beta) : (alpha - beta);

    // Knee coordinates
    float Kx = lnk.femur * cosf(theta_f);
    float Ky = lnk.femur * sinf(theta_f);

    // World angle of Tibia
    float theta_t = atan2f(footY - Ky, footX - Kx);

    // --- STAGE 2: Four-Bar Linkage ---
    // Cowbell pin coordinates (extending 180 deg opposite the foot across the knee)
    float Cx = Kx - lnk.cowbell * cosf(theta_t);
    float Cy = Ky - lnk.cowbell * sinf(theta_t);

    // Vector from Top Servo (S2) to Cowbell Pin (C)
    float dx = Cx - lnk.s2x;
    float dy = Cy - lnk.s2y;
    float d = sqrtf(dx * dx + dy * dy);
    if (d < 1.0f) return result;

    // Clamp 4-bar pushrod+horn distance to avoid linkage lockup at extreme pitch/roll/Z
    const float minRodD = fabsf(lnk.rod - lnk.horn) + 0.5f;
    const float maxRodD = (lnk.horn + lnk.rod) - 0.5f;
    d = clampf(d, minRodD, maxRodD);

    float gamma = atan2f(dy, dx);
    float cosPhi = (lnk.horn * lnk.horn + d * d - lnk.rod * lnk.rod) /
                   (2.0f * lnk.horn * d);
    cosPhi = clampf(cosPhi, -1.0f, 1.0f);
    float phi = acosf(cosPhi);

    // World angle of Top Servo Horn
    float theta_h = hornSidePositive ? (gamma + phi) : (gamma - phi);

    result.bottomServoDeg = radToDeg(theta_f);
    result.topServoDeg    = radToDeg(theta_h);
    result.reachable      = true;

    return result;
}

bool calculateIK(const LinkageConfig &lnk, LinkageType linkageType,
                 LegDegreesOfFreedom dof, float x, float y, float z,
                 float &coxaDeg, float &femurDeg, float &tibiaDeg) {
    if (linkageType == LINKAGE_PARALLEL) {
        // 1. Solve 3DOF Coxa Roll in the Y-Z plane
        float L_yz = sqrtf(y * y + z * z);
        float L_p = sqrtf(fmaxf(1.0f, L_yz * L_yz - lnk.coxa * lnk.coxa));
        float alpha_coxa = atan2f(y, -z);
        float beta_coxa = atan2f(lnk.coxa, L_p);
        float coxa_deg = radToDeg(alpha_coxa - beta_coxa);

        // 2. Solve 4-Bar Parallel Linkage in the rotated leg plane (-x, -L_p)
        LegAngles angles = solveLegIK(lnk, -x, -L_p, true, true);
        if (angles.reachable) {
            coxaDeg = (dof == DOF_3) ? (90.0f + coxa_deg) : 90.0f;
            // At 90-deg Servo Zero:
            // - Femur points straight down (6 o'clock, -90 deg in solveLegIK) -> 180 + bottomServoDeg
            // - Tibia horn points at 1:30 (+45 deg up-right in solveLegIK)    -> 45 + topServoDeg
            femurDeg = 180.0f + angles.bottomServoDeg;
            tibiaDeg = 45.0f + angles.topServoDeg;
            return true;
        }
        return false;
    }

    // Classic Serial Linkage fallback:
    float coxaRad = 0.0f, femurRad = 0.0f, tibiaRad = 0.0f;
    if (dof == DOF_3) {
        calc3DOF_IK(lnk, -x, y, z, coxaRad, femurRad, tibiaRad);
    }
    coxaDeg  = 90.0f + radToDeg(coxaRad);
    femurDeg = 90.0f + radToDeg(femurRad);
    tibiaDeg = 90.0f + radToDeg(tibiaRad);
    return true;
}

} // namespace Kinematics
