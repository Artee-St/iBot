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

Binary framed protocol over USB/UART. **Baud rate: 921600** (required to sustain 16kHz 16-bit mono PCM at 32 KB/s + framing overhead).

### Framing

COBS encoding with 0x00 frame delimiter. Each frame before COBS encoding:

```
[CMD: u8] [SEQ: u8] [LEN: u16 LE] [PAYLOAD: N bytes] [CHECKSUM: u8]
```

- `CMD`: frame type
- `SEQ`: rolling sequence number (0-255, wraps), used to detect dropped frames
- `LEN`: payload length in bytes (little-endian)
- `PAYLOAD`: variable-length data (max 1016 bytes — chosen so post-COBS frame fits in 1024-byte RX buffer)
- `CHECKSUM`: XOR of all bytes from CMD through PAYLOAD (detects corruption)

Max frame size: CMD(1) + SEQ(1) + LEN(2) + max payload(1016) + CHECKSUM(1) = 1021 bytes pre-COBS. COBS worst-case adds ceil(1021/254) ≈ 5 bytes, plus 0x00 delimiter = ~1027 bytes. ESP32 UART software ring buffer: 2048 bytes (covers the theoretical max with margin). Practical frames are ~530 bytes (512-byte audio chunks + framing).

### Audio format (both directions)

**16kHz mono S16_LE PCM.** No compression for v1 — 921600 baud provides ~92 KB/s, sufficient for 32 KB/s PCM plus framing overhead. MP3/Opus optional for future bandwidth reduction.

### ESP32 → PC frames

| CMD | Value | Payload | Purpose |
|---|---|---|---|
| `0x10` AUDIO_CHUNK | 0x10 | N bytes PCM (~512B) | Microphone audio stream |
| `0x11` AUDIO_DONE | 0x11 | u16 total_chunks | End of utterance |
| `0x12` HEARTBEAT | 0x12 | — | Sent every 2s; if no ACK for 3 consecutive beats, ESP32 resets to IDLE |

### PC → ESP32 frames

| CMD | Value | Payload | Purpose |
|---|---|---|---|
| `0x20` EMOTION | 0x20 | u8 enum: 0=HAPPY, 1=TIRED, 2=ANGRY, 3=DEFAULT | Set OLED expression |
| `0x21` TTS_AUDIO | 0x21 | N bytes PCM (~512B) | Speaker audio to play |
| `0x22` TTS_DONE | 0x22 | — | End of TTS playback |
| `0x23` HEARTBEAT_ACK | 0x23 | u8 echo_seq | ACK with echoed sequence number |
| `0x24` DIAG_DISPLAY | 0x24 | u8 emotion_enum | Diagnostic: set emotion without audio (used by website Stage 3) |
| `0x25` DIAG_SPEAKER | 0x25 | u16 len + N bytes PCM | Diagnostic: play test audio (used by website Stage 3) |
| `0x26` DIAG_MIC_START | 0x26 | — | Diagnostic: start streaming mic levels |
| `0x27` DIAG_MIC_STOP | 0x27 | — | Diagnostic: stop streaming mic levels |

### Sequence number rules

