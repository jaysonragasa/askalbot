#pragma once

#include <Arduino.h>
#include <math.h>

// -----------------------------------------------------------------------------
// Hardware & System Constants
// -----------------------------------------------------------------------------
constexpr int NUM_LEGS   = 4;
constexpr int NUM_JOINTS = 3;

// Separate or Shared Hardware I2C Buses on ESP32-S3 SuperMini:
// - Set OLED pins to (6, 7) for old hardware (shared Wire bus with PCA9685)
// - Set OLED pins to (4, 5) for new hardware (dedicated Wire1 bus on Core 0)
constexpr int PCA_SDA_PIN  = 6;
constexpr int PCA_SCL_PIN  = 7;
constexpr int OLED_SDA_PIN = 4;
constexpr int OLED_SCL_PIN = 5;
constexpr bool SHARED_I2C_BUS = (PCA_SDA_PIN == OLED_SDA_PIN && PCA_SCL_PIN == OLED_SCL_PIN);

constexpr uint16_t SERVO_FREQ = 50; // 50 Hz analog MG996R / MG90S servo frequency
constexpr uint16_t DISCOVERY_UDP_PORT = 4210; // LAN UDP fleet discovery port
constexpr unsigned long CONTROLLER_TIMEOUT_MS = 2500; // Dead-Man's Switch timeout
constexpr unsigned long DISARM_FOLD_TIMEOUT_MS = 2200; // Max wait for SLEEP fold before PWM cut
constexpr int UPDATE_INTERVAL_MS = 20; // Fixed 50 Hz kinematics & servo loop

// Anbernic Outdoor AP credentials (matches RG35XX H CONNECTION -> OUTDOOR AP)
constexpr const char *CTRL_AP_SSID = "ASKAL-CTRL";
constexpr const char *CTRL_AP_PASS = "askalbot123";
constexpr const char *ROBOT_FALLBACK_AP_PASS = "askalbot123";

enum WifiSwitchTarget {
    WIFI_SWITCH_NONE = 0,
    WIFI_SWITCH_HOME = 1,
    WIFI_SWITCH_CTRL_AP = 2,
};

enum OledPage {
    OLED_PAGE_STATUS = 0,
    OLED_PAGE_EYE    = 1,
};

enum EyeMood {
    EYE_MOOD_NORMAL = 0,
    EYE_MOOD_HAPPY  = 1,
    EYE_MOOD_ANGRY  = 2,
    EYE_MOOD_SLEEP  = 3,
};

struct ScreenConfig {
    volatile int  page       = OLED_PAGE_STATUS; // 0 = Telemetry Status, 1 = Animated Eyes
    volatile bool flip       = false;            // false = 0 deg, true = 180 deg (upside-down mount)
    volatile bool scanlines  = true;             // WALL-E EVE horizontal scanline effect
    volatile int  eyeMood    = EYE_MOOD_NORMAL;  // 0=Normal, 1=Happy, 2=Angry, 3=Sleep
    volatile int  eyeWidth   = 28;               // 12..48 px
    volatile int  eyeHeight  = 32;               // 12..52 px
    volatile int  eyeRadius  = 8;                // 0..20 px (corner radius)
    volatile int  eyeSpacing = 16;               // 4..44 px (gap between left & right eyes)
    mutable volatile unsigned long saveBlinkStartMs = 0; // Triggers 3x non-blocking OLED blink on NVS save
};

