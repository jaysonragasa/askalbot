#include "index_html.h"
#include "secrets.h"
#include <Adafruit_GFX.h>
#include <Adafruit_PWMServoDriver.h>
#include <Adafruit_SSD1306.h>
#include <Arduino.h>
#include <ArduinoOTA.h>
#include <ESPmDNS.h>
#include <Preferences.h>
#include <WebServer.h>
#include <WiFi.h>
#include <Wire.h>
#include <math.h>

#pragma region VARS
// WiFi credentials are defined in src/secrets.h (gitignored; see src/secrets.h.example)
String activeIpStr = "0.0.0.0";

WebServer server(80);
Preferences prefs;

// Separate or Shared Hardware I2C Buses on ESP32-S3 SuperMini:
// - Set OLED pins to (6, 7) for old hardware (shared Wire bus with PCA9685)
// - Set OLED pins to (4, 5) for new hardware (dedicated Wire1 bus on Core 0)
const int PCA_SDA_PIN  = 6;
const int PCA_SCL_PIN  = 7;
// - Bus 1 (Wire1): SSD1306 OLED Display on pins 4 (SDA) and 5 (SCL) [Core 0]
const int OLED_SDA_PIN = 4;
const int OLED_SCL_PIN = 5;

const bool SHARED_I2C_BUS = (PCA_SDA_PIN == OLED_SDA_PIN && PCA_SCL_PIN == OLED_SCL_PIN);
TwoWire &oledWire = SHARED_I2C_BUS ? Wire : Wire1;

TaskHandle_t lcdTaskHandle = NULL;

// PWM Motor Controller setup (default I2C address 0x40 on Wire / Bus 0)
Adafruit_PWMServoDriver pwm = Adafruit_PWMServoDriver(0x40, Wire);
bool pcaConnected = false;

// Analog servos typically run at 50 updates per second (50 Hz)
#define SERVO_FREQ 50

// OLED display setup (I2C address 0x3C, automatically uses Wire when shared or Wire1 when separate)
#define SCREEN_WIDTH 128
#define SCREEN_HEIGHT 64
#define OLED_RESET -1
Adafruit_SSD1306 display(SCREEN_WIDTH, SCREEN_HEIGHT, &oledWire, OLED_RESET, 400000UL, 400000UL);
bool oledConnected = false;
volatile bool oledFrameReady = false;
SemaphoreHandle_t oledBufferMutex = NULL;

// Robot Body & Configurable 3DOF 4-Bar Linkage Dimensions (mm)
const float BODY_LENGTH = 243.0f; // Front-to-rear hip distance
const float BODY_WIDTH  = 133.2f; // Left-to-right hip distance

float L_COXA    = 26.53f; // Length of the shoulder joint sideways
float L_FEMUR   = 80.0f;  // Upper leg (Femur)
float L_TIBIA   = 88.0f;  // Lower leg (Tibia)
float L_HORN    = 26.0f;  // Tibia servo horn radius
float L_ROD     = 100.0f; // Pushrod length
float L_COWBELL = 45.1f;  // Cowbell length extending straight behind knee
float S2_X      = 20.0f;  // Top servo X offset
float S2_Y      = 20.0f;  // Top servo Y offset
#pragma endregion

#pragma region DATA STRUCTURES
enum LegDegreesOfFreedom {
    DOF_1,
    DOF_2,
    DOF_3
};
LegDegreesOfFreedom currentDOF = DOF_3;

enum LinkageType {
    LINKAGE_SERIAL,
    LINKAGE_PARALLEL
};
LinkageType currentLinkage = LINKAGE_PARALLEL;

enum RobotMode {
    MODE_STAND,
    MODE_WALK,
    MODE_TROT,
    MODE_SLEEP,
    MODE_CALIB
};
volatile RobotMode currentMode = MODE_TROT;
volatile RobotMode lastActiveGait = MODE_TROT;
volatile bool stepInPlace = false;

/*
 * ServoConfig holds the calibration data for a single physical motor.
 * - minUs / maxUs: Pulse lengths (in microseconds) mapping to 0 and 180 degrees.
 * - offset: Adds positive or negative degrees relative to our 90-degree ZERO reference.
 * - invert: Flips the motor direction around 90 degrees (180 - angle).
 */
struct ServoConfig {
    uint8_t pin;
    int minUs;
    int maxUs;
    float offset;
    bool invert;
};

struct LegConfig {
    ServoConfig coxa;
    ServoConfig femur;
    ServoConfig tibia;
};

struct LegAngles {
    float bottomServoDeg; // Femur angle
    float topServoDeg;    // Tibia horn angle
    bool reachable;       // False if target is out of bounds or linkage binds
};

/*
 * ServoRuntime tracks the estimated real-time position of each MG996R servo
 * so we never exceed its physical travel speed at 6V.
 */
struct ServoRuntime {
    float currentAngle; // Current slewed angle (deg, 90 = ZERO)
    float targetAngle;  // Desired target angle from IK (deg, 90 = ZERO)
    int lastPulseUs;    // Last microsecond pulse sent to PCA9685
    bool moving;        // True if |targetAngle - currentAngle| > 0.15 deg
};
#pragma endregion

#pragma region SERVO CONFIGURATION
// 4 Legs x 3 Servos = 12 MG996R Servos
// Grouped by 4-channel header blocks on the PCA9685 (spare pins: 3, 7, 11, 15)
// Left legs (0=FL, 2=RL) have invert=true; Right legs (1=FR, 3=RR) have invert=false
LegConfig legs[4] = {
    // Leg 0: Front-Left (PCA9685 pins 8, 9, 10)
    {
        {8,  500, 2500, 0.0f, false}, // Coxa
        {9,  500, 2500, 0.0f, false}, // Femur
        {10, 500, 2590, 0.0f, false}  // Tibia
    },
    // Leg 1: Front-Right (PCA9685 pins 0, 1, 2)
    {
        {0,  500, 2500, 0.0f, false}, // Coxa
        {1,  500, 2500, 0.0f, false}, // Femur
        {2,  500, 2500, 0.0f, false}  // Tibia
    },
    // Leg 2: Rear-Left (PCA9685 pins 12, 13, 14)
    {
        {12, 500, 2500, 0.0f, false}, // Coxa
        {13, 500, 2500, 0.0f, false}, // Femur
        {14, 500, 2500, 0.0f, false}  // Tibia
    },
    // Leg 3: Rear-Right (PCA9685 pins 4, 5, 6)
    {
        {4,  500, 2500, 0.0f, false}, // Coxa
        {5,  500, 2500, 0.0f, false}, // Femur
        {6,  500, 2500, 0.0f, false}  // Tibia
    }
};

// Runtime tracking for all 12 servos (initialized to 90 deg ZERO)
ServoRuntime servoRuntime[4][3];
float calibAngle[4][3];   // Per-servo test angle (0..180 deg, default 90 deg) in Calibration mode
bool calibIgnoreOffset[4][3]; // True when testing raw 0..180 deg Test Angle (ignores offset)
volatile bool anyServoMoving = false;
bool forceServoRefresh = true;
#pragma endregion

#pragma region STATE WIDE VARS
// Configurable Initial Stand Pose (fed into 3DOF IK, matched to L_COXA=26.53, L_FEMUR=80, L_TIBIA=88)
// initX = 15mm places the Tibia horn at ~152 deg instead of 173 deg, giving ~30 deg more downward Tibia travel!
float initX = 15.0f;
float initY = L_COXA;   // 26.53mm = 90 deg neutral Coxa
float initZ = -95.0f;   // Standing height within [0..180] deg horn travel from 3 o'clock zero

// Sleep Pose direct servo target angles (90 deg = ZERO reference)
// - sleepFemurDeg = 145 deg: keeps Femur tucked nicely while clearing the Tibia horn safely
// - sleepTibiaDeg = 25 deg : rotates Tibia horn 20 deg further CW toward 3 o'clock (zero 4-bar bind)
const float sleepCoxaDeg  = 90.0f;
const float sleepFemurDeg = 145.0f;
const float sleepTibiaDeg = 45.0f;