- Both sides maintain independent send sequences (start at 0).
- Receiver checks SEQ against last received; gap = dropped frames (log warning, don't abort).
- HEARTBEAT_ACK echoes the SEQ from the HEARTBEAT frame it acknowledges.

---

## 4. ESP32 Firmware

### Directory structure

```
RobotAI/
├── RobotAI.ino          — setup(), loop(), state machine tick
├── config.h             — pin defines, constants
├── emotions.h           — OLED + RoboEyes wrapper, setEmotion()
├── serial_proto.h       — COBS codec, frame builder/parser
├── audio.h              — I2S mic (INMP441) + I2S speaker (MAX98357A)
├── input.h              — button debounce, trigger detection
└── state_machine.h      — RobotState enum, transition logic
```

All headers are self-contained `.h` files (Arduino-style, no `.cpp` needed — inline implementations in headers for simplicity).

### State machine

```
IDLE ──(button press)──→ LISTENING
LISTENING ──(silence 2s or button)──→ THINKING
THINKING ──(EMOTION received)──→ SPEAKING
SPEAKING ──(TTS_DONE received)──→ IDLE
any state ──(3 missed heartbeats)──→ IDLE
```

ESP32 state machine is **autonomous** — it owns its state transitions. The PC does not command state changes. The website diagnostic commands (DIAG_DISPLAY, DIAG_SPEAKER, DIAG_MIC_START/STOP) execute within the current state without changing it.

### State → OLED behavior

| State | RoboEyes |
|---|---|
| IDLE | Auto-blink ON + idle movement ON, mood = last emotion |
| LISTENING | Eyes widen (`setWidth(40,40)`), curiosity OFF, mood = DEFAULT |
| THINKING | Eyes look up (`setPosition(N)`), auto-blink slowed |
| SPEAKING | Emotion-based mood via `setMood()`, auto-blink normal |

### Emotions (4 total — "SAD" removed)

| Emotion | Wire value | RoboEyes `setMood()` |
|---|---|---|
| HAPPY | 0x00 | HAPPY |
| TIRED | 0x01 | TIRED |
| ANGRY | 0x02 | ANGRY |
| DEFAULT | 0x03 | DEFAULT |

### Audio subsystem

- **Mic (I2S INMP441):** 16kHz mono, 16-bit signed PCM. I2S driver with double-buffered DMA. Fills a ring buffer; when LISTENING state, sends 512-byte chunks via AUDIO_CHUNK frames. Silence detection: if RMS level < threshold for 2 seconds, transition to THINKING and send AUDIO_DONE.
- **Speaker (I2S MAX98357A):** Receives PCM chunks via TTS_AUDIO frames, writes directly to I2S output buffer. Double-buffered: one chunk plays while next arrives over serial. 16kHz mono S16_LE matches mic format — no resampling needed.

### Configuration constants (config.h)

```cpp
// I2S Mic
#define I2S_MIC_SCK      14
#define I2S_MIC_WS       15
#define I2S_MIC_SD       32

// I2S Speaker
#define I2S_SPKR_BCLK    26
#define I2S_SPKR_LRC     25
#define I2S_SPKR_DIN     33

// OLED (I2C)
#define OLED_SDA         21
#define OLED_SCL         22

// Button
#define BUTTON_PIN       0

// Audio
#define SAMPLE_RATE      16000
#define AUDIO_CHUNK_SIZE 512
#define SILENCE_TIMEOUT_MS 2000

// Serial
#define SERIAL_BAUD      921600
#define HEARTBEAT_MS     2000
#define HEARTBEAT_MISSED_MAX 3
```

---

## 5. PC-Side Changes (Python)

### 5.1 File migration plan

| Action | File | Details |
|---|---|---|
| **REMOVE** | `modules/arduino.py` | Replaced by `serial_protocol.py`. Old plaintext protocol is incompatible. |
| **NEW** | `modules/serial_protocol.py` | COBS codec, frame builder/parser, heartbeat timer, send/receive with reconnect |
| **MODIFY** | `modules/emotion.py` | `VALID_EMOTIONS = {"HAPPY", "TIRED", "ANGRY", "DEFAULT"}` (remove SAD) |
| **MODIFY** | `modules/llm/deepseek.py` | `FUNCTION_DEFINITION["parameters"]["properties"]["emotion"]["enum"] = ["HAPPY", "TIRED", "ANGRY", "DEFAULT"]` |
| **MODIFY** | `modules/llm/llama_cpp.py` | `PROMPT_TEMPLATE` line 2: change to `"2. 判断你的情绪 emotion（HAPPY, TIRED, ANGRY, DEFAULT）"` |
| **MODIFY** | `modules/stt.py` | Add `recognize_from_pcm(pcm_bytes: bytes, sample_rate: int = 16000, sample_width: int = 2) -> str` |
| **MODIFY** | `modules/tts.py` | Add `synthesize_to_pcm(text: str, sample_rate: int = 16000) -> bytes` returning 16kHz mono S16_LE |
| **MODIFY** | `main.py` | New serial-driven loop; remove old ArduinoConnection import |
| **MODIFY** | `config.example.yaml` | `arduino.baud` → `serial.baud: 921600`; rename `arduino` section to `serial` |

### 5.2 New STT method signature

```python
def recognize_from_pcm(self, pcm_bytes: bytes, sample_rate: int = 16000, sample_width: int = 2) -> str:
    """Convert raw PCM to speech_recognition AudioData, then run STT.
    
    Args:
        pcm_bytes: Raw PCM audio (16-bit signed, little-endian, mono)
        sample_rate: Sample rate in Hz (default 16000)
        sample_width: Bytes per sample (default 2 for 16-bit)
    
    Returns:
        Recognized text, or "" on failure.
    """
    audio_data = sr.AudioData(pcm_bytes, sample_rate, sample_width)
    # ... dispatch to _recognize_google or _recognize_azure
```

### 5.3 New TTS method signature

```python
def synthesize_to_pcm(self, text: str, sample_rate: int = 16000) -> bytes:
    """Synthesize text to PCM audio bytes.
    
    Uses edge-tts to generate MP3, then decodes to 16kHz mono S16_LE PCM.
    (edge-tts outputs 24kHz MP3; resample to 16kHz to match ESP32 I2S config.)
    
    Args:
        text: Chinese text to speak
        sample_rate: Target sample rate (default 16000)
    
    Returns:
        Raw PCM bytes (16-bit signed, little-endian, mono).
    """
```

Internal pipeline: `edge-tts.Communicate(text)` → collect MP3 chunks → decode via `pydub`/`ffmpeg` → resample to 16kHz mono → return PCM bytes. `pydub` added to `requirements.txt`.

### 5.4 New main loop flow

```python
from modules.serial_protocol import SerialProtocol, CMD

proto = SerialProtocol(port=config["serial"]["port"], baud=config["serial"]["baud"])
proto.connect()
stt = SpeechRecognizer(config["stt"])
llm = create_llm_backend(config["llm"])
tts = TextToSpeech(config.get("tts", {}))

audio_buffer = bytearray()

while True:
    frame = proto.read_frame(timeout=0.1)
    if frame is None:
        continue

    if frame.cmd == CMD.AUDIO_CHUNK:
        audio_buffer.extend(frame.payload)

    elif frame.cmd == CMD.AUDIO_DONE:
        if len(audio_buffer) > 0:
            text = stt.recognize_from_pcm(bytes(audio_buffer))
            audio_buffer.clear()
            if text:
                result = llm.generate_reply(text)
                emotion = normalize(result["emotion"])
                proto.send_emotion(EMOTION_ENUM[emotion])
                pcm = tts.synthesize_to_pcm(result["reply"])
                proto.send_tts_audio(pcm, chunk_size=512)

    elif frame.cmd == CMD.HEARTBEAT:
        proto.send_heartbeat_ack(frame.seq)
```

### 5.5 Config changes (config.example.yaml)

```yaml
# OLD (remove):
arduino:
  enabled: true
  port: "auto"
  baud: 9600
  scan_range: [1, 2, 3, 4, 5, 6, 7, 8, 9, 10]

# NEW:
serial:
  port: "auto"       # "auto" scans COM1-COM20, or specify like "COM3"
  baud: 921600
```

### 5.6 Test changes

| File | Change |
|---|---|
| `tests/test_emotion.py:35` | `assert VALID_EMOTIONS == {"HAPPY", "TIRED", "ANGRY", "DEFAULT"}` |
| `tests/test_emotion.py` | Add `test_sad_returns_default`: `assert normalize("SAD") == "DEFAULT"` |
| `tests/test_arduino.py` | **DELETE** — replaced by `test_serial_protocol.py` |
| `tests/test_serial_protocol.py` | **NEW** — COBS encode/decode, frame build/parse, checksum, heartbeat seq |

### 5.7 New dependencies (add to requirements.txt)

```
pydub>=0.25.0
```

(`pyserial` already present; `cobs` implemented inline, no external package needed.)

---

## 6. Website — Guided Setup

### Aesthetic Direction

**Retro-futuristic / cyberpunk terminal.** Dark background, neon green + amber accents, monospace typography, CRT scanline effect, terminal-style progress indicators. Playful not dystopian — the robot is a friendly AI companion.

### Tech

- Single `index.html` in `docs/website/`
- Vanilla HTML + CSS + JS, no framework, no CDN
- Web Serial API (Chrome/Edge) for COM port communication + diagnostic tests
- Inline SVG for wiring diagrams
- Works offline after initial load (all assets inline)

### Stage 1: Wiring Wizard

- Interactive breadboard SVG diagram
- Left panel: numbered step list, current step highlighted in neon green
- Right panel: full wiring diagram with current connections pulsing
- Steps: 1) Power the ESP32 → 2) Connect OLED (I2C: SDA/SCL) → 3) Connect Mic (INMP441: SCK/WS/SD) → 4) Connect Speaker (MAX98357A: BCLK/LRC/DIN) → 5) Button (GPIO 0) → 6) Plug in USB
- Each step: close-up highlight of the specific pins, parts list reference
- "Mark Complete" button advances; progress bar at top

