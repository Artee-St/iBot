# ESP32 AI Robot — Hybrid Architecture Design Spec

**Date:** 2026-05-19
**Status:** Approved

## 1. Architecture Decision

**Hybrid (ESP32 + PC relay):** ESP32 handles all hardware I/O (microphone, speaker, OLED, button). PC runs the Python app as a cloud relay (STT → LLM → TTS). Communication over USB serial with a binary framed protocol.

Rationale: ESP32 has limited RAM for audio buffering and TLS. Offloading STT/LLM/TTS to the PC keeps firmware simple while keeping the robot self-contained for user interaction (mic + speaker on the robot, not the PC).

---

## 2. Hardware

| Component | Part | ESP32 Pin |
|---|---|---|
| Mic (I2S) | INMP441 | SCK=14, WS=15, SD=32 |
| Speaker (I2S) | MAX98357A | BCLK=26, LRC=25, DIN=33 |
| OLED (I2C) | SSD1306 128x64 | SDA=21, SCL=22 |
| Button | Tactile / built-in | GPIO 0 (boot button) |
| Power | USB | — |

---

## 3. Serial Protocol

Binary framed protocol over USB/UART (115200 baud). Framing: COBS with 0x00 delimiter.

### ESP32 → PC frames

| CMD byte | Value | Payload |
|---|---|---|
| `0x10` AUDIO_CHUNK | 0x10 | u16 seq + u16 len + N bytes PCM (16kHz mono S16_LE, ~512B per chunk) |
| `0x11` AUDIO_DONE | 0x11 | u16 total_chunks |
| `0x05` HEARTBEAT | 0x05 | — |

### PC → ESP32 frames

| CMD byte | Value | Payload |
|---|---|---|
| `0x02` EMOTION | 0x02 | 1 byte enum: 0=HAPPY, 1=TIRED, 2=ANGRY, 3=DEFAULT |
| `0x03` TTS_AUDIO | 0x03 | u16 seq + u16 len + N bytes MP3 data (~1KB per chunk) |
| `0x04` TTS_DONE | 0x04 | — |
| `0x06` HEARTBEAT_ACK | 0x06 | — |
| `0x07` STATE_CHANGE | 0x07 | 1 byte state: 0=IDLE, 1=LISTENING, 2=THINKING, 3=SPEAKING |

### Multi-byte fields: little-endian.

---

## 4. ESP32 Firmware

### Directory structure

```
RobotAI/
├── RobotAI.ino          — setup(), loop(), state machine
├── config.h             — pin defines, constants
├── emotions.h/cpp       — OLED + RoboEyes wrapper
├── serial_proto.h/cpp   — COBS framing, parse/send
├── audio.h/cpp          — I2S mic (INMP441) + I2S speaker (MAX98357A)
├── input.h/cpp          — button debounce, trigger detection
└── state_machine.h/cpp  — RobotState enum, transitions
```

### State machine

```
IDLE ──(button press)──→ LISTENING
LISTENING ──(silence 2s / button)──→ THINKING
THINKING ──(EMOTION received)──→ SPEAKING
SPEAKING ──(TTS_DONE received)──→ IDLE

ERROR (any state) ──(serial disconnect / timeout 10s)──→ IDLE
```

### State → OLED behavior

| State | RoboEyes |
|---|---|
| IDLE | Auto-blink + idle movement (default) |
| LISTENING | Eyes widen (`setWidth(40,40)`) + curiosity OFF |
| THINKING | Eyes look up (`setPosition(N)`) |
| SPEAKING | Emotion-based mood via `setMood()` |

### Emotions (4 total)

`SAD` removed. Mapping:

| Emotion | RoboEyes `setMood()` |
|---|---|
| HAPPY | HAPPY |
| TIRED | TIRED |
| ANGRY | ANGRY |
| DEFAULT | DEFAULT |

### Audio subsystem

- **Mic:** I2S INMP441, 16kHz mono S16_LE, double-buffered DMA. Records into ring buffer, sends 512B chunks over serial.
- **Speaker:** I2S MAX98357A, decodes MP3 chunks from serial through a software MP3 decoder (`libhelix-aac` fork or `ESP8266Audio` library), outputs via I2S.
- **Alternative (simpler):** ESP32 receives raw PCM instead of MP3 — avoids MP3 decode on ESP32. Tradeoff: larger serial bandwidth. Prefer PCM for v1, MP3 optional later.

### Configuration constants (config.h)

```cpp
#define I2S_MIC_SCK  14
#define I2S_MIC_WS   15
#define I2S_MIC_SD   32
#define I2S_SPKR_BCLK 26
#define I2S_SPKR_LRC  25
#define I2S_SPKR_DIN  33
#define OLED_SDA      21
#define OLED_SCL      22
#define BUTTON_PIN    0
#define SAMPLE_RATE   16000
#define AUDIO_CHUNK_SIZE 512
#define SERIAL_BAUD   115200
```

---

## 5. PC-Side Changes (Python)

### Files to modify