// Split Travel Speeds & Easing:
// - servoSpeedDegPerSec: Forward/Backward ground-push (Stance) speed
// - swingSpeedDegPerSec: Fast foot lift & arch (Swing) recovery speed for quick balance
// - trotSwingDuty: Max fraction of trot cycle spent arching in the air (0.20..0.50; <0.50 adds 4-foot ground overlap)
// - swingTimeMs: Fixed real-world air time (ms) from lift-off to touchdown — stays constant even at low throttle!
// - swingCurve: 0=Linear (Off), 1=Smoothstep, 2=Sine In-Out, 3=Quintic (Snap), 4=Cycloid (MIT/Spot)
// - inputEase: Joystick & attitude smoothing (0.0 = instant/off .. 1.0 = ultra-smooth ramp)
float servoSpeedDegPerSec = 300.0f;
float swingSpeedDegPerSec = 450.0f;
float trotSwingDuty       = 0.35f;
float swingTimeMs         = 200.0f;
int   swingCurve          = 1;
float inputEase           = 0.45f;
bool  legInSwing[4]       = {false, false, false, false};
bool  gaitCurrentlyWalking = false;

// Smoothed runtime joystick/attitude values (for input easing)
float smoothFwd    = 0.0f;
float smoothTurn   = 0.0f;
float smoothStrafe = 0.0f;
float smoothPitch  = 0.0f;
float smoothRoll   = 0.0f;

// Walk Gait Parameters
float walkStepHeight   = 20.0f; // mm foot lift height
float walkStrideLength = 28.0f; // mm full stride travel
float gaitPhase        = 0.0f;  // Normalized [0.0 .. 1.0) cycle phase

// Web UI / Handheld Controller Inputs (Normalized -1.0 to +1.0)
volatile float joyFwd    = 0.0f; // Left Joystick Y: +1 Forward, -1 Backward
volatile float joyTurn   = 0.0f; // Left Joystick X (TURN mode): -1 Turn Left, +1 Turn Right
volatile float joyStrafe = 0.0f; // Left Joystick X (STRAFE mode): -1 Strafe Left, +1 Strafe Right
volatile float joyPitch  = 0.0f; // Right Joystick Y: +1 Pitch Up (Head Up/Tail Down), -1 Pitch Down
volatile float joyRoll   = 0.0f; // Right Joystick X: -1 Roll Left (Left Down/Right Up), +1 Roll Right

// Controller Heartbeat & Dead-Man's Switch Watchdog
volatile unsigned long lastControllerHeartbeatMs = 0;
volatile bool controllerConnected = false;
const unsigned long CONTROLLER_TIMEOUT_MS = 2500; // 2.5s without heartbeat -> Emergency Stop & STAND

void touchControllerHeartbeat() {
    lastControllerHeartbeatMs = millis();
    controllerConnected = true;
}

void triggerEmergencyStopToStand() {
    joyFwd       = 0.0f;
    joyTurn      = 0.0f;
    joyStrafe    = 0.0f;
    joyPitch     = 0.0f;
    joyRoll      = 0.0f;
    smoothFwd    = 0.0f;
    smoothTurn   = 0.0f;
    smoothStrafe = 0.0f;
    smoothPitch  = 0.0f;
    smoothRoll   = 0.0f;
    stepInPlace  = false;
    currentMode  = MODE_STAND;
}

// Fixed 50Hz Kinematics & Servo Control Timing
unsigned long lastUpdateMs = 0;
const int updateIntervalMs = 20; // 20ms = 50Hz

// Loop Profiling & Telemetry (Shared with Core 0 OLED Task)
unsigned long lastHzUpdateMs = 0;
int loopCounter = 0;
volatile float loopHz = 0.0f;
volatile float loopTimeMs = 0.0f;

bool isOTAUpdating = false;
#pragma endregion

#pragma region METHOD HELPERS
float RadToDeg(float rad) {
    return rad * (180.0f / (float)M_PI);
}

float DegToRad(float deg) {
    return deg * ((float)M_PI / 180.0f);
}

const char *modeToString(RobotMode m) {
    switch (m) {
        case MODE_STAND: return "STAND";
        case MODE_WALK:  return "WALK";
        case MODE_TROT:  return "TROT";
        case MODE_SLEEP: return "SLEEP";
        case MODE_CALIB: return "CALIB";
        default:         return "STAND";
    }
}

ServoConfig &getServoConfig(int legIdx, int jointIdx) {
    if (jointIdx == 0) return legs[legIdx].coxa;
    if (jointIdx == 1) return legs[legIdx].femur;
    return legs[legIdx].tibia;
}
#pragma endregion

#pragma region NVS PERSISTENCE
volatile bool nvsPoseDirty = false;
volatile bool nvsCalibDirty = false;
unsigned long lastConfigChangeMs = 0;

void loadSavedConfig() {
    // Open NVS in READ-ONLY mode on boot to load all saved pose & calibration settings
    if (!prefs.begin("askalbot", true)) {
        return;
    }

    initX = prefs.getFloat("initX", initX);
    initY = prefs.getFloat("initY", initY);
    initZ = prefs.getFloat("initZ", initZ);
    servoSpeedDegPerSec = prefs.getFloat("srvSpeed", servoSpeedDegPerSec);
    swingSpeedDegPerSec = prefs.getFloat("swgSpeed", swingSpeedDegPerSec);
    trotSwingDuty       = prefs.getFloat("swgDuty", trotSwingDuty);
    swingTimeMs         = prefs.getFloat("swgTimeMs", swingTimeMs);
    swingCurve          = prefs.getInt("swgCurve", swingCurve);
    inputEase           = prefs.getFloat("inEase", inputEase);
    walkStepHeight = prefs.getFloat("stepH", walkStepHeight);
    walkStrideLength = prefs.getFloat("stride", walkStrideLength);

    // Load 4-bar linkage dimensions
    L_COXA    = prefs.getFloat("l_coxa", L_COXA);
    L_FEMUR   = prefs.getFloat("l_femur", L_FEMUR);
    L_TIBIA   = prefs.getFloat("l_tibia", L_TIBIA);
    L_HORN    = prefs.getFloat("l_horn", L_HORN);
    L_ROD     = prefs.getFloat("l_rod", L_ROD);
    L_COWBELL = prefs.getFloat("l_cowbell", L_COWBELL);
    S2_X      = prefs.getFloat("l_s2x", S2_X);
    S2_Y      = prefs.getFloat("l_s2y", S2_Y);

    for (int i = 0; i < 4; i++) {
        for (int j = 0; j < 3; j++) {
            ServoConfig &sc = getServoConfig(i, j);
            char key[16];
            snprintf(key, sizeof(key), "l%dj%d_off", i, j);
            sc.offset = prefs.getFloat(key, sc.offset);
            snprintf(key, sizeof(key), "l%dj%d_min", i, j);
            sc.minUs = prefs.getInt(key, sc.minUs);
            snprintf(key, sizeof(key), "l%dj%d_max", i, j);
            sc.maxUs = prefs.getInt(key, sc.maxUs);
            snprintf(key, sizeof(key), "l%dj%d_inv", i, j);
            sc.invert = prefs.getBool(key, sc.invert);
        }
    }
    prefs.end();
}

void savePoseToNVS() {
    prefs.begin("askalbot", false);
    prefs.putFloat("initX", initX);
    prefs.putFloat("initY", initY);
    prefs.putFloat("initZ", initZ);
    prefs.putFloat("srvSpeed", servoSpeedDegPerSec);
    prefs.putFloat("swgSpeed", swingSpeedDegPerSec);
    prefs.putFloat("swgDuty", trotSwingDuty);
    prefs.putFloat("swgTimeMs", swingTimeMs);
    prefs.putInt("swgCurve", swingCurve);
    prefs.putFloat("inEase", inputEase);
    prefs.putFloat("stepH", walkStepHeight);
    prefs.putFloat("stride", walkStrideLength);
    prefs.putFloat("l_coxa", L_COXA);
    prefs.putFloat("l_femur", L_FEMUR);
    prefs.putFloat("l_tibia", L_TIBIA);
    prefs.putFloat("l_horn", L_HORN);
    prefs.putFloat("l_rod", L_ROD);
    prefs.putFloat("l_cowbell", L_COWBELL);
    prefs.putFloat("l_s2x", S2_X);
    prefs.putFloat("l_s2y", S2_Y);
    prefs.end();
    nvsPoseDirty = false;
}