### Stage 2: Configuration Builder

- Terminal-style form with `>` prompt prefix per field
- Sections: LLM (DeepSeek API key, model) → STT (Google/Azure, language) → TTS (voice) → Serial (COM port, baud)
- "Detect COM Port" button uses Web Serial API
- "Test API Key" button does a lightweight fetch to DeepSeek API (client-side `fetch` with `no-cors`)
- Output: downloads `config.yaml` file; shows terminal command block:
  ```
  pip install -r requirements.txt
  cp config.example.yaml config.yaml   # then edit
  python main.py
  ```

### Stage 3: Diagnostic Checker

Tests run sequentially with `...` → `✅`/`❌` animation:

1. **COM port scan** — lists available ports via Web Serial API
2. **ESP32 heartbeat** — sends HEARTBEAT (manually via serial, or instructs user to press button if ESP32 already running)
3. **OLED emotion cycle** — sends DIAG_DISPLAY for HAPPY → TIRED → ANGRY → DEFAULT, 1s each. Asks user: "Did the eyes change?"
4. **Speaker test** — sends DIAG_SPEAKER with a pre-generated "你好，我是iBot" PCM tone. User confirms: "Did you hear the voice?"
5. **Microphone level** — sends DIAG_MIC_START, reads AUDIO_CHUNK frames, shows a live level bar. Stops after 3s.