// MPU6050 IMU Attitude, Auto-Balance & Push Recovery State
// mountRot: 0=X-Fwd, 1=X-Right (AskalBot default), 2=X-Back, 3=X-Left
struct ImuState {
    // Live filtered telemetry (written by Core 0 Wire1 task, read by Core 1)
    volatile bool    connected        = false;
    volatile uint8_t i2cAddr          = 0x68;
    volatile float   pitchDeg         = 0.0f;  // Nose UP = +deg (trimmed)
    volatile float   rollDeg          = 0.0f;  // Right shoulder DOWN = +deg (trimmed)
    volatile float   rawPitchDeg      = 0.0f;
    volatile float   rawRollDeg       = 0.0f;
    volatile float   pitchRateDps     = 0.0f;  // Nose-up angular rate (deg/s)
    volatile float   rollRateDps      = 0.0f;  // Right-down angular rate (deg/s)
    volatile float   accelX           = 0.0f;  // Robot Forward accel (m/s^2)
    volatile float   accelY           = 0.0f;  // Robot Left accel (m/s^2)
    volatile float   accelZ           = 9.81f; // Robot Up accel (m/s^2)
    volatile float   linAccX          = 0.0f;  // Gravity-compensated forward slide accel (m/s^2)
    volatile float   linAccY          = 0.0f;  // Gravity-compensated left slide accel (m/s^2)
    volatile bool    tippedOver       = false; // True when |pitch|>60 or |roll|>60 deg
    volatile unsigned long pushFlashUntilMs = 0;

    // Persisted configuration (NVS Flash)
    volatile bool  balanceEnabled      = false; // Safe OFF until enabled/saved
    volatile bool  pushRecoveryEnabled = true;  // Counter-push brace + recovery step
    volatile float balanceGain         = 0.80f; // Self-leveling integrator rate (0.2..3.0)
    volatile float balanceDamp         = 0.03f; // Gyro damping Kd (0.0..0.30)
    volatile float pushThreshDeg       = 11.0f; // Tilt threshold for recovery step (5..20 deg)
    volatile int   mountRot            = 1;     // Default: X points RIGHT, Chip UP
    volatile bool  mountFlip           = false; // false=Chip UP, true=Chip DOWN
    volatile float pitchOffsetDeg      = 0.0f;  // 1-click flat level trim
    volatile float rollOffsetDeg       = 0.0f;

    // Runtime closed-loop state (owned by Core 1 GaitEngine)
    float balPitchDeg    = 0.0f;
    float balRollDeg     = 0.0f;
    float walkPitchFilt  = 0.0f; // Heavy low-pass IMU pitch during walking (rejects footsteps!)
    float walkRollFilt   = 0.0f;
    float shockPitchFilt = 0.0f; // Soft virtual shock-absorber bump relief while walking
    float shockRollFilt  = 0.0f;
    float roughScore     = 0.0f; // Terrain roughness detector (0..1 -> drives Auto High-Step!)
    float stepBoostMm    = 0.0f; // Extra swing step height clearance on bumpy terrain (0..12 mm)
    float dampPitchFilt  = 0.0f; // Filtered derivative damping (zero servo buzz)
    float dampRollFilt   = 0.0f;
    float oscScore       = 0.0f; // Live anti-shake oscillation detector (0..1)
    float prevPitchRate  = 0.0f;
    float prevRollRate   = 0.0f;
    float pushShiftX     = 0.0f;
    float pushShiftY     = 0.0f;
    float pushShiftZ     = 0.0f; // Athletic crouch drop (+mm lowers torso for grip during slides!)
    float creepShiftX    = 0.0f; // Smooth static-stability fore-aft COG sway during CREEP gait
    float creepShiftY    = 0.0f; // Smooth static-stability lateral COG sway during CREEP gait
    float slideHoldX     = 0.0f;
    float slideHoldY     = 0.0f;
    unsigned long slideBraceUntilMs   = 0;
    float recFwd         = 0.0f;
    float recStrafe      = 0.0f;
    unsigned long recoveryUntilMs     = 0;
    unsigned long lastRecoveryEndMs   = 0;
    unsigned long lastUserInputMs     = 0; // Suppresses push/slide triggers during & 850ms after stick input!
    float         prevSmoothShiftZ    = 0.0f;
    volatile bool calibRequested      = false;

    // Automatic closed-loop Gain/Damp step-response Auto-Tuner
    volatile int  autoTuneStage       = 0; // 0=Idle, 1=Baseline, 2=Step+6deg, 3=Return0deg, 4=Done
    unsigned long autoTuneStartMs     = 0;
    float         atPeakPitch         = 0.0f;
    float         atRiseTimeSec       = 0.5f;
    bool          atReachedTarget     = false;
    int           atOscCount          = 0;
    float         atPrevErr           = 0.0f;
    volatile bool autoTuneSavePending = false;
};