void saveCalibrationToNVS() {
    prefs.begin("askalbot", false);
    for (int i = 0; i < 4; i++) {
        for (int j = 0; j < 3; j++) {
            ServoConfig &sc = getServoConfig(i, j);
            char key[16];
            snprintf(key, sizeof(key), "l%dj%d_off", i, j);
            prefs.putFloat(key, sc.offset);
            snprintf(key, sizeof(key), "l%dj%d_min", i, j);
            prefs.putInt(key, sc.minUs);
            snprintf(key, sizeof(key), "l%dj%d_max", i, j);
            prefs.putInt(key, sc.maxUs);
            snprintf(key, sizeof(key), "l%dj%d_inv", i, j);
            prefs.putBool(key, sc.invert);
        }
    }
    prefs.end();
    nvsCalibDirty = false;
}
#pragma endregion

#pragma region HARDWARE CONTROLS
/*
 * setAngle takes a slewed servo angle (where 90 deg is our ZERO reference),
 * applies the calibration offset, clamps to [0, 180], applies mirror inversion,
 * and writes the pulse width in microseconds to the PCA9685 over I2C.
 */
void setAngle(const ServoConfig &servo, float angle, int legIndex, int jointIndex, bool applyOffset = true) {
    // 1. Apply manual tuning offset around 90-deg ZERO (skipped when testing raw 0..180 Test Angle)
    float desiredAngle = applyOffset ? (angle + servo.offset) : angle;

    // 2. Invert direction if this motor is mounted mirrored (flips symmetrically around 90 deg)
    if (servo.invert) {
        desiredAngle = 180.0f - desiredAngle;
    }

    // 3. Convert angle into pulse timing (Microseconds) and strictly constrain between minUs and maxUs
    // Mapping before clamping allows full physical travel up to the calibrated minUs/maxUs endpoints
    int pulseUs = (int)(desiredAngle * (servo.maxUs - servo.minUs) / 180.0f + servo.minUs);
    pulseUs = constrain(pulseUs, servo.minUs, servo.maxUs);

    // 4. Only write over I2C if the pulse width actually changed (or force refresh requested)
    if (!forceServoRefresh && servoRuntime[legIndex][jointIndex].lastPulseUs == pulseUs) {
        return;
    }

    // 5. Write to PCA9685 over I2C using write-only setPWM() instead of writeMicroseconds()
    // (writeMicroseconds() performs an I2C readPrescale() read on every call, causing 600 I2C reads/sec during throttle!)
    if (pcaConnected) {
        uint16_t offTick = (uint16_t)constrain((pulseUs * 4096L) / 20000L, 0L, 4095L);
        pwm.setPWM(servo.pin, 0, offTick);
        servoRuntime[legIndex][jointIndex].lastPulseUs = pulseUs;
    } else {
        servoRuntime[legIndex][jointIndex].lastPulseUs = pulseUs;
    }
}

/*
 * stepServosWithSpeedLimit advances each servo's currentAngle toward targetAngle
 * respecting separate Swing (fast arch recovery) and Stance (ground push) speeds.
 */
void stepServosWithSpeedLimit(float dtSec) {
    bool movingNow = false;

    for (int i = 0; i < 4; i++) {
        // Use gentle 140 deg/s speed for SLEEP and stationary STAND transitions (smooth wake-up & posture shifts),
        // fast swingSpeedDegPerSec when a leg is lifted in the air, and servoSpeedDegPerSec when pushing on the ground.
        bool gentlePoseTransition = (currentMode == MODE_SLEEP) ||
                                    ((currentMode == MODE_STAND || currentMode == MODE_TROT || currentMode == MODE_WALK) && !gaitCurrentlyWalking);
        float effectiveSpeed = gentlePoseTransition
                                   ? fminf(servoSpeedDegPerSec, 140.0f)
                                   : (legInSwing[i] ? swingSpeedDegPerSec : servoSpeedDegPerSec);
        float maxStepDeg = effectiveSpeed * dtSec;

        for (int j = 0; j < 3; j++) {
            ServoRuntime &sr = servoRuntime[i][j];
            float diff = sr.targetAngle - sr.currentAngle;

            if (fabsf(diff) <= 0.15f) {
                sr.currentAngle = sr.targetAngle;
                sr.moving = false;
            } else {
                if (diff > maxStepDeg) {
                    sr.currentAngle += maxStepDeg;
                } else if (diff < -maxStepDeg) {
                    sr.currentAngle -= maxStepDeg;
                } else {
                    sr.currentAngle = sr.targetAngle;
                }
                sr.moving = true;
                movingNow = true;
            }

            bool useOffset = !(currentMode == MODE_CALIB && calibIgnoreOffset[i][j]);
            if (j == 0) setAngle(legs[i].coxa,  sr.currentAngle, i, 0, useOffset);
            if (j == 1) setAngle(legs[i].femur, sr.currentAngle, i, 1, useOffset);
            if (j == 2) setAngle(legs[i].tibia, sr.currentAngle, i, 2, useOffset);
        }
    }
    forceServoRefresh = false;
    anyServoMoving = movingNow;
}
#pragma endregion

#pragma region KINEMATICS
// ----------------------------------------------------
// 3-DOF SERIAL LINKAGE MATH (Coxa, Femur, Tibia)
// ----------------------------------------------------
void calc3DOF_IK(float x, float y, float z, float &coxa_angle,
                 float &femur_angle, float &tibia_angle) {
    // 1. Coxa Angle in Y-Z plane
    float L_yz = sqrtf(y * y + z * z);
    float L_p = sqrtf(fmaxf(1.0f, L_yz * L_yz - L_COXA * L_COXA));
    float alpha_coxa = atan2f(y, -z);
    float beta_coxa = atan2f(L_COXA, L_p);
    coxa_angle = alpha_coxa - beta_coxa;

    // 2. Tibia Angle
    float D_squared = x * x + L_p * L_p;
    float D = sqrtf(fmaxf(1.0f, D_squared));
    float cos_tibia = (D_squared - L_FEMUR * L_FEMUR - L_TIBIA * L_TIBIA) /
                      (2.0f * L_FEMUR * L_TIBIA);
    cos_tibia = constrain(cos_tibia, -1.0f, 1.0f);
    tibia_angle = -acosf(cos_tibia);

    // 3. Femur Angle
    float alpha_femur = atan2f(x, L_p);
    float cos_femur = (L_FEMUR * L_FEMUR + D_squared - L_TIBIA * L_TIBIA) /
                      (2.0f * L_FEMUR * D);
    cos_femur = constrain(cos_femur, -1.0f, 1.0f);
    float beta_femur = acosf(cos_femur);
    femur_angle = alpha_femur + beta_femur;
}

// ----------------------------------------------------
// 2D 4-BAR PARALLEL LINKAGE SOLVER (Femur & Tibia Plane)
// ----------------------------------------------------
LegAngles solveLegIK(float footX, float footY, bool kneeForward = true, bool hornSidePositive = true) {
    LegAngles result = {0.0f, 0.0f, false};

    // --- STAGE 1: Femur & Tibia ---
    float D = sqrtf(footX * footX + footY * footY);
    if (D < 1.0f) {
        footY = -80.0f;
        D = 80.0f;
    }

    // Clamp D smoothly to physical reach envelope instead of freezing the leg when slightly out of bounds
    const float minReachD = fabsf(L_FEMUR - L_TIBIA) + 0.5f;
    const float maxReachD = (L_FEMUR + L_TIBIA) - 0.5f;
    if (D > maxReachD || D < minReachD) {
        float clampedD = constrain(D, minReachD, maxReachD);
        float scale = clampedD / D;
        footX *= scale;
        footY *= scale;
        D = clampedD;
    }

    float alpha = atan2f(footY, footX);
    float cosBeta = (L_FEMUR * L_FEMUR + D * D - L_TIBIA * L_TIBIA) / (2.0f * L_FEMUR * D);
    cosBeta = fmaxf(-1.0f, fminf(1.0f, cosBeta));
    float beta = acosf(cosBeta);

    // World angle of Femur (Bottom Servo)
    float theta_f = kneeForward ? (alpha + beta) : (alpha - beta);

    // Knee coordinates
    float Kx = L_FEMUR * cosf(theta_f);
    float Ky = L_FEMUR * sinf(theta_f);

    // World angle of Tibia
    float theta_t = atan2f(footY - Ky, footX - Kx);

    // --- STAGE 2: Four-Bar Linkage ---
    // Cowbell pin coordinates (extending 180 deg opposite the foot across the knee)
    float Cx = Kx - L_COWBELL * cosf(theta_t);
    float Cy = Ky - L_COWBELL * sinf(theta_t);

    // Vector from Top Servo (S2) to Cowbell Pin (C)
    float dx = Cx - S2_X;
    float dy = Cy - S2_Y;
    float d = sqrtf(dx * dx + dy * dy);
    if (d < 1.0f) return result;

    // Clamp 4-bar pushrod+horn distance to avoid linkage lockup at extreme pitch/roll/Z
    const float minRodD = fabsf(L_ROD - L_HORN) + 0.5f;
    const float maxRodD = (L_HORN + L_ROD) - 0.5f;
    d = constrain(d, minRodD, maxRodD);

    float gamma = atan2f(dy, dx);
    float cosPhi = (L_HORN * L_HORN + d * d - L_ROD * L_ROD) / (2.0f * L_HORN * d);
    cosPhi = fmaxf(-1.0f, fminf(1.0f, cosPhi));
    float phi = acosf(cosPhi);

    // World angle of Top Servo Horn
    float theta_h = hornSidePositive ? (gamma + phi) : (gamma - phi);

    result.bottomServoDeg = theta_f * (180.0f / (float)M_PI);
    result.topServoDeg    = theta_h * (180.0f / (float)M_PI);
    result.reachable      = true;

    return result;
}

