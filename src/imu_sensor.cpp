#include "imu_sensor.h"
#include <math.h>

namespace {
constexpr uint8_t REG_SMPLRT_DIV   = 0x19;
constexpr uint8_t REG_CONFIG       = 0x1A;
constexpr uint8_t REG_GYRO_CONFIG  = 0x1B;
constexpr uint8_t REG_ACCEL_CONFIG = 0x1C;
constexpr uint8_t REG_ACCEL_XOUT_H = 0x3B;
constexpr uint8_t REG_PWR_MGMT_1   = 0x6B;
constexpr uint8_t REG_WHO_AM_I     = 0x75;

// Scale factors for +/-4g (8192 LSB/g) and +/-500 deg/s (65.5 LSB/(deg/s))
constexpr float ACCEL_LSB_TO_MS2 = 9.80665f / 8192.0f;
constexpr float GYRO_LSB_TO_RADS = ((float)M_PI / 180.0f) / 65.5f;
} // namespace

ImuSensor::ImuSensor(TwoWire &primaryBus, TwoWire &secondaryBus)
    : primaryBus_(primaryBus), secondaryBus_(secondaryBus) {}

bool ImuSensor::writeReg(TwoWire &bus, uint8_t addr, uint8_t reg, uint8_t val) {
    bus.beginTransmission(addr);
    bus.write(reg);
    bus.write(val);
    return (bus.endTransmission() == 0);
}

bool ImuSensor::readRegs(TwoWire &bus, uint8_t addr, uint8_t reg, uint8_t *buf, size_t len) {
    bus.beginTransmission(addr);
    bus.write(reg);
    // MPU6050 & clones require Repeated-START (false) to hold the register pointer for burst read!
    if (bus.endTransmission(false) != 0) {
        return false;
    }
    size_t got = bus.requestFrom((int)addr, (int)len, (int)true);
    if (got != len) {
        return false;
    }
    for (size_t i = 0; i < len; i++) {
        buf[i] = bus.read();
    }
    return true;
}

bool ImuSensor::tryInitOnBus(TwoWire &bus, bool isSecondary, RobotState &state) {
    const uint8_t addrs[2] = {0x68, 0x69};
    for (int i = 0; i < 2; i++) {
        uint8_t a = addrs[i];
        bus.beginTransmission(a);
        if (bus.endTransmission() != 0) {
            continue;
        }

        // Read WHO_AM_I (accepts genuine 0x68 AND common clones: 0x69, 0x70, 0x71, 0x72, 0x98, etc.)
        uint8_t who = 0x00;
        if (!readRegs(bus, a, REG_WHO_AM_I, &who, 1) || who == 0x00 || who == 0xFF) {
            continue;
        }

        // Wake up MPU6050/6500/clone from sleep (clock source = PLL with X gyro)
        if (!writeReg(bus, a, REG_PWR_MGMT_1, 0x01)) {
            continue;
        }
        delay(20);

        // Configure 21 Hz DLPF (rejects 50 Hz servo vibration!), +/-500 deg/s gyro, +/-4g accel
        writeReg(bus, a, REG_SMPLRT_DIV,   0x04); // ~200 Hz internal sample rate
        writeReg(bus, a, REG_CONFIG,       0x04); // DLPF ~21 Hz
        writeReg(bus, a, REG_GYRO_CONFIG,  0x08); // +/-500 deg/s (FS_SEL = 1)
        writeReg(bus, a, REG_ACCEL_CONFIG, 0x08); // +/-4g        (AFS_SEL = 1)
        delay(10);

        // Quick ~45ms static gyro bias calibration on boot
        float sumGx = 0.0f, sumGy = 0.0f, sumGz = 0.0f;
        int valid = 0;
        for (int s = 0; s < 15; s++) {
            uint8_t raw[14];
            if (readRegs(bus, a, REG_ACCEL_XOUT_H, raw, 14)) {
                int16_t gx = (int16_t)((raw[8] << 8) | raw[9]);
                int16_t gy = (int16_t)((raw[10] << 8) | raw[11]);
                int16_t gz = (int16_t)((raw[12] << 8) | raw[13]);
                sumGx += gx * GYRO_LSB_TO_RADS;
                sumGy += gy * GYRO_LSB_TO_RADS;
                sumGz += gz * GYRO_LSB_TO_RADS;
                valid++;
            }
            delay(3);
        }

        if (valid == 0) {
            continue;
        }

        activeBus_      = &bus;
        addr_           = a;
        whoAmI_         = who;
        onSecondaryBus_ = isSecondary;
        connected_      = true;
        gyroBiasX_      = sumGx / (float)valid;
        gyroBiasY_      = sumGy / (float)valid;
        gyroBiasZ_      = sumGz / (float)valid;

        state.imu.connected = true;
        state.imu.i2cAddr   = a;
        filterInitialized_  = false;
        lastReadUs_         = micros();
        return true;
    }
    return false;
}

