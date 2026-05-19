// RobotAI/state_machine.h — State machine
#ifndef ROBOTAI_STATE_MACHINE_H
#define ROBOTAI_STATE_MACHINE_H

#include <Arduino.h>
#include "emotions.h"

enum RobotState {
    STATE_IDLE,
    STATE_LISTENING,
    STATE_THINKING,
    STATE_SPEAKING
};

static RobotState robot_state = STATE_IDLE;
static uint8_t last_emotion = EMOTION_DEFAULT;

const char* state_name(RobotState s) {
    switch (s) {
        case STATE_IDLE:      return "IDLE";
        case STATE_LISTENING: return "LISTENING";
        case STATE_THINKING:  return "THINKING";
        case STATE_SPEAKING:  return "SPEAKING";
        default:              return "UNKNOWN";
    }
}

#endif
