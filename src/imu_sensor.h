#pragma once

#include "robot_types.h"
#include <Wire.h>

class ImuSensor {
public:
    ImuSensor(TwoWire &primaryBus, TwoWire &secondaryBus);

    // Probes primaryBus (Wire1) then secondaryBus (Wire) for 0x68/0x69 (supports genuine & clone MPU6050/6500!)
    bool begin(RobotState &state);

    // Non-blocking register-level read + complementary filter update
    void poll(RobotState &state);

    bool isConnected() const { return connected_; }
    bool isOnSecondaryBus() const { return onSecondaryBus_; }
    uint8_t whoAmI() const { return whoAmI_; }

private:
    bool writeReg(TwoWire &bus, uint8_t addr, uint8_t reg, uint8_t val);
    bool readRegs(TwoWire &bus, uint8_t addr, uint8_t reg, uint8_t *buf, size_t len);
    bool tryInitOnBus(TwoWire &bus, bool isSecondary, RobotState &state);

    void mapSensorToRobot(int mountRot, bool mountFlip,
                          float sx, float sy, float sz,
                          float gx, float gy, float gz,
                          float &ax, float &ay, float &az,
                          float &pitchRateDps, float &rollRateDps) const;

    TwoWire &primaryBus_;
    TwoWire &secondaryBus_;
    TwoWire *activeBus_ = nullptr;
    bool connected_ = false;
    bool onSecondaryBus_ = false;
    uint8_t addr_ = 0x68;
    uint8_t whoAmI_ = 0x00;

    bool filterInitialized_ = false;
    unsigned long lastReadUs_ = 0;

    float gyroBiasX_ = 0.0f;
    float gyroBiasY_ = 0.0f;
    float gyroBiasZ_ = 0.0f;

    float rawPitch_ = 0.0f;
    float rawRoll_  = 0.0f;
    float smoothPitchRate_ = 0.0f;
    float smoothRollRate_  = 0.0f;
    float linBiasX_ = 0.0f;
    float linBiasY_ = 0.0f;
    float smoothLinX_ = 0.0f;
    float smoothLinY_ = 0.0f;
};