/*
 * calculateIK converts an (x, y, z) 3D foot coordinate into target angles
 * for Coxa, Femur, and Tibia (centered around 90 deg ZERO reference).
 */
bool calculateIK(float x, float y, float z, float &coxa_angle,
                 float &femur_angle, float &tibia_angle) {
    if (currentLinkage == LINKAGE_PARALLEL) {
        // 1. Solve 3DOF Coxa Roll in the Y-Z plane
        float L_yz = sqrtf(y * y + z * z);
        float L_p = sqrtf(fmaxf(1.0f, L_yz * L_yz - L_COXA * L_COXA));
        float alpha_coxa = atan2f(y, -z);
        float beta_coxa = atan2f(L_COXA, L_p);
        float coxa_deg = RadToDeg(alpha_coxa - beta_coxa);

        // 2. Solve 4-Bar Parallel Linkage in the rotated leg plane (-x, -L_p)
        LegAngles angles = solveLegIK(-x, -L_p, true, true);
        if (angles.reachable) {
            coxa_angle  = (currentDOF == DOF_3) ? (90.0f + coxa_deg) : 90.0f;
            // At 90-deg Servo Zero:
            // - Femur points straight down (6 o'clock, -90 deg in solveLegIK) -> 90 + (bottomServoDeg - (-90)) = 180 + bottomServoDeg
            // - Tibia horn points at 1:30 (+45 deg up-right in solveLegIK) -> 90 + (topServoDeg - 45) = 45 + topServoDeg
            //   (0 deg = 4:30 [-45°], 45 deg = 3:00 [0°], 90 deg = 1:30 [+45°], 135 deg = 12:00 [+90°], 180 deg = 10:30 [+135°])
            femur_angle = 180.0f + angles.bottomServoDeg;
            tibia_angle = 45.0f + angles.topServoDeg;
            return true;
        }
        return false;
    }

    // Classic Serial Linkage fallback:
    x = -x;
    if (currentDOF == DOF_3) {
        calc3DOF_IK(x, y, z, coxa_angle, femur_angle, tibia_angle);
    }
    coxa_angle  = 90.0f + RadToDeg(coxa_angle);
    femur_angle = 90.0f + RadToDeg(femur_angle);
    tibia_angle = 90.0f + RadToDeg(tibia_angle);
    return true;
}
#pragma endregion

#pragma region POSE AND GAIT ENGINE
// 4-Beat Walk Gait Phase Offsets (FL=0, FR=1, RL=2, RR=3)
// Order: FL (0.00) -> RR (0.25) -> FR (0.50) -> RL (0.75) keeps 3 legs supporting at all times (25% swing / 75% stance)
const float walkPhaseOffset[4] = {0.00f, 0.50f, 0.75f, 0.25f};

// 2-Beat Diagonal Trot Gait Phase Offsets (FL=0, FR=1, RL=2, RR=3)
// Diagonal Pair A: FL (0.00) + RR (0.00) | Diagonal Pair B: FR (0.50) + RL (0.50) (50% swing / 50% stance)
const float trotPhaseOffset[4] = {0.00f, 0.50f, 0.50f, 0.00f};