bool ImuSensor::begin(RobotState &state) {
    connected_ = false;
    activeBus_ = nullptr;
    whoAmI_    = 0x00;
    state.imu.connected = false;

    if (tryInitOnBus(primaryBus_, false, state)) {
        return true;
    }
    if (&secondaryBus_ != &primaryBus_ && tryInitOnBus(secondaryBus_, true, state)) {
        return true;
    }
    return false;
}

void ImuSensor::mapSensorToRobot(int mountRot, bool mountFlip,
                                 float sx, float sy, float sz,
                                 float gx, float gy, float gz,
                                 float &ax, float &ay, float &az,
                                 float &pitchRateDps, float &rollRateDps) const {
    if (mountFlip) {
        sy = -sy;
        sz = -sz;
        gy = -gy;
        gz = -gz;
    }

    float wx = 0.0f;
    float wy = 0.0f;
    switch (mountRot & 3) {
        case 0: // X arrow points FORWARD, Y points LEFT
            ax =  sx; ay =  sy; az = sz;
            wx =  gx; wy =  gy;
            break;
        case 1: // X arrow points RIGHT, Y points FORWARD (AskalBot default!)
            ax =  sy; ay = -sx; az = sz;
            wx =  gy; wy = -gx;
            break;
        case 2: // X arrow points BACKWARD, Y points RIGHT
            ax = -sx; ay = -sy; az = sz;
            wx = -gx; wy = -gy;
            break;
        case 3: // X arrow points LEFT, Y points BACKWARD
        default:
            ax = -sy; ay =  sx; az = sz;
            wx = -gy; wy =  gx;
            break;
    }

    pitchRateDps = -radToDeg(wy);
    rollRateDps  =  radToDeg(wx);
}

