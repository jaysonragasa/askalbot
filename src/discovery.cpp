#include "discovery.h"
#include <WiFi.h>
#include <stdlib.h>
#include <string.h>

DiscoveryService::DiscoveryService(uint16_t port) : port_(port) {}

void DiscoveryService::begin() {
    udp_.stop();
    if (udp_.begin(port_)) {
        started_ = true;
    }
}

void DiscoveryService::broadcastBeacon(const RobotState &state, IPAddress targetIp, uint16_t targetPort) {
    String payload = "{";
    payload += "\"app\":\"askalbot\",";
    payload += "\"id\":\"" + String(state.binding.robotId) + "\",";
    payload += "\"name\":\"" + state.binding.robotName + "\",";
    payload += "\"ip\":\"" + state.telemetry.activeIpStr + "\",";
    payload += "\"mode\":\"" + String(modeToString(state.currentMode)) + "\",";
    payload += "\"armed\":" + String(state.armed ? "true" : "false") + ",";
    payload += "\"disarming\":" + String(state.disarmingPending ? "true" : "false") + ",";
    payload += "\"boundTo\":\"" + state.binding.boundControllerId + "\"";
    payload += "}";

    udp_.beginPacket(targetIp, targetPort);
    udp_.write((const uint8_t *)payload.c_str(), payload.length());
    udp_.endPacket();
}

bool DiscoveryService::extractStringField(const char *json, const char *key, char *out, size_t outSize) {
    char pattern[32];
    snprintf(pattern, sizeof(pattern), "\"%s\":\"", key);
    const char *p = strstr(json, pattern);
    if (!p) return false;
    p += strlen(pattern);
    size_t i = 0;
    while (*p && *p != '"' && i + 1 < outSize) {
        out[i++] = *p++;
    }
    out[i] = '\0';
    return true;
}

bool DiscoveryService::extractFloatField(const char *json, const char *key, float &outVal) {
    char pattern[32];
    snprintf(pattern, sizeof(pattern), "\"%s\":", key);
    const char *p = strstr(json, pattern);
    if (!p) return false;
    p += strlen(pattern);
    while (*p == ' ') p++;
    char *endPtr = nullptr;
    float v = strtof(p, &endPtr);
    if (endPtr == p) return false;
    outVal = v;
    return true;
}

bool DiscoveryService::extractIntField(const char *json, const char *key, int &outVal) {
    float f = 0.0f;
    if (!extractFloatField(json, key, f)) return false;
    outVal = (int)f;
    return true;
}