| File | Change |
|---|---|
| `modules/emotion.py` | Remove `"SAD"` from `VALID_EMOTIONS`. New set: `{HAPPY, TIRED, ANGRY, DEFAULT}` |
| `modules/llm/deepseek.py` | Update `FUNCTION_DEFINITION` enum to `["HAPPY", "TIRED", "ANGRY", "DEFAULT"]` |
| `modules/llm/llama_cpp.py` | Update `PROMPT_TEMPLATE` emotion list |
| `modules/serial_protocol.py` | **New.** COBS framing, send/receive frames per spec |
| `modules/stt.py` | Add `recognize_from_pcm(pcm_bytes: bytes) -> str` method accepting raw 16kHz mono S16_LE |
| `modules/tts.py` | Add `speak_to_serial(protocol)` mode that sends MP3 (or PCM) chunks via serial protocol |
| `main.py` | Replace mic-listen loop with serial-driven loop: receive audio chunks → STT → LLM → send emotion + TTS audio |
| `modules/llm/base.py` | `DEFAULT_RESULT` emotion changed from `"DEFAULT"` to `"DEFAULT"` (unchanged string, already compatible) |
| `tests/` | Update test expectations for 4-emotion set; add `test_serial_protocol.py` |

### New main loop flow

```
while True:
    frame = serial_proto.read_frame()
    if frame.cmd == AUDIO_CHUNK:
        audio_buffer.append(frame.payload)
    elif frame.cmd == AUDIO_DONE:
        pcm = assemble(audio_buffer)
        text = stt.recognize_from_pcm(pcm)
        result = llm.generate_reply(text)
        emotion = normalize(result["emotion"])
        serial_proto.send_emotion(emotion)
        audio_chunks = tts.synthesize_to_chunks(result["reply"])
        for chunk in audio_chunks:
            serial_proto.send_tts_chunk(chunk)
        serial_proto.send_tts_done()
```

---

## 6. Website — Guided Setup

### Aesthetic Direction

**Retro-futuristic / cyberpunk terminal.** Dark background, neon green + amber accents, monospace typography (`IBM Plex Mono`, `JetBrains Mono`), CRT scanline effect, terminal-style progress indicators. The robot is presented as a friendly AI in a cyberpunk world — playful, not dystopian.

### Tech

- Single `index.html` file in `docs/website/`
- Vanilla HTML + CSS + JS, no framework
- Web Serial API for COM port communication (Chrome/Edge)
- Inline SVG for wiring diagrams
- All assets inline (no CDN, works offline after load)

### Stage 1: Wiring Wizard

- Interactive SVG of ESP32 breadboard layout
- Left panel: step list (1-5), current step highlighted
- Right panel: breadboard diagram with current connections highlighted in neon green
- Steps: "Power the ESP32" → "Connect OLED (I2C)" → "Connect Microphone (INMP441)" → "Connect Speaker (MAX98357A)" → "Connect Button" → "Plug in USB"
- Each step shows a close-up of the pins being connected
- Bottom: "✓ Mark Complete" button
- Progress bar at top

### Stage 2: Configuration Builder

- Terminal-style form with `>` prompt prefix
- Sections: DeepSeek API Key → STT Provider → TTS Voice → Arduino Port
- Each field shows as a terminal input line: `> deepseek_api_key: [input]`
- "Test Connection" buttons trigger a fetch to the DeepSeek API (client-side)
- COM port auto-detection via Web Serial API with manual fallback
- Final output: "✓ config.yaml generated" with download button
- Also shows terminal commands to run: `pip install -r requirements.txt`, `python main.py`

### Stage 3: Diagnostic Checker

- Terminal-style test runner
- Each test runs sequentially with animated "..." then ✅ or ❌
- Tests:
  1. "Scanning COM ports..." → lists found ports
  2. "Connecting to ESP32..." → sends HEARTBEAT, waits for ACK
  3. "Testing OLED emotions..." → cycles HAPPY → TIRED → ANGRY → DEFAULT with 1s each
  4. "Testing speaker..." → sends TTS test phrase, user confirms "Did you hear: 你好，我是iBot?"
  5. "Testing microphone..." → ESP32 streams audio, shows level bar
- Summary at bottom: "3/5 passed — 2 issues found" with fix suggestions

### CSS/Visual Details

- Background: dark (#0a0a0a) with subtle noise texture (CSS `filter: noise()` or SVG feTurbulence)
- Primary text: #00ff41 (matrix green) on dark
- Accent: #ffb000 (amber) for warnings/buttons
- CRT scanline overlay (CSS repeating-linear-gradient)
- Terminal cursor blink animation on input fields
- Subtle glow (`text-shadow`) on headers
- Monospace: `'JetBrains Mono', 'Cascadia Code', 'Consolas', monospace`
- Responsive: single-column on mobile, two-column on desktop (768px+)

---

## 7. Implementation Order

1. **Emotion cleanup** — remove SAD from `emotion.py`, `deepseek.py`, `llama_cpp.py`, tests
2. **Serial protocol module** — `modules/serial_protocol.py` with COBS + frame types
3. **ESP32 firmware** — `RobotAI/` files: state machine, emotions, serial proto, audio, input
4. **PC STT + TTS adapt** — PCM input to STT, serial output from TTS
5. **`main.py` integration** — new serial-driven main loop
6. **Website** — `docs/website/index.html` guided setup flow
7. **Integration testing** — end-to-end: button press → mic → STT → LLM → TTS → OLED + speaker
