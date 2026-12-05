#pragma once

#include "robot_types.h"
#include "servo_driver.h"
#include "storage.h"
#include <WebServer.h>

class WebApi {
public:
    WebApi(RobotState &state, ServoDriver &servos, ConfigStorage &storage, uint16_t port = 80);

    void begin();
    void handleClient();
    void checkWatchdog(unsigned long nowMs);

private:
    bool isAuthorizedController();
    void sendUnauthorized();

    void handleRoot();
    void handleGetConfig();
    void handlePing();
    void handleDisconnect();
    void handleBind();
    void handleUnbind();
    void handleArm();
    void handleIdentify();
    void handleMode();
    void handleControl();
    void handlePose();
    void handleLinkage();
    void handleScreen();
    void handleImu();
    void handleI2cScan();
    void handleCalib();
    void handleCalibSave();
    void handleCalibReset();

    RobotState    &state_;
    ServoDriver   &servos_;
    ConfigStorage &storage_;
    WebServer      server_;
};
