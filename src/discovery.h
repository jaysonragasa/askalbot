#pragma once

#include "robot_types.h"
#include "servo_driver.h"
#include <WiFiUdp.h>

class DiscoveryService {
public:
    explicit DiscoveryService(uint16_t port = DISCOVERY_UDP_PORT);

    void begin();
    void poll(RobotState &state, ServoDriver &servos, unsigned long nowMs);

private:
    void broadcastBeacon(const RobotState &state, IPAddress targetIp, uint16_t targetPort);
    void handleCommandPacket(const char *json, RobotState &state, ServoDriver &servos, unsigned long nowMs);

    static bool extractStringField(const char *json, const char *key, char *out, size_t outSize);
    static bool extractFloatField(const char *json, const char *key, float &outVal);
    static bool extractIntField(const char *json, const char *key, int &outVal);

    uint16_t port_;
    WiFiUDP  udp_;
    bool     started_ = false;
    unsigned long lastBeaconMs_ = 0;
};
