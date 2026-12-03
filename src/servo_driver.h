#pragma once

#include "robot_types.h"
#include <Adafruit_PWMServoDriver.h>
#include <Wire.h>

class ServoDriver {
public:
    explicit ServoDriver(TwoWire &bus, uint8_t i2cAddr = 0x40);

    bool begin(RobotState &state);

    // Immediately turns PWM OFF (0% duty) on all 16 PCA9685 channels — works for MG996R & MG90S
    void disableAll(RobotState &state);

    // Converts angle (deg, 90=ZERO) -> offset -> invert -> pulseUs -> write-only PCA9685 PWM
    void setAngle(RobotState &state, const ServoConfig &servo, float angle,
                  int legIndex, int jointIndex, bool applyOffset = true);

    // Slews all 12 servos toward targetAngle (no-op when DISARMED; completes soft-disarm PWM cut)
    void stepWithSpeedLimit(RobotState &state, float dtSec, unsigned long nowMs);

private:
    TwoWire &wire_;
    uint8_t addr_;
    Adafruit_PWMServoDriver pwm_;
};
