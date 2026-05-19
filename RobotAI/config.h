// RobotAI/config.h — Pin definitions and constants
#ifndef ROBOTAI_CONFIG_H
#define ROBOTAI_CONFIG_H

// I2S Microphone (INMP441)
#define I2S_MIC_SCK      14
#define I2S_MIC_WS       15
#define I2S_MIC_SD       32

// I2S Speaker (MAX98357A)
#define I2S_SPKR_BCLK    26
#define I2S_SPKR_LRC     25
#define I2S_SPKR_DIN     33

// OLED (I2C)
#define OLED_SDA         21
#define OLED_SCL         22
#define OLED_ADDR        0x3C

// Button
#define BUTTON_PIN       0

// Audio
#define SAMPLE_RATE      16000
#define AUDIO_CHUNK_SIZE 512
#define SILENCE_TIMEOUT_MS 2000
#define SILENCE_THRESHOLD 500  // RMS threshold for silence detection

// Serial
#define SERIAL_BAUD      921600
#define HEARTBEAT_MS     2000
#define HEARTBEAT_MISSED_MAX 3

#endif
