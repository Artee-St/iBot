// RobotAI/input.h — Button handling
#ifndef ROBOTAI_INPUT_H
#define ROBOTAI_INPUT_H

#include <Arduino.h>
#include "config.h"

static bool button_pressed = false;
static uint32_t last_button_time = 0;
#define DEBOUNCE_MS 50

void input_init() {
    pinMode(BUTTON_PIN, INPUT_PULLUP);
}

bool input_check_button() {
    bool state = (digitalRead(BUTTON_PIN) == LOW);
    if (state && !button_pressed && (millis() - last_button_time > DEBOUNCE_MS)) {
        button_pressed = true;
        last_button_time = millis();
        return true;
    }
    if (!state) {
        button_pressed = false;
    }
    return false;
}

#endif