void updateRobotKinematics(float dtSec) {
    // 1. Calibration Mode (Each servo follows its individual 0..180 deg test slider, default 90 deg)
    if (currentMode == MODE_CALIB) {
        gaitCurrentlyWalking = false;
        for (int i = 0; i < 4; i++) {
            for (int j = 0; j < 3; j++) {
                servoRuntime[i][j].targetAngle = calibAngle[i][j];
            }
        }
        return;
    }

    // 2. Sleep Pose Mode (Direct safe servo parking angles — respects each servo's offset & invert)
    if (currentMode == MODE_SLEEP) {
        gaitCurrentlyWalking = false;
        for (int i = 0; i < 4; i++) {
            legInSwing[i] = false;
            servoRuntime[i][0].targetAngle = sleepCoxaDeg;
            servoRuntime[i][1].targetAngle = sleepFemurDeg;
            servoRuntime[i][2].targetAngle = sleepTibiaDeg;
        }
        return;
    }

    // 3. Apply Optional Input & Attitude Easing (Low-Pass Exponential Ramp)
    float easeAlpha = 1.0f - constrain(inputEase, 0.0f, 1.0f) * 0.88f;
    smoothFwd    += (joyFwd    - smoothFwd)    * easeAlpha;
    smoothTurn   += (joyTurn   - smoothTurn)   * easeAlpha;
    smoothStrafe += (joyStrafe - smoothStrafe) * easeAlpha;
    smoothPitch  += (joyPitch  - smoothPitch)  * easeAlpha;
    smoothRoll   += (joyRoll   - smoothRoll)   * easeAlpha;
    if (fabsf(smoothFwd)    < 0.005f && fabsf(joyFwd)    < 0.005f) smoothFwd    = 0.0f;
    if (fabsf(smoothTurn)   < 0.005f && fabsf(joyTurn)   < 0.005f) smoothTurn   = 0.0f;
    if (fabsf(smoothStrafe) < 0.005f && fabsf(joyStrafe) < 0.005f) smoothStrafe = 0.0f;
    if (fabsf(smoothPitch)  < 0.005f && fabsf(joyPitch)  < 0.005f) smoothPitch  = 0.0f;
    if (fabsf(smoothRoll)   < 0.005f && fabsf(joyRoll)   < 0.005f) smoothRoll   = 0.0f;

    // Compute Body Attitude Offsets from Right Joystick (Pitch & Roll)
    // Max pitch/roll angle = +/- 15 degrees
    float pitchRad = DegToRad(smoothPitch * 15.0f);
    float rollRad  = DegToRad(smoothRoll * 15.0f);

    // Determine if a Locomotion Gait (WALK or TROT) is active
    // Moves when Left Joystick is pushed (Fwd, Turn, or Strafe) or when "March in Place" toggle is enabled
    float moveMag = sqrtf(smoothFwd * smoothFwd + smoothTurn * smoothTurn + smoothStrafe * smoothStrafe);
    if (moveMag > 1.0f) moveMag = 1.0f;
    bool gaitAllowed = (currentMode == MODE_TROT || currentMode == MODE_WALK || currentMode == MODE_STAND);
    bool walkingActive = gaitAllowed && ((moveMag > 0.08f) || stepInPlace);
    gaitCurrentlyWalking = walkingActive;

    // Select whether we are executing TROT (2-beat diagonal, default) or WALK (4-beat crawl)
    RobotMode activeGait = (currentMode == MODE_WALK || currentMode == MODE_TROT)
                               ? (RobotMode)currentMode
                               : (RobotMode)lastActiveGait;
    bool isTrot = (activeGait == MODE_TROT);
    const float *phaseOffsets = isTrot ? trotPhaseOffset : walkPhaseOffset;
    float maxSwingDuty = isTrot ? constrain(trotSwingDuty, 0.20f, 0.50f) : 0.25f;
    float swingDuty = maxSwingDuty;

    // Advance Gait Phase with Throttle-Independent Constant Air Time (swingTimeMs)
    if (walkingActive) {
        // Scale overall step cycle frequency by stance push speed and joystick throttle
        float speedFactor = constrain(servoSpeedDegPerSec / 300.0f, 0.25f, 2.5f);
        float cmdFactor = (moveMag < 0.08f && stepInPlace) ? 0.65f : constrain(moveMag, 0.25f, 1.0f);
        float baseCycleHz = isTrot ? 1.30f : 0.85f;
        float cycleHz = baseCycleHz * speedFactor * cmdFactor;

        // Keep real-world air time (start -> end of arch) fixed at swingTimeMs regardless of throttle!
        // At low throttle, cycleHz drops so swingDuty shrinks proportionally -> foot still snaps quickly
        // through the arch and plants back down on all 4 feet instead of wobbling!
        float swingTimeSec = constrain(swingTimeMs, 80.0f, 450.0f) / 1000.0f;
        swingDuty = constrain(swingTimeSec * cycleHz, 0.06f, maxSwingDuty);

        gaitPhase += cycleHz * dtSec;
        if (gaitPhase >= 1.0f) {
            gaitPhase -= floorf(gaitPhase);
        }
    } else {
        gaitPhase = 0.0f;
    }

    // 4. Calculate target (X, Y, Z) and IK for each of the 4 legs
    for (int i = 0; i < 4; i++) {
        bool isFront = (i == 0 || i == 1);
        bool isLeft  = (i == 0 || i == 2);
        float frontSign = isFront ? 1.0f : -1.0f;
        float leftSign  = isLeft  ? 1.0f : -1.0f;

        // Start from configurable Initial Stand Pose
        float legX = initX;
        float legY = initY;
        float legZ = initZ;

        // --- Apply Pitch (Right Joystick Up/Down) ---
        // Pitch Up (joyPitch > 0) -> Head UP (Front legs extend down: Z more negative)
        //                         -> Tail DOWN (Rear legs retract up: Z less negative)
        float dzPitch = -frontSign * (BODY_LENGTH * 0.5f) * sinf(pitchRad);
        float dxPitch = -initZ * sinf(pitchRad) * 0.2f;

        // --- Apply Roll (Right Joystick Left/Right) ---
        // Roll Left (joyRoll < 0) -> Left shoulders DOWN (Left legs retract up: Z less negative)
        //                         -> Right shoulders UP (Right legs extend down: Z more negative)
        float dzRoll = leftSign * (BODY_WIDTH * 0.5f) * sinf(rollRad);
        float dyRoll = leftSign * (-smoothRoll) * 6.0f;

        legX += dxPitch;
        legY += dyRoll;
        legZ += dzPitch + dzRoll;

        // --- Apply Walk / Trot Gait Trajectory (Car-Turn Radius + Lateral Strafe) ---
        if (walkingActive) {
            float fwdCmd    = smoothFwd;
            float turnCmd   = smoothTurn;
            float strafeCmd = smoothStrafe;

            // 1. Longitudinal Stride (Car-like turning radius R when moving fwd/back, or pivot when parked)
            //    When turning right (turnCmd > 0): Left=Outer (full stride), Right=Inner (scaled by 1 - |turnCmd|)
            //    When turning left  (turnCmd < 0): Right=Outer (full stride), Left=Inner (scaled by 1 - |turnCmd|)
            float sideStrideScale = 0.0f;
            if (fabsf(fwdCmd) > 0.12f) {
                float absTurn = constrain(fabsf(turnCmd), 0.0f, 1.0f);
                bool isInnerLeg = (turnCmd > 0.0f && !isLeft) || (turnCmd < 0.0f && isLeft);
                sideStrideScale = isInnerLeg ? (fwdCmd * (1.0f - absTurn)) : fwdCmd;
            } else {
                // Pivot in place when forward throttle is near zero
                sideStrideScale = isLeft ? (turnCmd * 0.75f) : (-turnCmd * 0.75f);
            }
            sideStrideScale = constrain(sideStrideScale, -1.0f, 1.0f);
            float halfStrideX = 0.5f * walkStrideLength * sideStrideScale;

            // 2. Lateral Stride (Coxa Y-axis):
            //    Note: In leg local coords, +Y is outward for both Left and Right legs.
            //    So moving a foot toward the robot's RIGHT side is +Y for Right legs, -Y for Left legs.
            float worldRightSign = isLeft ? -1.0f : 1.0f;
            // Combine pure lateral Strafe with subtle 4-wheel Ackermann arc steering during turns
            float ackermannLat = frontSign * turnCmd * fabsf(fwdCmd) * 0.30f;
            float latScale = constrain(strafeCmd + ackermannLat, -1.0f, 1.0f) * worldRightSign;
            float halfStrideY = 0.5f * (walkStrideLength * 0.60f) * latScale;

            float legPhase = fmodf(gaitPhase + phaseOffsets[i], 1.0f);
            float gaitX = 0.0f;
            float gaitY = 0.0f;
            float gaitZ = 0.0f;

            // Swing Phase (foot lifted and arching quickly) vs Stance Phase (foot on ground pushing body)
            if (legPhase < swingDuty) {
                legInSwing[i] = true;
                float s = legPhase / swingDuty; // [0.0 .. 1.0]
                float sHoriz = s;
                float zArch  = sinf(s * (float)M_PI);

                if (swingCurve == 1) {
                    // Smoothstep (Zero velocity at lift-off & touchdown)
                    sHoriz = s * s * (3.0f - 2.0f * s);
                    zArch  = zArch * zArch;
                } else if (swingCurve == 2) {
                    // Sine Ease-In-Out
                    sHoriz = 0.5f - 0.5f * cosf(s * (float)M_PI);
                    zArch  = powf(fmaxf(0.0f, zArch), 1.5f);
                } else if (swingCurve == 3) {
                    // Quintic (Ultra-soft landing + rapid mid-air snap)
                    sHoriz = s * s * s * (s * (s * 6.0f - 15.0f) + 10.0f);
                    zArch  = zArch * zArch * zArch;
                } else if (swingCurve == 4) {
                    // Cycloid (Classic Spot / MIT Cheetah foot trajectory)
                    float twoPiS = 2.0f * (float)M_PI * s;
                    sHoriz = s - sinf(twoPiS) / (2.0f * (float)M_PI);
                    zArch  = 0.5f * (1.0f - cosf(twoPiS));
                }

                gaitX = -halfStrideX + (2.0f * halfStrideX) * sHoriz;
                gaitY = -halfStrideY + (2.0f * halfStrideY) * sHoriz;
                gaitZ = walkStepHeight * zArch;
            } else {
                legInSwing[i] = false;
                float s = (legPhase - swingDuty) / (1.0f - swingDuty); // [0.0 .. 1.0]
                gaitX = halfStrideX - (2.0f * halfStrideX) * s;
                gaitY = halfStrideY - (2.0f * halfStrideY) * s;
                gaitZ = 0.0f;
            }

            legX += gaitX;
            legY += gaitY;
            legZ += gaitZ;
        } else {
            legInSwing[i] = false;
        }

        // Clamp workspace coordinates to safe physical bounds before IK
        legY = constrain(legY, 5.0f, 55.0f);
        legZ = constrain(legZ, -135.0f, -45.0f);

        float coxaDeg = 90.0f, femurDeg = 90.0f, tibiaDeg = 90.0f;
        if (calculateIK(legX, legY, legZ, coxaDeg, femurDeg, tibiaDeg)) {
            servoRuntime[i][0].targetAngle = coxaDeg;
            servoRuntime[i][1].targetAngle = femurDeg;
            servoRuntime[i][2].targetAngle = tibiaDeg;
        }
    }
}
#pragma endregion

#pragma region DUAL-CORE OLED DISPLAY (CORE 0)
void drawBootProgress(int step, int totalSteps, const char *statusLine) {
    if (!oledConnected) return;
    display.clearDisplay();
    display.setTextSize(1);
    display.setTextColor(SSD1306_WHITE);

    display.setCursor(0, 0);
    display.println(F("ASKAL-BOT 3DOF DOG"));
    display.drawLine(0, 10, 127, 10, SSD1306_WHITE);

    display.setCursor(0, 16);
    display.printf("Boot Step [%d/%d]", step, totalSteps);

    display.setCursor(0, 28);
    display.println(statusLine);

    // Progress Bar
    int barWidth = (step * 120) / totalSteps;
    display.drawRect(3, 46, 122, 12, SSD1306_WHITE);
    display.fillRect(5, 48, barWidth, 8, SSD1306_WHITE);

    display.display();
}