// Chassis Dimensions (mm)
constexpr float BODY_LENGTH = 243.0f; // Front-to-rear hip distance
constexpr float BODY_WIDTH  = 133.2f; // Left-to-right hip distance

// -----------------------------------------------------------------------------
// Enums & Pure Math Helpers
// -----------------------------------------------------------------------------
enum LegDegreesOfFreedom {
    DOF_1,
    DOF_2,
    DOF_3
};

enum LinkageType {
    LINKAGE_SERIAL,
    LINKAGE_PARALLEL
};

enum RobotMode {
    MODE_DISARMED,
    MODE_STAND,
    MODE_WALK,
    MODE_TROT,
    MODE_SLEEP,
    MODE_CALIB
};

inline float radToDeg(float rad) {
    return rad * (180.0f / (float)M_PI);
}

inline float degToRad(float deg) {
    return deg * ((float)M_PI / 180.0f);
}

inline const char *modeToString(RobotMode m) {
    switch (m) {
        case MODE_DISARMED: return "DISARMED";
        case MODE_STAND:    return "STAND";
        case MODE_WALK:     return "WALK";
        case MODE_TROT:     return "TROT";
        case MODE_SLEEP:    return "SLEEP";
        case MODE_CALIB:    return "CALIB";
        default:            return "DISARMED";
    }
}

inline const char *modeToShortString(RobotMode m) {
    switch (m) {
        case MODE_DISARMED: return "DISRM";
        case MODE_STAND:    return "STAND";
        case MODE_WALK:     return "WALK ";
        case MODE_TROT:     return "TROT ";
        case MODE_SLEEP:    return "SLEEP";
        case MODE_CALIB:    return "CALIB";
        default:            return "DISRM";
    }
}

// -----------------------------------------------------------------------------
// Cohesive Data Structures
// -----------------------------------------------------------------------------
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

    ServoConfig &joint(int idx) {
        if (idx == 0) return coxa;
        if (idx == 1) return femur;
        return tibia;
    }

    const ServoConfig &joint(int idx) const {
        if (idx == 0) return coxa;
        if (idx == 1) return femur;
        return tibia;
    }
};

struct LegAngles {
    float bottomServoDeg; // Femur angle
    float topServoDeg;    // Tibia horn angle
    bool reachable;       // False if target is out of bounds or linkage binds
};

struct ServoRuntime {
    float currentAngle; // Current slewed angle (deg, 90 = ZERO)
    float targetAngle;  // Desired target angle from IK (deg, 90 = ZERO)
    int lastPulseUs;    // Last microsecond pulse sent to PCA9685
    bool moving;        // True if |targetAngle - currentAngle| > 0.15 deg
};

struct LinkageConfig {
    float coxa       = 26.53f;      // Length of the shoulder joint sideways
    float femur      = 80.0f;       // Upper leg (Femur)
    float tibia      = 88.0f;       // Lower leg (Tibia)
    float horn       = 26.0f;       // Tibia servo horn radius
    float rod        = 100.0f;      // Pushrod length
    float cowbell    = 45.1f;       // Cowbell length extending straight behind knee
    float s2x        = 20.0f;       // Top servo X offset
    float s2y        = 20.0f;       // Top servo Y offset
    float bodyLength = BODY_LENGTH; // Front-to-rear hip distance (mm)
    float bodyWidth  = BODY_WIDTH;  // Left-to-right hip distance (mm)
};

struct PoseConfig {
    float initX = 15.0f;
    float initY = 26.53f; // Neutral Coxa spread
    float initZ = -95.0f; // Standing height

    // Direct safe SLEEP servo parking angles (90 deg = ZERO reference)
    float sleepCoxaDeg  = 90.0f;
    float sleepFemurDeg = 145.0f;
    float sleepTibiaDeg = 45.0f;
};