void ImuSensor::poll(RobotState &state) {
    if (!connected_ || !activeBus_) return;

    uint8_t raw[14];
    if (!readRegs(*activeBus_, addr_, REG_ACCEL_XOUT_H, raw, 14)) {
        return;
    }

    int16_t rawAx = (int16_t)((raw[0] << 8) | raw[1]);
    int16_t rawAy = (int16_t)((raw[2] << 8) | raw[3]);
    int16_t rawAz = (int16_t)((raw[4] << 8) | raw[5]);
    int16_t rawGx = (int16_t)((raw[8] << 8) | raw[9]);
    int16_t rawGy = (int16_t)((raw[10] << 8) | raw[11]);
    int16_t rawGz = (int16_t)((raw[12] << 8) | raw[13]);

    unsigned long nowUs = micros();
    float dtSec = (nowUs - lastReadUs_) * 1e-6f;
    lastReadUs_ = nowUs;
    if (dtSec <= 0.0005f || dtSec > 0.25f) {
        dtSec = 0.015f;
    }

    float ax = 0.0f, ay = 0.0f, az = 9.81f;
    float pRateDps = 0.0f, rRateDps = 0.0f;
    mapSensorToRobot(
        state.imu.mountRot,
        state.imu.mountFlip,
        rawAx * ACCEL_LSB_TO_MS2,
        rawAy * ACCEL_LSB_TO_MS2,
        rawAz * ACCEL_LSB_TO_MS2,
        rawGx * GYRO_LSB_TO_RADS - gyroBiasX_,
        rawGy * GYRO_LSB_TO_RADS - gyroBiasY_,
        rawGz * GYRO_LSB_TO_RADS - gyroBiasZ_,
        ax, ay, az,
        pRateDps, rRateDps
    );

    float accPitchDeg = radToDeg(atan2f(ax, sqrtf(ay * ay + az * az)));
    float accRollDeg  = radToDeg(atan2f(ay, az));

    if (!filterInitialized_) {
        rawPitch_ = accPitchDeg;
        rawRoll_  = accRollDeg;
        smoothPitchRate_ = 0.0f;
        smoothRollRate_  = 0.0f;
        float pRad0 = degToRad(rawPitch_);
        float rRad0 = degToRad(rawRoll_);
        linBiasX_ = ax - 9.80665f * sinf(pRad0);
        linBiasY_ = ay - 9.80665f * sinf(rRad0) * cosf(pRad0);
        smoothLinX_ = 0.0f;
        smoothLinY_ = 0.0f;
        filterInitialized_ = true;
    } else {
        constexpr float ALPHA = 0.96f;
        rawPitch_ = ALPHA * (rawPitch_ + pRateDps * dtSec) + (1.0f - ALPHA) * accPitchDeg;
        rawRoll_  = ALPHA * (rawRoll_  + rRateDps * dtSec) + (1.0f - ALPHA) * accRollDeg;
        smoothPitchRate_ = smoothPitchRate_ * 0.55f + pRateDps * 0.45f;
        smoothRollRate_  = smoothRollRate_  * 0.55f + rRateDps * 0.45f;

        // Gravity-compensated horizontal linear acceleration (detects flat slippery-floor slides!)
        float pRad = degToRad(rawPitch_);
        float rRad = degToRad(rawRoll_);
        float rawLinX = ax - 9.80665f * sinf(pRad);
        float rawLinY = ay - 9.80665f * sinf(rRad) * cosf(pRad);
        // Slow adaptive baseline strips static sensor bias so resting linear accel stays ~0.00 m/s^2
        linBiasX_ += (rawLinX - linBiasX_) * 0.02f;
        linBiasY_ += (rawLinY - linBiasY_) * 0.02f;
        // Snappy 0.70 weight preserves crisp short hand-push/slide peaks!
        smoothLinX_ = smoothLinX_ * 0.30f + (rawLinX - linBiasX_) * 0.70f;
        smoothLinY_ = smoothLinY_ * 0.30f + (rawLinY - linBiasY_) * 0.70f;
    }

    if (state.imu.calibRequested) {
        state.imu.pitchOffsetDeg = rawPitch_;
        state.imu.rollOffsetDeg  = rawRoll_;
        state.imu.calibRequested = false;
    }

    float pitchTrimmed = rawPitch_ - state.imu.pitchOffsetDeg;
    float rollTrimmed  = rawRoll_  - state.imu.rollOffsetDeg;

    state.imu.rawPitchDeg  = rawPitch_;
    state.imu.rawRollDeg   = rawRoll_;
    state.imu.pitchDeg     = pitchTrimmed;
    state.imu.rollDeg      = rollTrimmed;
    state.imu.pitchRateDps = smoothPitchRate_;
    state.imu.rollRateDps  = smoothRollRate_;
    state.imu.accelX       = ax;
    state.imu.accelY       = ay;
    state.imu.accelZ       = az;
    state.imu.linAccX      = smoothLinX_;
    state.imu.linAccY      = smoothLinY_;
    state.imu.tippedOver   = (fabsf(pitchTrimmed) > 60.0f || fabsf(rollTrimmed) > 60.0f);
}