/*
 * lcdTask runs on Core 0 (ESP32-S3 dual-core):
 * - If OLED is on separate pins (SHARED_I2C_BUS == false), Core 0 flushes directly over Wire1.
 * - If OLED shares pins with PCA9685 (SHARED_I2C_BUS == true), Core 0 renders into RAM and Core 1 flushes over Wire.
 */
void lcdTask(void * parameter) {
    for (;;) {
        if (!isOTAUpdating && oledConnected) {
            if (WiFi.status() == WL_CONNECTED) {
                activeIpStr = WiFi.localIP().toString();
            }
            if (SHARED_I2C_BUS) {
                if (!oledFrameReady && oledBufferMutex && xSemaphoreTake(oledBufferMutex, pdMS_TO_TICKS(20)) == pdTRUE) {
                    display.clearDisplay();
                    display.setTextSize(1);
                    display.setTextColor(SSD1306_WHITE);

                    display.setCursor(0, 0);
                    display.printf("%-5s %s", modeToString(currentMode), activeIpStr.c_str());
                    display.drawLine(0, 9, 127, 9, SSD1306_WHITE);

                    display.setCursor(0, 13);
                    display.printf("Loop: %4.0fHz (%3.1fms)", loopHz, loopTimeMs);

                    unsigned int freeHeapKb = (unsigned int)(ESP.getFreeHeap() / 1024);
                    unsigned int freePsramKb = (unsigned int)(ESP.getFreePsram() / 1024);
                    display.setCursor(0, 24);
                    display.printf("Mem : %uKB | PS:%uK", freeHeapKb, freePsramKb);

                    display.setCursor(0, 35);
                    display.printf("Pose: X%.0f Y%.0f Z%.0f", initX, initY, initZ);

                    display.setCursor(0, 46);
                    display.printf("Tilt: P:%2.0fd R:%2.0fd", joyPitch * 15.0f, joyRoll * 15.0f);

                    display.setCursor(0, 56);
                    display.printf("Spd : %3.0fd/s [%s]", servoSpeedDegPerSec,
                                   anyServoMoving ? "MOVE" : "IDLE");

                    oledFrameReady = true;
                    xSemaphoreGive(oledBufferMutex);
                }
            } else {
                display.clearDisplay();
                display.setTextSize(1);
                display.setTextColor(SSD1306_WHITE);

                display.setCursor(0, 0);
                display.printf("%-5s %s", modeToString(currentMode), activeIpStr.c_str());
                display.drawLine(0, 9, 127, 9, SSD1306_WHITE);

                display.setCursor(0, 13);
                display.printf("Loop: %4.0fHz (%3.1fms)", loopHz, loopTimeMs);

                unsigned int freeHeapKb = (unsigned int)(ESP.getFreeHeap() / 1024);
                unsigned int freePsramKb = (unsigned int)(ESP.getFreePsram() / 1024);
                display.setCursor(0, 24);
                display.printf("Mem : %uKB | PS:%uK", freeHeapKb, freePsramKb);

                display.setCursor(0, 35);
                display.printf("Pose: X%.0f Y%.0f Z%.0f", initX, initY, initZ);

                display.setCursor(0, 46);
                display.printf("Tilt: P:%2.0fd R:%2.0fd", joyPitch * 15.0f, joyRoll * 15.0f);

                display.setCursor(0, 56);
                display.printf("Spd : %3.0fd/s [%s]", servoSpeedDegPerSec,
                               anyServoMoving ? "MOVE" : "IDLE");

                display.display();
            }
        }
        vTaskDelay(pdMS_TO_TICKS(250));
    }
}
#pragma endregion

