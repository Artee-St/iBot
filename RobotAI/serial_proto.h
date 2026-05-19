// RobotAI/serial_proto.h — COBS codec and frame handling
#ifndef ROBOTAI_SERIAL_PROTO_H
#define ROBOTAI_SERIAL_PROTO_H

#include <Arduino.h>
#include "config.h"

// Frame commands
enum CMD : uint8_t {
    CMD_AUDIO_CHUNK    = 0x10,
    CMD_AUDIO_DONE     = 0x11,
    CMD_HEARTBEAT      = 0x12,
    CMD_EMOTION        = 0x20,
    CMD_TTS_AUDIO      = 0x21,
    CMD_TTS_DONE       = 0x22,
    CMD_HEARTBEAT_ACK  = 0x23,
    CMD_DIAG_DISPLAY   = 0x24,
    CMD_DIAG_SPEAKER   = 0x25,
    CMD_DIAG_MIC_START = 0x26,
    CMD_DIAG_MIC_STOP  = 0x27,
};

#define FRAME_DELIMITER 0x00
#define MAX_PAYLOAD 1016
#define HEADER_SIZE 4
#define RX_BUFFER_SIZE 2048

struct Frame {
    uint8_t cmd;
    uint8_t seq;
    uint16_t len;
    uint8_t payload[MAX_PAYLOAD];
};

// COBS encode: returns encoded length, writes to dst (must be at least src_len + src_len/254 + 2)
static size_t cobs_encode(const uint8_t* src, size_t len, uint8_t* dst) {
    if (len == 0) {
        dst[0] = 0x01;
        dst[1] = 0x00;
        return 2;
    }
    size_t read_idx = 0, write_idx = 1;
    uint8_t code = 1;
    while (read_idx < len) {
        if (src[read_idx] == 0) {
            dst[write_idx - code] = code;
            code = 1;
            dst[write_idx++] = 0;
            read_idx++;
        } else {
            dst[write_idx++] = src[read_idx++];
            code++;
            if (code == 0xFF) {
                dst[write_idx - code] = code;
                code = 1;
                dst[write_idx++] = 0;
            }
        }
    }
    dst[write_idx - code] = code;
    dst[write_idx++] = 0x00;
    return write_idx;
}

// COBS decode: returns decoded length, writes to dst
static size_t cobs_decode(const uint8_t* src, size_t len, uint8_t* dst) {
    if (src[len - 1] != 0x00) return 0;
    size_t read_idx = 0, write_idx = 0;
    while (read_idx < len - 1) {
        uint8_t code = src[read_idx++];
        for (uint8_t i = 1; i < code; i++) {
            if (read_idx >= len - 1) return write_idx;
            dst[write_idx++] = src[read_idx++];
        }
        if (code < 0xFF && read_idx < len - 1) {
            dst[write_idx++] = 0;
        }
    }
    return write_idx;
}

// XOR checksum
static uint8_t compute_checksum(const uint8_t* data, size_t len) {
    uint8_t c = 0;
    for (size_t i = 0; i < len; i++) c ^= data[i];
    return c;
}

// Build and send a frame
static void send_frame(uint8_t cmd, uint8_t seq, const uint8_t* payload, uint16_t payload_len) {
    uint8_t pre_cobs[HEADER_SIZE + MAX_PAYLOAD + 1]; // +1 for checksum
    pre_cobs[0] = cmd;
    pre_cobs[1] = seq;
    pre_cobs[2] = payload_len & 0xFF;
    pre_cobs[3] = (payload_len >> 8) & 0xFF;
    memcpy(pre_cobs + HEADER_SIZE, payload, payload_len);
    pre_cobs[HEADER_SIZE + payload_len] = compute_checksum(pre_cobs, HEADER_SIZE + payload_len);

    uint8_t encoded[RX_BUFFER_SIZE];
    size_t enc_len = cobs_encode(pre_cobs, HEADER_SIZE + payload_len + 1, encoded);
    Serial.write(encoded, enc_len);
}

// Receiver state
static uint8_t rx_buffer[RX_BUFFER_SIZE];
static size_t rx_pos = 0;
static int32_t last_recv_seq = -1;

// Try to read one frame. Returns true if a frame was decoded.
static bool read_frame(Frame& frame) {
    while (Serial.available()) {
        uint8_t b = Serial.read();
        rx_buffer[rx_pos++] = b;
        if (b == FRAME_DELIMITER) {
            uint8_t decoded[HEADER_SIZE + MAX_PAYLOAD + 1];
            size_t dec_len = cobs_decode(rx_buffer, rx_pos, decoded);
            rx_pos = 0;

            if (dec_len < HEADER_SIZE + 1) continue;

            frame.cmd = decoded[0];
            frame.seq = decoded[1];
            frame.len = decoded[2] | (decoded[3] << 8);

            if (frame.len > MAX_PAYLOAD) continue;

            uint8_t expected_cs = compute_checksum(decoded, HEADER_SIZE + frame.len);
            if (decoded[HEADER_SIZE + frame.len] != expected_cs) continue;

            memcpy(frame.payload, decoded + HEADER_SIZE, frame.len);

            if (last_recv_seq >= 0) {
                int32_t expected = (last_recv_seq + 1) & 0xFF;
                if (frame.seq != (uint8_t)expected) {
                    // Sequence gap (dropped frames) — log and continue
                }
            }
            last_recv_seq = frame.seq;

            return true;
        }
        if (rx_pos >= RX_BUFFER_SIZE) rx_pos = 0; // overflow reset
    }
    return false;
}

#endif
