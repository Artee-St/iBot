// RobotAI/audio.h — I2S microphone and speaker
#ifndef ROBOTAI_AUDIO_H
#define ROBOTAI_AUDIO_H

#include <Arduino.h>
#include <driver/i2s.h>
#include "config.h"
#include "serial_proto.h"

// I2S port numbers
#define I2S_MIC_PORT  I2S_NUM_0
#define I2S_SPKR_PORT I2S_NUM_1

static uint8_t mic_dma_buf[2][AUDIO_CHUNK_SIZE];
static int current_mic_buf = 0;
static bool mic_streaming = false;

void audio_mic_init() {
    i2s_config_t mic_config = {
        .mode = (i2s_mode_t)(I2S_MODE_MASTER | I2S_MODE_RX),
        .sample_rate = SAMPLE_RATE,
        .bits_per_sample = I2S_BITS_PER_SAMPLE_16BIT,
        .channel_format = I2S_CHANNEL_FMT_ONLY_LEFT,
        .communication_format = I2S_COMM_FORMAT_STAND_I2S,
        .intr_alloc_flags = ESP_INTR_FLAG_LEVEL1,
        .dma_buf_count = 4,
        .dma_buf_len = AUDIO_CHUNK_SIZE / 2,
        .use_apll = false,
        .tx_desc_auto_clear = false,
        .fixed_mclk = 0
    };

    i2s_pin_config_t mic_pins = {
        .bck_io_num = I2S_MIC_SCK,
        .ws_io_num = I2S_MIC_WS,
        .data_out_num = I2S_PIN_NO_CHANGE,
        .data_in_num = I2S_MIC_SD
    };

    i2s_driver_install(I2S_MIC_PORT, &mic_config, 0, NULL);
    i2s_set_pin(I2S_MIC_PORT, &mic_pins);
}

void audio_speaker_init() {
    i2s_config_t spkr_config = {
        .mode = (i2s_mode_t)(I2S_MODE_MASTER | I2S_MODE_TX),
        .sample_rate = SAMPLE_RATE,
        .bits_per_sample = I2S_BITS_PER_SAMPLE_16BIT,
        .channel_format = I2S_CHANNEL_FMT_ONLY_LEFT,
        .communication_format = I2S_COMM_FORMAT_STAND_I2S,
        .intr_alloc_flags = ESP_INTR_FLAG_LEVEL1,
        .dma_buf_count = 4,
        .dma_buf_len = AUDIO_CHUNK_SIZE / 2,
        .use_apll = false,
        .tx_desc_auto_clear = true,
        .fixed_mclk = 0
    };

    i2s_pin_config_t spkr_pins = {
        .bck_io_num = I2S_SPKR_BCLK,
        .ws_io_num = I2S_SPKR_LRC,
        .data_out_num = I2S_SPKR_DIN,
        .data_in_num = I2S_PIN_NO_CHANGE
    };

    i2s_driver_install(I2S_SPKR_PORT, &spkr_config, 0, NULL);
    i2s_set_pin(I2S_SPKR_PORT, &spkr_pins);
    i2s_zero_dma_buffer(I2S_SPKR_PORT);
}

// Read one chunk from mic. Returns bytes read (0 if no data).
static size_t audio_mic_read(uint8_t* buf, size_t max_len) {
    size_t bytes_read = 0;
    esp_err_t err = i2s_read(I2S_MIC_PORT, buf, max_len, &bytes_read, 0);
    return (err == ESP_OK) ? bytes_read : 0;
}

// Write PCM data to speaker
static void audio_speaker_write(const uint8_t* data, size_t len) {
    size_t written = 0;
    i2s_write(I2S_SPKR_PORT, data, len, &written, portMAX_DELAY);
}

// Compute approximate mean-square amplitude of 16-bit PCM buffer
// (not true RMS — skips sqrt for speed; threshold tuned empirically)
static uint32_t audio_level(const uint8_t* buf, size_t len) {
    int16_t* samples = (int16_t*)buf;
    size_t count = len / 2;
    uint64_t sum = 0;
    for (size_t i = 0; i < count; i++) {
        sum += (int32_t)samples[i] * samples[i];
    }
    return (uint32_t)(sum / count);
}

#endif