#pragma region WEB SERVER ROUTES
void setupWebServer() {
    // Serve Main Web UI
    server.on("/", HTTP_GET, []() {
        server.send_P(200, "text/html", INDEX_HTML);
    });

    // Full Configuration Endpoint (Initial Pose + All 12 Servos Calibration)
    server.on("/api/config", HTTP_GET, []() {
        touchControllerHeartbeat();
        String json = "{";
        json += "\"mode\":\"" + String(modeToString(currentMode)) + "\",";
        json += "\"initX\":" + String(initX, 1) + ",";
        json += "\"initY\":" + String(initY, 1) + ",";
        json += "\"initZ\":" + String(initZ, 1) + ",";
        json += "\"servoSpeed\":" + String(servoSpeedDegPerSec, 0) + ",";
        json += "\"swingSpeed\":" + String(swingSpeedDegPerSec, 0) + ",";
        json += "\"swingDuty\":" + String(trotSwingDuty, 2) + ",";
        json += "\"swingTimeMs\":" + String(swingTimeMs, 0) + ",";
        json += "\"swingCurve\":" + String(swingCurve) + ",";
        json += "\"swingEasing\":" + String(swingCurve > 0 ? "true" : "false") + ",";
        json += "\"inputEase\":" + String(inputEase, 2) + ",";
        json += "\"stepHeight\":" + String(walkStepHeight, 0) + ",";
        json += "\"strideLength\":" + String(walkStrideLength, 0) + ",";
        json += "\"linkage\":{";
        json += "\"coxa\":" + String(L_COXA, 2) + ",";
        json += "\"femur\":" + String(L_FEMUR, 1) + ",";
        json += "\"tibia\":" + String(L_TIBIA, 1) + ",";
        json += "\"horn\":" + String(L_HORN, 1) + ",";
        json += "\"rod\":" + String(L_ROD, 1) + ",";
        json += "\"cowbell\":" + String(L_COWBELL, 1) + ",";
        json += "\"s2x\":" + String(S2_X, 1) + ",";
        json += "\"s2y\":" + String(S2_Y, 1) + "},";
        json += "\"legs\":[";
        for (int i = 0; i < 4; i++) {
            if (i > 0) json += ",";
            json += "[";
            for (int j = 0; j < 3; j++) {
                if (j > 0) json += ",";
                ServoConfig &sc = getServoConfig(i, j);
                json += "{\"pin\":" + String(sc.pin) +
                        ",\"minUs\":" + String(sc.minUs) +
                        ",\"maxUs\":" + String(sc.maxUs) +
                        ",\"offset\":" + String(sc.offset, 1) +
                        ",\"angle\":" + String(calibAngle[i][j], 0) +
                        ",\"invert\":" + String(sc.invert ? "true" : "false") + "}";
            }
            json += "]";
        }
        json += "]}";
        server.send(200, "application/json", json);
    });

    // Heartbeat Ping & Disconnect (Dead-Man's Switch Watchdog)
    auto handlePing = []() {
        touchControllerHeartbeat();
        String json = "{\"ok\":true,\"mode\":\"" + String(modeToString(currentMode)) +
                      "\",\"hz\":" + String(loopHz, 0) + "}";
        server.send(200, "application/json", json);
    };
    server.on("/api/ping", HTTP_GET, handlePing);
    server.on("/api/ping", HTTP_POST, handlePing);

    auto handleDisconnect = []() {
        controllerConnected = false;
        triggerEmergencyStopToStand();
        server.send(200, "application/json", "{\"ok\":true,\"mode\":\"STAND\"}");
    };
    server.on("/api/disconnect", HTTP_GET, handleDisconnect);
    server.on("/api/disconnect", HTTP_POST, handleDisconnect);

    // Change Robot Mode (STAND, WALK, TROT, SLEEP, CALIB)
    server.on("/api/mode", HTTP_POST, []() {
        touchControllerHeartbeat();
        if (server.hasArg("mode")) {
            String m = server.arg("mode");
            m.toUpperCase();
            if (m == "STAND") currentMode = MODE_STAND;
            else if (m == "WALK") { currentMode = MODE_WALK; lastActiveGait = MODE_WALK; }
            else if (m == "TROT") { currentMode = MODE_TROT; lastActiveGait = MODE_TROT; }
            else if (m == "SLEEP") currentMode = MODE_SLEEP;
            else if (m == "CALIB") {
                currentMode = MODE_CALIB;
                if (server.hasArg("reset90") && server.arg("reset90").toInt() == 1) {
                    for (int i = 0; i < 4; i++) {
                        for (int j = 0; j < 3; j++) {
                            calibAngle[i][j] = 90.0f;
                            calibIgnoreOffset[i][j] = false;
                            servoRuntime[i][j].targetAngle = 90.0f;
                        }
                    }
                }
                forceServoRefresh = true;
            }
        }
        String resp = "{\"mode\":\"" + String(modeToString(currentMode)) + "\"}";
        server.send(200, "application/json", resp);
    });

    // Dual Joystick Control Input (Forward/Back, Turn L/R, Strafe L/R, Pitch Up/Down, Roll L/R)
    server.on("/api/control", HTTP_POST, []() {
        touchControllerHeartbeat();
        if (server.hasArg("fwd"))    joyFwd    = constrain(server.arg("fwd").toFloat(), -1.0f, 1.0f);
        if (server.hasArg("turn"))   joyTurn   = constrain(server.arg("turn").toFloat(), -1.0f, 1.0f);
        if (server.hasArg("strafe")) joyStrafe = constrain(server.arg("strafe").toFloat(), -1.0f, 1.0f);
        if (server.hasArg("pitch"))  joyPitch  = constrain(server.arg("pitch").toFloat(), -1.0f, 1.0f);
        if (server.hasArg("roll"))   joyRoll   = constrain(server.arg("roll").toFloat(), -1.0f, 1.0f);
        if (server.hasArg("step"))   stepInPlace = (server.arg("step").toInt() != 0);
        server.send(200, "application/json", "{\"ok\":true}");
    });

    // Update Initial Stand Pose & Split Travel Speed Limits (Stance Push Speed + Fast Swing Arch Speed)
    server.on("/api/pose", HTTP_POST, []() {
        touchControllerHeartbeat();
        if (server.hasArg("x"))          initX = constrain(server.arg("x").toFloat(), -50.0f, 50.0f);
        if (server.hasArg("y"))          initY = constrain(server.arg("y").toFloat(), 5.0f, 55.0f);
        if (server.hasArg("z"))          initZ = constrain(server.arg("z").toFloat(), -135.0f, -45.0f);
        if (server.hasArg("speed"))       servoSpeedDegPerSec = constrain(server.arg("speed").toFloat(), 40.0f, 800.0f);
        if (server.hasArg("swingSpeed"))  swingSpeedDegPerSec = constrain(server.arg("swingSpeed").toFloat(), 60.0f, 800.0f);
        if (server.hasArg("swingDuty"))   trotSwingDuty = constrain(server.arg("swingDuty").toFloat(), 0.20f, 0.50f);
        if (server.hasArg("swingTimeMs")) swingTimeMs = constrain(server.arg("swingTimeMs").toFloat(), 80.0f, 450.0f);
        if (server.hasArg("swingCurve"))  swingCurve = constrain(server.arg("swingCurve").toInt(), 0, 4);
        else if (server.hasArg("swingEasing")) swingCurve = (server.arg("swingEasing").toInt() != 0) ? 1 : 0;
        if (server.hasArg("inputEase"))   inputEase = constrain(server.arg("inputEase").toFloat(), 0.0f, 1.0f);
        if (server.hasArg("stepH"))       walkStepHeight = constrain(server.arg("stepH").toFloat(), 5.0f, 35.0f);
        if (server.hasArg("stride"))     walkStrideLength = constrain(server.arg("stride").toFloat(), 5.0f, 50.0f);
        // If adjusting pose while in SLEEP or CALIB, switch to STAND so the leg follows the IK live
        if (currentMode == MODE_SLEEP || currentMode == MODE_CALIB) {
            currentMode = MODE_STAND;
        }
        if (server.hasArg("save") && server.arg("save").toInt() == 1) {
            savePoseToNVS();
        } else {
            nvsPoseDirty = true;
            lastConfigChangeMs = millis();
        }
        server.send(200, "application/json", "{\"ok\":true}");
    });

    // Update 4-Bar Linkage Physical Dimensions Live (mm)
    server.on("/api/linkage", HTTP_POST, []() {
        touchControllerHeartbeat();
        if (server.hasArg("coxa"))    L_COXA    = constrain(server.arg("coxa").toFloat(), 10.0f, 50.0f);
        if (server.hasArg("femur"))   L_FEMUR   = constrain(server.arg("femur").toFloat(), 40.0f, 140.0f);
        if (server.hasArg("tibia"))   L_TIBIA   = constrain(server.arg("tibia").toFloat(), 40.0f, 150.0f);
        if (server.hasArg("horn"))    L_HORN    = constrain(server.arg("horn").toFloat(), 10.0f, 50.0f);
        if (server.hasArg("rod"))     L_ROD     = constrain(server.arg("rod").toFloat(), 40.0f, 160.0f);
        if (server.hasArg("cowbell")) L_COWBELL = constrain(server.arg("cowbell").toFloat(), 15.0f, 80.0f);
        if (server.hasArg("s2x"))     S2_X      = constrain(server.arg("s2x").toFloat(), -50.0f, 50.0f);
        if (server.hasArg("s2y"))     S2_Y      = constrain(server.arg("s2y").toFloat(), -50.0f, 50.0f);
        forceServoRefresh = true;
        if (server.hasArg("save") && server.arg("save").toInt() == 1) {
            savePoseToNVS();
        } else {
            nvsPoseDirty = true;
            lastConfigChangeMs = millis();
        }
        server.send(200, "application/json", "{\"ok\":true}");
    });

    // Live Single-Servo Calibration Update (minUs, maxUs, offset from 90 deg, invert, test angle 0..180)
    server.on("/api/calib", HTTP_POST, []() {
        touchControllerHeartbeat();
        int legIdx = server.arg("leg").toInt();
        int jIdx   = server.arg("joint").toInt();
        if (legIdx >= 0 && legIdx < 4 && jIdx >= 0 && jIdx < 3) {
            // Ensure robot is in CALIB mode so IK does not overwrite calibration angles
            currentMode = MODE_CALIB;

            ServoConfig &sc = getServoConfig(legIdx, jIdx);
            if (server.hasArg("offset")) sc.offset = constrain(server.arg("offset").toFloat(), -90.0f, 90.0f);
            if (server.hasArg("minUs"))  sc.minUs  = constrain(server.arg("minUs").toInt(), 350, 1500);
            if (server.hasArg("maxUs"))  sc.maxUs  = constrain(server.arg("maxUs").toInt(), 1500, 2700);
            if (server.hasArg("invert")) sc.invert = (server.arg("invert").toInt() != 0);
            if (server.hasArg("angle"))  calibAngle[legIdx][jIdx] = constrain(server.arg("angle").toFloat(), 0.0f, 180.0f);
            if (server.hasArg("raw"))    calibIgnoreOffset[legIdx][jIdx] = (server.arg("raw").toInt() != 0);

            // Immediately set targetAngle and apply updated calibration to hardware
            servoRuntime[legIdx][jIdx].targetAngle  = calibAngle[legIdx][jIdx];
            servoRuntime[legIdx][jIdx].currentAngle = calibAngle[legIdx][jIdx];
            forceServoRefresh = true;
            setAngle(sc, calibAngle[legIdx][jIdx], legIdx, jIdx, !calibIgnoreOffset[legIdx][jIdx]);

            // Mark calibration dirty for automatic debounced NVS save
            nvsCalibDirty = true;
            lastConfigChangeMs = millis();
        }
        server.send(200, "application/json", "{\"ok\":true}");
    });

    // Save All 12 Servos Calibration to NVS Flash
    server.on("/api/calib/save", HTTP_POST, []() {
        saveCalibrationToNVS();
        server.send(200, "application/json", "{\"ok\":true}");
    });

    // Reset All 12 Servos Calibration in NVS Flash
    server.on("/api/calib/reset", HTTP_POST, []() {
        prefs.begin("askalbot", false);
        prefs.clear();
        prefs.end();
        forceServoRefresh = true;
        server.send(200, "application/json", "{\"ok\":true}");
        // Reboot so LegConfig legs[4] from main.cpp is freshly loaded
        delay(100);
        ESP.restart();
    });

    server.begin();
}
#pragma endregion