struct GaitConfig {
    float servoSpeedDegPerSec = 300.0f; // Stance push speed
    float swingSpeedDegPerSec = 450.0f; // Fast arch recovery speed
    float trotSwingDuty       = 0.35f;  // Max fraction of trot cycle in air
    float swingTimeMs         = 200.0f; // Throttle-independent fixed air time
    int   swingCurve          = 1;      // 0=Linear, 1=Smoothstep, 2=Sine, 3=Quintic, 4=Cycloid
    float inputEase           = 0.45f;  // Joystick & tilt smoothing (0.0..1.0)
    float walkStepHeight      = 20.0f;  // mm foot lift height
    float walkStrideLength    = 28.0f;  // mm full stride travel

    // CREEP Gait Phase Composer (Overlap % or Manual Per-Leg Start Phases [0..1) for FL, FR, RL, RR)
    float creepOverlapPct       = 25.0f; // 0=Crawl (1-2-3-4), 25=Bittle Creep, 100=Trot
    bool  creepCustomPhases     = false; // false=auto from creepOverlapPct, true=use creepPhase[0..3]
    float creepPhase[NUM_LEGS]  = {0.50f, 0.00f, 0.19f, 0.69f}; // Start phase for FL, FR, RL, RR
};

struct ControlInput {
    // Raw targets from Web UI / Handheld Controller (-1.0 to +1.0)
    volatile float joyFwd      = 0.0f;
    volatile float joyTurn     = 0.0f;
    volatile float joyStrafe   = 0.0f;
    volatile float joyPitch    = 0.0f;
    volatile float joyRoll     = 0.0f;
    volatile bool  stepInPlace = false;

    // Optional Live Dance / Pose Body Shifts, Body Yaw & Individual Foot 3D Offsets (mm / deg)
    volatile float bodyShiftX        = 0.0f; // +X shifts torso forward
    volatile float bodyShiftY        = 0.0f; // +Y shifts torso left
    volatile float bodyShiftZ        = 0.0f; // +Z lowers torso (squat offset on initZ)
    volatile float bodyYawDeg        = 0.0f; // +Yaw twists torso CCW (head left, tail right)
    volatile float legLift[NUM_LEGS] = {0.0f, 0.0f, 0.0f, 0.0f}; // FL, FR, RL, RR vertical lift (mm)
    volatile float footX[NUM_LEGS]   = {0.0f, 0.0f, 0.0f, 0.0f}; // FL, FR, RL, RR fore/aft slide (+X fwd, mm)
    volatile float footY[NUM_LEGS]   = {0.0f, 0.0f, 0.0f, 0.0f}; // FL, FR, RL, RR lateral slide (+Y left, mm)

    // Low-pass smoothed runtime commands
    float smoothFwd    = 0.0f;
    float smoothTurn   = 0.0f;
    float smoothStrafe = 0.0f;
    float smoothPitch  = 0.0f;
    float smoothRoll   = 0.0f;
    float smoothShiftX = 0.0f;
    float smoothShiftY = 0.0f;
    float smoothShiftZ = 0.0f;
    float smoothYaw    = 0.0f;
    float smoothLift[NUM_LEGS]  = {0.0f, 0.0f, 0.0f, 0.0f};
    float smoothFootX[NUM_LEGS] = {0.0f, 0.0f, 0.0f, 0.0f};
    float smoothFootY[NUM_LEGS] = {0.0f, 0.0f, 0.0f, 0.0f};
};

struct RobotTelemetry {
    volatile float loopHz         = 0.0f;
    volatile float loopTimeMs     = 0.0f;
    volatile bool  anyServoMoving = false;
    bool   pcaConnected  = false;
    bool   oledConnected = false;
    bool   isOTAUpdating = false;
    bool   isFallbackAP  = false;
    volatile WifiSwitchTarget pendingWifiSwitch = WIFI_SWITCH_NONE;
    String activeIpStr   = "0.0.0.0";
};

