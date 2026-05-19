// RobotAI.ino — Main firmware for ESP32 AI Robot (Hybrid Architecture)
//
// State machine:
//   IDLE -> (button) -> LISTENING -> (silence/button) -> THINKING
//   THINKING -> (EMOTION received) -> SPEAKING -> (TTS_DONE) -> IDLE
//   Any state -> (3 missed heartbeats) -> IDLE

#include "config.h"
#include "serial_proto.h"
#include "emotions.h"
#include "audio.h"
#include "input.h"
#include "state_machine.h"

static uint8_t send_seq = 0;
static uint32_t last_heartbeat_sent = 0;
static uint32_t missed_heartbeats = 0;
static uint32_t state_enter_time = 0;
static uint32_t silence_start = 0;
static bool silence_detected = false;

// Audio buffer for mic recording
#define MIC_BUF_SIZE 16384
static uint8_t mic_buffer[MIC_BUF_SIZE];
static size_t mic_buf_pos = 0;
static uint16_t audio_chunk_count = 0;

// TTS playback buffer
#define TTS_BUF_SIZE 4096
static uint8_t tts_buffer[TTS_BUF_SIZE];
static size_t tts_buf_pos = 0;

void setup() {
    Serial.begin(SERIAL_BAUD);
    Serial.setRxBufferSize(RX_BUFFER_SIZE);

    emotions_init();
    audio_mic_init();
    audio_speaker_init();
    input_init();

    robot_state = STATE_IDLE;
    state_enter_time = millis();
    last_heartbeat_sent = millis();

    Serial.println("RobotAI ready");
}

void transition_to(RobotState new_state) {
    robot_state = new_state;
    state_enter_time = millis();
    silence_detected = false;
    silence_start = 0;

    switch (new_state) {
        case STATE_IDLE:
            emotions_set_idle(last_emotion);
            mic_buf_pos = 0;
            break;
        case STATE_LISTENING:
            emotions_set_listening();
            mic_buf_pos = 0;
            break;
        case STATE_THINKING:
            emotions_set_thinking();
            audio_chunk_count++;
            send_frame(CMD_AUDIO_DONE, send_seq, (uint8_t*)&audio_chunk_count, 2);
            send_seq++;
            break;
        case STATE_SPEAKING:
            tts_buf_pos = 0;
            break;
    }
}

void send_heartbeat() {
    send_frame(CMD_HEARTBEAT, send_seq, NULL, 0);
    send_seq++;
    last_heartbeat_sent = millis();
}

void loop() {
    // --- Heartbeat ---
    if (millis() - last_heartbeat_sent >= HEARTBEAT_MS) {
        send_heartbeat();
        missed_heartbeats++;
        if (missed_heartbeats > HEARTBEAT_MISSED_MAX) {
            if (robot_state != STATE_IDLE) {
                transition_to(STATE_IDLE);
            }
        }
    }

    // --- Read incoming frames from PC ---
    Frame frame;
    while (read_frame(frame)) {
        switch (frame.cmd) {
            case CMD_EMOTION:
                last_emotion = frame.payload[0];
                if (robot_state == STATE_THINKING) {
                    transition_to(STATE_SPEAKING);
                    set_emotion(last_emotion);
                }
                break;

            case CMD_TTS_AUDIO:
                if (frame.len > 0) {
                    audio_speaker_write(frame.payload, frame.len);
                }
                break;

            case CMD_TTS_DONE:
                if (robot_state == STATE_SPEAKING) {
                    transition_to(STATE_IDLE);
                }
                break;

            case CMD_HEARTBEAT_ACK:
                missed_heartbeats = 0;
                break;

            case CMD_DIAG_DISPLAY:
                set_emotion(frame.payload[0]);
                last_emotion = frame.payload[0];
                break;

            case CMD_DIAG_SPEAKER:
                if (frame.len > 0) {
                    audio_speaker_write(frame.payload, frame.len);
                }
                break;

            case CMD_DIAG_MIC_START:
                mic_streaming = true;
                break;

            case CMD_DIAG_MIC_STOP:
                mic_streaming = false;
                break;
        }
    }

    // --- State machine logic ---
    switch (robot_state) {

        case STATE_IDLE:
            if (input_check_button()) {
                transition_to(STATE_LISTENING);
            }
            break;

        case STATE_LISTENING: {
            // Record mic audio
            uint8_t chunk[AUDIO_CHUNK_SIZE];
            size_t bytes = audio_mic_read(chunk, AUDIO_CHUNK_SIZE);
            if (bytes > 0) {
                // Check for silence
                uint32_t level = audio_level(chunk, bytes);
                if (level > SILENCE_THRESHOLD) {
                    silence_start = 0;
                    silence_detected = false;
                } else if (!silence_detected) {
                    if (silence_start == 0) {
                        silence_start = millis();
                    } else if (millis() - silence_start >= SILENCE_TIMEOUT_MS) {
                        silence_detected = true;
                        transition_to(STATE_THINKING);
                        break;
                    }
                }

                // Send audio chunk
                if (mic_buf_pos + bytes <= MIC_BUF_SIZE) {
                    memcpy(mic_buffer + mic_buf_pos, chunk, bytes);
                    mic_buf_pos += bytes;
                }
                send_frame(CMD_AUDIO_CHUNK, send_seq, chunk, bytes);
                send_seq++;
                audio_chunk_count++;
            }

            // Button press ends listening
            if (input_check_button()) {
                transition_to(STATE_THINKING);
            }
            break;
        }

        case STATE_THINKING:
            // Waiting for EMOTION from PC — stay in this state
            // Timeout after 15 seconds
            if (millis() - state_enter_time > 15000) {
                transition_to(STATE_IDLE);
            }
            break;

        case STATE_SPEAKING:
            // Waiting for TTS_DONE from PC
            // Timeout after 30 seconds
            if (millis() - state_enter_time > 30000) {
                transition_to(STATE_IDLE);
            }
            break;
    }

    // --- OLED update ---
    emotions_update();
}