void DiscoveryService::handleCommandPacket(const char *json, RobotState &state,
                                           ServoDriver &servos, unsigned long nowMs) {
    // Only bound robots respond to fast UDP fleet / swarm control packets!
    if (state.binding.boundControllerId.length() == 0) {
        return;
    }

    char ctrl[32]   = "";
    char target[24] = "";
    char cmd[24]    = "";
    if (!extractStringField(json, "ctrl", ctrl, sizeof(ctrl))) return;
    if (state.binding.boundControllerId != ctrl) return; // Ignore other controllers!
    if (!extractStringField(json, "target", target, sizeof(target))) return;
    if (!extractStringField(json, "cmd", cmd, sizeof(cmd))) return;

    bool isGroup = (strcmp(target, "ALL") == 0);
    bool isMe    = (strcmp(target, state.binding.robotId) == 0);

    // Heartbeat stays alive whenever our paired controller is broadcasting to the fleet
    state.touchHeartbeat();

    if (!isGroup && !isMe) {
        // Our controller is currently driving a different single bot in the fleet:
        // keep this robot safely parked (zero motion) and clear active badge
        state.binding.groupActive    = false;
        state.binding.selectedActive = false;
        state.zeroMotionInputs();
        return;
    }

    state.binding.groupActive    = isGroup;
    state.binding.selectedActive = !isGroup;

    if (strcmp(cmd, "ping") == 0) {
        return;
    }

    if (strcmp(cmd, "wifi") == 0) {
        // Live Wi-Fi Handoff command from Anbernic CONNECTION tab!
        // ("Hey! Connect to ASKAL-CTRL now!" or "Hey! Reconnect to Home WiFi!")
        char wmode[16] = "";
        if (extractStringField(json, "mode", wmode, sizeof(wmode))) {
            if (strcmp(wmode, "ap") == 0) {
                state.telemetry.pendingWifiSwitch = WIFI_SWITCH_CTRL_AP;
            } else if (strcmp(wmode, "home") == 0) {
                state.telemetry.pendingWifiSwitch = WIFI_SWITCH_HOME;
            }
        }
        return;
    }

    if (strcmp(cmd, "estop") == 0) {
        state.triggerEmergencyStopToStand();
        return;
    }

    if (strcmp(cmd, "arm") == 0) {
        int armedInt = 0;
        int forceInt = 0;
        if (!extractIntField(json, "armed", armedInt)) return;
        extractIntField(json, "force", forceInt);
        if (armedInt != 0) {
            if (!state.armed || state.disarmingPending) {
                state.armIntoSleep();
            }
        } else {
            if (forceInt != 0) {
                servos.disableAll(state);
            } else {
                state.beginSoftDisarm(nowMs);
            }
        }
        return;
    }

    if (strcmp(cmd, "mode") == 0) {
        char m[16] = "";
        if (!extractStringField(json, "mode", m, sizeof(m))) return;
        if (!state.armed) return; // Safety lock: ignore mode switches while disarmed
        state.disarmingPending = false;
        if (strcmp(m, "STAND") == 0) {
            state.currentMode = MODE_STAND;
            if (state.screen.eyeMood == EYE_MOOD_SLEEP) {
                state.screen.eyeMood = EYE_MOOD_NORMAL;
            }
        } else if (strcmp(m, "WALK") == 0) {
            state.currentMode = MODE_WALK;
            state.lastActiveGait = MODE_WALK;
            if (state.screen.eyeMood == EYE_MOOD_SLEEP) {
                state.screen.eyeMood = EYE_MOOD_NORMAL;
            }
        } else if (strcmp(m, "TROT") == 0) {
            state.currentMode = MODE_TROT;
            state.lastActiveGait = MODE_TROT;
            if (state.screen.eyeMood == EYE_MOOD_SLEEP) {
                state.screen.eyeMood = EYE_MOOD_NORMAL;
            }
        } else if (strcmp(m, "SLEEP") == 0) {
            state.currentMode = MODE_SLEEP;
            state.screen.eyeMood = EYE_MOOD_SLEEP;
            state.zeroMotionInputs();
        }
        return;
    }

    if (strcmp(cmd, "imu") == 0) {
        int val = 0;
        if (extractIntField(json, "bal", val)) {
            state.imu.balanceEnabled = (val != 0);
        }
        if (extractIntField(json, "push", val)) {
            state.imu.pushRecoveryEnabled = (val != 0);
        }
        return;
    }

    if (strcmp(cmd, "ctrl") == 0) {
        if (!state.armed || state.disarmingPending) {
            state.zeroMotionInputs();
            return;
        }
        float v = 0.0f;
        int stepInt = 0;
        if (extractFloatField(json, "fwd", v))    state.input.joyFwd    = constrain(v, -1.0f, 1.0f);
        if (extractFloatField(json, "turn", v))   state.input.joyTurn   = constrain(v, -1.0f, 1.0f);
        if (extractFloatField(json, "strafe", v)) state.input.joyStrafe = constrain(v, -1.0f, 1.0f);
        if (extractFloatField(json, "pitch", v))  state.input.joyPitch  = constrain(v, -1.0f, 1.0f);
        if (extractFloatField(json, "roll", v))   state.input.joyRoll   = constrain(v, -1.0f, 1.0f);
        if (extractIntField(json, "step", stepInt)) state.input.stepInPlace = (stepInt != 0);

        // Optional Live Dance / Pose Body Shifts, Body Yaw & Per-Leg 3D Foot Offsets (reset to 0 when omitted!)
        state.input.bodyShiftX = extractFloatField(json, "sx", v)  ? constrain(v, -35.0f, 35.0f) : 0.0f;
        state.input.bodyShiftY = extractFloatField(json, "sy", v)  ? constrain(v, -30.0f, 30.0f) : 0.0f;
        state.input.bodyShiftZ = extractFloatField(json, "sz", v)  ? constrain(v, -30.0f, 40.0f) : 0.0f;
        state.input.bodyYawDeg = extractFloatField(json, "yaw", v) ? constrain(v, -22.0f, 22.0f) : 0.0f;
        const char *liftKeys[NUM_LEGS] = {"l0", "l1", "l2", "l3"};
        const char *fxKeys[NUM_LEGS]   = {"fx0", "fx1", "fx2", "fx3"};
        const char *fyKeys[NUM_LEGS]   = {"fy0", "fy1", "fy2", "fy3"};
        for (int i = 0; i < NUM_LEGS; i++) {
            state.input.legLift[i] = extractFloatField(json, liftKeys[i], v) ? constrain(v, 0.0f, 65.0f)   : 0.0f;
            state.input.footX[i]   = extractFloatField(json, fxKeys[i], v)   ? constrain(v, -38.0f, 38.0f) : 0.0f;
            state.input.footY[i]   = extractFloatField(json, fyKeys[i], v)   ? constrain(v, -32.0f, 32.0f) : 0.0f;
        }
        return;
    }
}

void DiscoveryService::poll(RobotState &state, ServoDriver &servos, unsigned long nowMs) {
    bool wifiUp = (WiFi.status() == WL_CONNECTED) || state.telemetry.isFallbackAP;
    if (!started_ || state.telemetry.isOTAUpdating || !wifiUp) {
        return;
    }

    // Drain up to 6 queued UDP packets per loop tick for ultra-low latency swarm sync
    for (int p = 0; p < 6; p++) {
        int packetSize = udp_.parsePacket();
        if (packetSize <= 0) break;

        char buf[512];
        int len = udp_.read(buf, sizeof(buf) - 1);
        if (len <= 0) continue;
        buf[len] = '\0';

        if (strncmp(buf, "ASKAL_DISCOVER", 14) == 0) {
            broadcastBeacon(state, udp_.remoteIP(), udp_.remotePort());
            broadcastBeacon(state, IPAddress(255, 255, 255, 255), port_);
        } else if (strstr(buf, "\"askalbot_cmd\"") != nullptr) {
            handleCommandPacket(buf, state, servos, nowMs);
        }
    }

    // Periodic 1 Hz LAN broadcast beacon so controllers see every robot's live state
    if ((long)(nowMs - lastBeaconMs_) >= 1000L) {
        lastBeaconMs_ = nowMs;
        broadcastBeacon(state, IPAddress(255, 255, 255, 255), port_);
        // Also unicast straight to gateway (which IS the Anbernic 192.168.50.1 in Outdoor AP mode!)
        IPAddress gw = WiFi.gatewayIP();
        if (!state.telemetry.isFallbackAP && gw != IPAddress(0, 0, 0, 0)) {
            broadcastBeacon(state, gw, port_);
        }
    }
}