struct BindingState {
    char   robotId[8]        = "0000";   // 4-char uppercase hex ID from ESP32 eFuse MAC
    String robotName         = "ASKAL";  // Friendly broadcast name (e.g. ASKAL-A3F9)
    String boundControllerId = "";       // Empty = unbound/free; persisted in NVS when bound
    bool   groupActive       = false;    // True when currently receiving ALL-fleet swarm commands
    bool   selectedActive    = false;    // True when currently the active single target
    unsigned long identifyUntilMs = 0;   // Non-zero when OLED identify-blink is active
};

// -----------------------------------------------------------------------------
// Single Cohesive Robot State Container
// -----------------------------------------------------------------------------
struct RobotState {
    LegDegreesOfFreedom currentDOF     = DOF_3;
    LinkageType         currentLinkage = LINKAGE_PARALLEL;
    volatile RobotMode  currentMode    = MODE_DISARMED; // Always boots safely DISARMED (PWM OFF)
    volatile RobotMode  lastActiveGait = MODE_TROT;

    // Arming & Soft-Disarm state
    volatile bool armed            = false;
    volatile bool disarmingPending = false;
    unsigned long disarmStartMs    = 0;

    BindingState   binding;
    LinkageConfig  linkage;
    PoseConfig     pose;
    GaitConfig     gait;
    ScreenConfig   screen;
    ImuState       imu;
    ControlInput   input;
    RobotTelemetry telemetry;

    // 4 Legs x 3 Servos = 12 Servos (MG996R / MG90S)
    // Grouped by 4-channel header blocks on the PCA9685 (spare pins: 3, 7, 11, 15)
    LegConfig legs[NUM_LEGS] = {
        // Leg 0: Front-Left (PCA9685 pins 8, 9, 10)
        {{8, 500, 2500, 0.0f, false}, {9, 500, 2500, 0.0f, false}, {10, 500, 2590, 0.0f, false}},
        // Leg 1: Front-Right (PCA9685 pins 0, 1, 2)
        {{0, 500, 2500, 0.0f, false}, {1, 500, 2500, 0.0f, false}, {2, 500, 2500, 0.0f, false}},
        // Leg 2: Rear-Left (PCA9685 pins 12, 13, 14)
        {{12, 500, 2500, 0.0f, false}, {13, 500, 2500, 0.0f, false}, {14, 500, 2500, 0.0f, false}},
        // Leg 3: Rear-Right (PCA9685 pins 4, 5, 6)
        {{4, 500, 2500, 0.0f, false}, {5, 500, 2500, 0.0f, false}, {6, 500, 2500, 0.0f, false}}
    };

    ServoRuntime servoRuntime[NUM_LEGS][NUM_JOINTS];
    float        calibAngle[NUM_LEGS][NUM_JOINTS];
    bool         calibIgnoreOffset[NUM_LEGS][NUM_JOINTS];
    bool         legInSwing[NUM_LEGS] = {false, false, false, false};
    bool         gaitCurrentlyWalking = false;
    float        gaitPhase            = 0.0f;
    float        gaitBlend            = 0.0f; // Smooth 0..1 locomotion envelope (eliminates stop-jerk!)
    float        lastGaitX[NUM_LEGS]  = {0.0f, 0.0f, 0.0f, 0.0f};
    float        lastGaitY[NUM_LEGS]  = {0.0f, 0.0f, 0.0f, 0.0f};
    float        lastGaitZ[NUM_LEGS]  = {0.0f, 0.0f, 0.0f, 0.0f};
    bool         forceServoRefresh    = true;

    // Controller Heartbeat & Dead-Man's Switch Watchdog
    volatile unsigned long lastControllerHeartbeatMs = 0;
    volatile bool          controllerConnected       = false;

    void initIdentity() {
        uint64_t mac = ESP.getEfuseMac();
        // Use the unique lower 16 bits of the factory-burned MAC (last 2 bytes in network order)
        uint8_t b4 = (uint8_t)((mac >> 32) & 0xFF);
        uint8_t b5 = (uint8_t)((mac >> 40) & 0xFF);
        snprintf(binding.robotId, sizeof(binding.robotId), "%02X%02X", b4, b5);
        binding.robotName = String("ASKAL-") + String(binding.robotId);
    }

