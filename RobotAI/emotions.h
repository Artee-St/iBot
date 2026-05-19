// RobotAI/emotions.h — OLED display and RoboEyes management
#ifndef ROBOTAI_EMOTIONS_H
#define ROBOTAI_EMOTIONS_H

#include <Arduino.h>
#include <Wire.h>
#include <Adafruit_SSD1306.h>
#include <FluxGarage_RoboEyes.h>
#include "config.h"

static Adafruit_SSD1306 display(128, 64, &Wire, -1);
static roboEyes eyes;

// Emotion wire values
#define EMOTION_HAPPY   0x00
#define EMOTION_TIRED   0x01
#define EMOTION_ANGRY   0x02
#define EMOTION_DEFAULT 0x03

void emotions_init() {
    Wire.begin(OLED_SDA, OLED_SCL);
    if (!display.begin(SSD1306_SWITCHCAPVCC, OLED_ADDR)) {
        // If OLED fails, continue without it
        return;
    }
    display.clearDisplay();

    eyes.begin(128, 64, 100);
    eyes.setAutoblinker(ON, 3, 2);
    eyes.setIdleMode(ON, 2, 2);
    eyes.setWidth(35, 35);
    eyes.setHeight(35, 35);
    eyes.setBorderradius(20, 20);
    eyes.setSpacebetween(15);
    eyes.setCuriosity(ON);
}

void emotions_update() {
    eyes.update();
}

void set_emotion(uint8_t emotion_val) {
    switch (emotion_val) {
        case EMOTION_HAPPY:   eyes.setMood(HAPPY); break;
        case EMOTION_TIRED:   eyes.setMood(TIRED); break;
        case EMOTION_ANGRY:   eyes.setMood(ANGRY); break;
        default:              eyes.setMood(DEFAULT); break;
    }
}

void emotions_set_listening() {
    eyes.setWidth(40, 40);
    eyes.setCuriosity(OFF);
    eyes.setMood(DEFAULT);
}

void emotions_set_thinking() {
    eyes.setWidth(35, 35);
    eyes.setPosition(N);
    eyes.setAutoblinker(ON, 6, 3); // slower blinks
}

void emotions_set_idle(uint8_t last_emotion) {
    eyes.setWidth(35, 35);
    eyes.setPosition(DEFAULT);
    eyes.setAutoblinker(ON, 3, 2);
    eyes.setIdleMode(ON, 2, 2);
    eyes.setCuriosity(ON);
    set_emotion(last_emotion);
}

#endif