#pragma region MAIN HOOKS
void setup() {
    Serial.begin(115200);
    oledBufferMutex = xSemaphoreCreateMutex();

    // Initialize all 12 servo runtime states to 90 degrees (our ZERO reference)
    for (int i = 0; i < 4; i++) {
        for (int j = 0; j < 3; j++) {
            servoRuntime[i][j] = {90.0f, 90.0f, -1, false};
            calibAngle[i][j] = 90.0f;
            calibIgnoreOffset[i][j] = false;
        }
    }

    // Load saved calibration and initial pose from NVS
    loadSavedConfig();

    // Step 1: Initialize I2C Bus 0 (Wire for PCA9685, and also OLED if pins match)
    Wire.setPins(PCA_SDA_PIN, PCA_SCL_PIN);
    Wire.begin(PCA_SDA_PIN, PCA_SCL_PIN, 400000UL);
    Wire.setTimeOut(20);

    // If OLED is wired to separate pins (e.g. 4, 5), initialize Hardware Bus 1 (Wire1)
    if (!SHARED_I2C_BUS) {
        Wire1.setPins(OLED_SDA_PIN, OLED_SCL_PIN);
        Wire1.begin(OLED_SDA_PIN, OLED_SCL_PIN, 400000UL);
        Wire1.setTimeOut(20);
    }

    // Only enable OLED if 0x3C actually ACKs on its assigned I2C bus
    oledWire.beginTransmission(0x3C);
    if (oledWire.endTransmission() == 0) {
        if (display.begin(SSD1306_SWITCHCAPVCC, 0x3C, true, false)) {
            oledConnected = true;
        }
    }
    drawBootProgress(1, 4, SHARED_I2C_BUS ? "Shared I2C (6,7) OK" : "Dual I2C (6,7|4,5)");
    delay(200);

    // Step 2: Initialize PCA9685 16-Channel PWM Servo Driver (0x40 on Wire)
    drawBootProgress(2, 4, "Init PCA9685 6V...");

    Wire.beginTransmission(0x40);
    if (Wire.endTransmission() == 0) {
        pcaConnected = true;
        pwm.begin();
        pwm.setPWMFreq(SERVO_FREQ);
        // Re-ensure I2C clock is 400kHz after pwm.begin()
        Wire.setClock(400000);
        // Disable PWM output on unused spare channels (3, 7, 11, 15)
        const uint8_t unusedChannels[] = {3, 7, 11, 15};
        for (uint8_t ch : unusedChannels) {
            pwm.setPWM(ch, 0, 0);
        }
    }
    delay(200);

    // Step 3: Connect WiFi (Station mode with SuperMini RF & NVS cleanup)
    drawBootProgress(3, 4, "Connecting WiFi...");
    WiFi.persistent(false);
    WiFi.disconnect(true, true); // Clear stale cached network state from NVS
    delay(100);
    WiFi.mode(WIFI_STA);
    WiFi.setSleep(false);        // Disable WiFi modem sleep for reliable WPA2 handshake
    WiFi.setAutoReconnect(true);

    WiFi.begin(ssid, password);
    // MUST be called AFTER WiFi.begin() on ESP32-S3 SuperMini so RF doesn't saturate the onboard crystal
    WiFi.setTxPower(WIFI_POWER_8_5dBm);

    unsigned long wifiStart = millis();
    int attempt = 0;
    while (WiFi.status() != WL_CONNECTED && (millis() - wifiStart) < 15000) {
        delay(250);
        attempt++;
        char statusMsg[32];
        wl_status_t st = WiFi.status();
        const char *stName = (st == WL_NO_SSID_AVAIL) ? "No SSID" :
                             (st == WL_CONNECT_FAILED) ? "Auth Fail" :
                             (st == WL_CONNECTION_LOST) ? "Conn Lost" : "Wait DHCP";
        snprintf(statusMsg, sizeof(statusMsg), "WiFi:%s (%ds)", stName, (int)((millis() - wifiStart) / 1000));
        drawBootProgress(3, 4, statusMsg);

        // If stuck disconnected after 7s, re-trigger WiFi.begin() once
        if (attempt == 28 && WiFi.status() != WL_CONNECTED) {
            WiFi.disconnect();
            delay(50);
            WiFi.begin(ssid, password);
            WiFi.setTxPower(WIFI_POWER_8_5dBm);
        }
    }
    if (WiFi.status() == WL_CONNECTED) {
        activeIpStr = WiFi.localIP().toString();
    } else {
        activeIpStr = "No WiFi";
    }

    if (MDNS.begin("askalbot-rc")) {
        MDNS.addService("http", "tcp", 80);
    }

    ArduinoOTA.setHostname("askalbot-rc");
    ArduinoOTA.onStart([]() { isOTAUpdating = true; });
    ArduinoOTA.onEnd([]() { isOTAUpdating = false; });
    ArduinoOTA.onError([](ota_error_t) { isOTAUpdating = false; });
    ArduinoOTA.begin();

    setupWebServer();

    // Step 4: Compute Initial Stand Pose & Launch Core 0 OLED Task
    drawBootProgress(4, 4, "Starting Core0 UI...");
    updateRobotKinematics(0.02f);
    delay(200);
    lastUpdateMs = millis();

    // Pin LCD formatting task to Core 0 with 8KB stack (Arduino loop() runs on Core 1)
    xTaskCreatePinnedToCore(
        lcdTask,        // Task function
        "LCD_Task",     // Name
        8192,           // 8KB Stack size (prevents float printf stack overflow)
        NULL,           // Parameter
        1,              // Priority
        &lcdTaskHandle, // Task handle
        0               // Core 0
    );
}

void loop() {
    ArduinoOTA.handle();
    if (isOTAUpdating) {
        delay(1);
        return;
    }

    server.handleClient();

    // When sharing a single I2C bus (OLED_SDA_PIN == PCA_SDA_PIN), flush the Core 0 OLED buffer from Core 1
    if (SHARED_I2C_BUS && oledConnected && oledFrameReady) {
        if (oledBufferMutex && xSemaphoreTake(oledBufferMutex, 0) == pdTRUE) {
            display.display();
            oledFrameReady = false;
            xSemaphoreGive(oledBufferMutex);
        }
    }

    unsigned long nowMs = millis();

    // Controller Heartbeat Dead-Man's Switch Watchdog:
    // If the connected controller (e.g. Anbernic RG35XX H) disconnects or stops sending heartbeats
    // for > 2.5 seconds, immediately Emergency Stop all movement and return to STAND pose.
    if (controllerConnected && (nowMs - lastControllerHeartbeatMs > CONTROLLER_TIMEOUT_MS)) {
        controllerConnected = false;
        triggerEmergencyStopToStand();
    }

    // Fixed 50Hz (20ms) Real-Time Kinematics & MG996R Speed-Limited Servo Update
    if (nowMs - lastUpdateMs >= (unsigned long)updateIntervalMs) {
        unsigned long ikStartUs = micros();
        float dtSec = (nowMs - lastUpdateMs) / 1000.0f;
        lastUpdateMs = nowMs;

        // Avoid huge dt jump on first tick
        if (dtSec > 0.1f) dtSec = 0.02f;

        // 1. Solve 3DOF 4-Bar IK for Current Mode, Initial Pose, Pitch/Roll, and Walk Gait
        updateRobotKinematics(dtSec);

        // 2. Step all 12 servos toward target angles respecting MG996R 6V travel speed
        stepServosWithSpeedLimit(dtSec);

        // Measure actual IK + I2C Servo frame execution time in milliseconds
        unsigned long ikElapsedUs = micros() - ikStartUs;
        loopTimeMs = loopTimeMs * 0.8f + (ikElapsedUs / 1000.0f) * 0.2f;
    }

    // Measure Control Loop Frequency (Hz)
    loopCounter++;
    if (nowMs - lastHzUpdateMs >= 1000) {
        loopHz = (loopCounter * 1000.0f) / (float)(nowMs - lastHzUpdateMs);
        loopCounter = 0;
        lastHzUpdateMs = nowMs;
    }

    // Debounced Auto-Save to NVS Flash (saves 1.5s after you stop moving any slider/calibration setting)
    if ((nvsPoseDirty || nvsCalibDirty) && (nowMs - lastConfigChangeMs >= 1500)) {
        if (nvsPoseDirty)  savePoseToNVS();
        if (nvsCalibDirty) saveCalibrationToNVS();
    }

    // Yield briefly to keep WiFi/TCP stack responsive without pegging CPU
    delayMicroseconds(200);
}
#pragma endregion