    void initRuntime() {
        initIdentity();
        armed = false;
        disarmingPending = false;
        currentMode = MODE_DISARMED;

        for (int i = 0; i < NUM_LEGS; i++) {
            legInSwing[i] = false;
            servoRuntime[i][0] = {pose.sleepCoxaDeg,  pose.sleepCoxaDeg,  -1, false};
            servoRuntime[i][1] = {pose.sleepFemurDeg, pose.sleepFemurDeg, -1, false};
            servoRuntime[i][2] = {pose.sleepTibiaDeg, pose.sleepTibiaDeg, -1, false};
            for (int j = 0; j < NUM_JOINTS; j++) {
                calibAngle[i][j]        = 90.0f;
                calibIgnoreOffset[i][j] = false;
            }
        }
        forceServoRefresh = true;
    }

    ServoConfig &getServoConfig(int legIdx, int jointIdx) {
        return legs[legIdx].joint(jointIdx);
    }

    const ServoConfig &getServoConfig(int legIdx, int jointIdx) const {
        return legs[legIdx].joint(jointIdx);
    }

    void zeroMotionInputs() {
        input.joyFwd       = 0.0f;
        input.joyTurn      = 0.0f;
        input.joyStrafe    = 0.0f;
        input.joyPitch     = 0.0f;
        input.joyRoll      = 0.0f;
        input.bodyShiftX   = 0.0f;
        input.bodyShiftY   = 0.0f;
        input.bodyShiftZ   = 0.0f;
        input.bodyYawDeg   = 0.0f;
        input.smoothFwd    = 0.0f;
        input.smoothTurn   = 0.0f;
        input.smoothStrafe = 0.0f;
        input.smoothPitch  = 0.0f;
        input.smoothRoll   = 0.0f;
        input.smoothShiftX = 0.0f;
        input.smoothShiftY = 0.0f;
        input.smoothShiftZ = 0.0f;
        input.smoothYaw    = 0.0f;
        for (int i = 0; i < NUM_LEGS; i++) {
            input.legLift[i]     = 0.0f;
            input.footX[i]       = 0.0f;
            input.footY[i]       = 0.0f;
            input.smoothLift[i]  = 0.0f;
            input.smoothFootX[i] = 0.0f;
            input.smoothFootY[i] = 0.0f;
        }
        input.stepInPlace  = false;
    }

    void touchHeartbeat() {
        lastControllerHeartbeatMs = millis();
        controllerConnected = true;
    }

    // Energize servos directly in SLEEP posture (Option 2: zero boot/arm jump; waits for R2: STAND)
    void armIntoSleep() {
        zeroMotionInputs();
        for (int i = 0; i < NUM_LEGS; i++) {
            legInSwing[i] = false;
            servoRuntime[i][0] = {pose.sleepCoxaDeg,  pose.sleepCoxaDeg,  -1, false};
            servoRuntime[i][1] = {pose.sleepFemurDeg, pose.sleepFemurDeg, -1, false};
            servoRuntime[i][2] = {pose.sleepTibiaDeg, pose.sleepTibiaDeg, -1, false};
        }
        armed            = true;
        disarmingPending = false;
        currentMode      = MODE_SLEEP;
        forceServoRefresh = true;
    }

    // Begin soft-disarm (fold gently into SLEEP, then ServoDriver cuts PWM off)
    void beginSoftDisarm(unsigned long nowMs) {
        zeroMotionInputs();
        if (!armed) {
            disarmingPending = false;
            currentMode = MODE_DISARMED;
            return;
        }
        currentMode      = MODE_SLEEP;
        disarmingPending = true;
        disarmStartMs    = nowMs;
    }

    void triggerEmergencyStopToStand() {
        zeroMotionInputs();
        if (!armed) {
            currentMode = MODE_DISARMED;
            return;
        }
        // If already sleeping/disarming, stay safely folded instead of standing up on disconnect
        if (currentMode != MODE_SLEEP && !disarmingPending) {
            currentMode = MODE_STAND;
        }
    }
};