Summary footer: "X/5 passed" with per-failure fix suggestions.

Dependencies: Stage 3 tests 3-5 require ESP32 firmware to be flashed and running. The website notes this: "Flash the firmware first, then run diagnostics."

### CSS/Visual Details

- Background: `#0a0a0a` with SVG `feTurbulence` noise texture overlay
- Primary text: `#00ff41` (matrix green)
- Accent: `#ffb000` (amber) for warnings, buttons, hover states
- CRT scanline overlay: `repeating-linear-gradient(0deg, transparent, transparent 2px, rgba(0,0,0,0.15) 2px, rgba(0,0,0,0.15) 4px)`
- Terminal cursor: `::after` pseudo-element with blink animation on active input
- Headers: `text-shadow: 0 0 10px #00ff41`
- Font stack: `'JetBrains Mono', 'Cascadia Code', 'Consolas', monospace`
- Responsive: single-column < 768px, two-column (steps + diagram) ≥ 768px
- Animations: CSS-only (staggered fade-in on step advance, pulse glow on active connection)

---

## 7. Implementation Order

1. **Emotion cleanup** — remove SAD from `emotion.py`, `deepseek.py` (enum), `llama_cpp.py` (PROMPT_TEMPLATE line 2). Update `test_emotion.py` (change VALID_EMOTIONS assertion, add SAD→DEFAULT test). Delete `tests/test_arduino.py`.
2. **Serial protocol module** — `modules/serial_protocol.py`: COBS codec, frame builder/parser, checksum, heartbeat timer, `SerialProtocol` class with `connect()`, `read_frame()`, `send_*()` methods. Add `test_serial_protocol.py`.
3. **Config migration** — replace `arduino` section with `serial` in `config.example.yaml`. Update `main.py` imports.
4. **STT + TTS adapt** — add `recognize_from_pcm()` to `stt.py`, add `synthesize_to_pcm()` to `tts.py` (with `pydub` for MP3→PCM decode+resample). Add `pydub` to `requirements.txt`.
5. **ESP32 firmware** — build `RobotAI/` files in order: config.h → serial_proto.h → emotions.h → audio.h → input.h → state_machine.h → RobotAI.ino. Test with serial monitor first.
6. **main.py integration** — new serial-driven loop replacing the old microphone + Arduino pipeline.
7. **Website** — `docs/website/index.html` with all 3 stages.
8. **Integration testing** — full end-to-end: press button → speak → observe OLED + hear speaker.
