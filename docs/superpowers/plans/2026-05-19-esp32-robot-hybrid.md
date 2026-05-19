# ESP32 AI Robot — Hybrid Architecture Implementation Plan

> **For agentic workers:** REQUIRED: Use superpowers:subagent-driven-development (if subagents available) or superpowers:executing-plans to implement this plan. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Build a self-contained ESP32 AI voice robot with I2S mic/speaker, OLED expression display, and PC-side Python relay for STT/LLM/TTS.

**Architecture:** ESP32 handles hardware I/O (INMP441 mic, MAX98357A speaker, SSD1306 OLED, button) and runs an autonomous state machine. PC runs the existing Python app modified to receive PCM audio over serial, relay to cloud STT/LLM/TTS, and send back emotion commands + TTS audio. Communication uses a COBS-framed binary protocol at 921600 baud.

**Tech Stack:** ESP32 (Arduino framework, C++), Python 3.12 (pyserial, speechrecognition, edge-tts, pydub, openai, pyyaml), Website (vanilla HTML/CSS/JS with Web Serial API)

**Spec:** `docs/superpowers/specs/2026-05-19-esp32-robot-hybrid-design.md`

**Base directory:** All relative paths are from `Y:/Document/iBot/` (the git repo root). Note: this session's CWD may be `Y:/Document/iBot/iBot/` — prepend `../` to paths if running from there.

**Shell note:** Bash is the recommended shell. `mkdir -p` works in Bash; in PowerShell use plain `mkdir` (no `-p` flag needed on Windows).

---

## Chunk 1: Emotion Cleanup + Serial Protocol + Config Migration

### Task 1: Remove SAD emotion from Python modules

**Files:**
- Modify: `modules/emotion.py:3`
- Modify: `modules/llm/deepseek.py:15`
- Modify: `modules/llm/llama_cpp.py:13`
- Modify: `tests/test_emotion.py:17,35`

- [ ] **Step 1: Update `VALID_EMOTIONS` in `modules/emotion.py`**

Remove `"SAD"` from the set on line 3.

Current:
```python
VALID_EMOTIONS = {"HAPPY", "SAD", "TIRED", "ANGRY", "DEFAULT"}
```

Change to:
```python
VALID_EMOTIONS = {"HAPPY", "TIRED", "ANGRY", "DEFAULT"}
```

- [ ] **Step 2: Update `FUNCTION_DEFINITION` in `modules/llm/deepseek.py`**

Change the `"emotion"` property enum on line 15 from `list(VALID_EMOTIONS)` — this is already dynamic, so no change needed. Verify the import uses `VALID_EMOTIONS` and the enum will auto-update. Skip explicit hard-coding; the dynamic reference is sufficient.

- [ ] **Step 3: Update `PROMPT_TEMPLATE` in `modules/llm/llama_cpp.py`**

Change line 13 (the emotion list in the prompt) from:
```
2. 判断你的情绪 emotion（HAPPY, SAD, TIRED, ANGRY, DEFAULT）
```
to:
```
2. 判断你的情绪 emotion（HAPPY, TIRED, ANGRY, DEFAULT）
```

- [ ] **Step 4: Update test expectations in `tests/test_emotion.py`**

Remove the SAD assertion from `test_exact_match` (line 17). SAD is no longer a valid emotion, so it doesn't belong in "exact match." Delete line 17:
```python
assert normalize("SAD") == "SAD"  # DELETE THIS LINE
```

Change line 35 (VALID_EMOTIONS assertion):
```python
assert VALID_EMOTIONS == {"HAPPY", "TIRED", "ANGRY", "DEFAULT"}
```

Add new test after line 28 (inside TestNormalize class):
```python
def test_former_sad_returns_default(self):
    """SAD was removed — should now fall back to DEFAULT"""
    assert normalize("SAD") == "DEFAULT"
```

- [ ] **Step 5: Run emotion tests to verify**

Run: `pytest tests/test_emotion.py -v`
Expected: All tests PASS (including the new `test_former_sad_returns_default`)

- [ ] **Step 6: Commit**

```bash
git add modules/emotion.py modules/llm/deepseek.py modules/llm/llama_cpp.py tests/test_emotion.py
git commit -m "feat: remove SAD emotion, keeping HAPPY/TIRED/ANGRY/DEFAULT"
```

---

### Task 2: Delete old Arduino module and its tests

**Files:**
- Delete: `modules/arduino.py`
- Delete: `tests/test_arduino.py`

- [ ] **Step 1: Delete the files**

```bash
git rm modules/arduino.py tests/test_arduino.py
```

- [ ] **Step 2: Commit**

```bash
git commit -m "feat: remove arduino.py — replaced by serial_protocol.py"
```

---

### Task 3: Implement serial protocol module

**Files:**
- Create: `modules/serial_protocol.py`

- [ ] **Step 1: Write the COBS codec**

Create `modules/serial_protocol.py`:

```python
"""Binary serial protocol for ESP32 <-> PC communication.

COBS-framed with 0x00 delimiter, XOR checksum, sequence numbers.
"""
import logging
import struct
import time
import serial
import serial.tools.list_ports

logger = logging.getLogger(__name__)

# --- Constants ---
FRAME_DELIMITER = b'\x00'

class CMD:
    AUDIO_CHUNK   = 0x10  # ESP32 -> PC: mic audio
    AUDIO_DONE    = 0x11  # ESP32 -> PC: end of utterance
    HEARTBEAT     = 0x12  # ESP32 -> PC: keepalive
    EMOTION       = 0x20  # PC -> ESP32: set OLED expression
    TTS_AUDIO     = 0x21  # PC -> ESP32: speaker audio
    TTS_DONE      = 0x22  # PC -> ESP32: end of TTS playback
    HEARTBEAT_ACK = 0x23  # PC -> ESP32: heartbeat response
    DIAG_DISPLAY  = 0x24  # PC -> ESP32: diagnostic emotion display
    DIAG_SPEAKER  = 0x25  # PC -> ESP32: diagnostic speaker test
    DIAG_MIC_START = 0x26  # PC -> ESP32: start mic level streaming
    DIAG_MIC_STOP = 0x27   # PC -> ESP32: stop mic level streaming

EMOTION_ENUM = {"HAPPY": 0, "TIRED": 1, "ANGRY": 2, "DEFAULT": 3}

# Frame: [CMD:u8][SEQ:u8][LEN:u16 LE][PAYLOAD:N][CHECKSUM:u8]
HEADER_SIZE = 4  # CMD + SEQ + LEN(2)
CHECKSUM_SIZE = 1
MAX_PAYLOAD = 1016


class Frame:
    __slots__ = ('cmd', 'seq', 'payload')

    def __init__(self, cmd: int, seq: int, payload: bytes = b''):
        self.cmd = cmd
        self.seq = seq
        self.payload = payload

    def __repr__(self):
        return f"Frame(cmd=0x{self.cmd:02X}, seq={self.seq}, len={len(self.payload)})"


def cobs_encode(data: bytes) -> bytes:
    """Encode bytes with COBS, append 0x00 delimiter."""
    if not data:
        return b'\x01\x00'
    result = bytearray()
    code_idx = 0
    code = 1
    for byte in data:
        if byte == 0:
            result.append(code)
            code = 1
            code_idx = len(result)
            result.append(0)
        else:
            result.append(byte)
            code += 1
            if code == 0xFF:
                result.append(code)
                code = 1
                code_idx = len(result)
                result.append(0)
    if code_idx < len(result):
        result[code_idx] = code
    else:
        result.append(code)
    result.append(0)
    return bytes(result)


def cobs_decode(data: bytes) -> bytes:
    """Decode COBS-encoded bytes (including trailing 0x00 delimiter)."""
    if len(data) < 2 or data[-1] != 0:
        raise ValueError("Invalid COBS frame: missing delimiter")
    result = bytearray()
    i = 0
    while i < len(data) - 1:
        code = data[i]
        if code == 0:
            raise ValueError("Invalid COBS frame: unexpected zero byte")
        i += 1
        end = i + code - 1
        if end > len(data) - 1:
            raise ValueError("Invalid COBS frame: code overrun")
        for j in range(i, end):
            result.append(data[j])
        if code < 0xFF and end < len(data) - 1:
            result.append(0)
        i = end
    return bytes(result)


def compute_checksum(data: bytes) -> int:
    """XOR of all bytes."""
    result = 0
    for b in data:
        result ^= b
    return result


def build_frame(cmd: int, seq: int, payload: bytes = b'') -> bytes:
    """Pack and COBS-encode a frame."""
    if len(payload) > MAX_PAYLOAD:
        raise ValueError(f"Payload too large: {len(payload)} > {MAX_PAYLOAD}")
    header = struct.pack('<BBH', cmd, seq, len(payload))
    pre_cobs = header + payload
    checksum = compute_checksum(pre_cobs)
    return cobs_encode(pre_cobs + bytes([checksum]))


def parse_frame(raw: bytes) -> Frame:
    """Decode a COBS frame into a Frame object. Raises on bad data."""
    decoded = cobs_decode(raw)
    if len(decoded) < HEADER_SIZE + CHECKSUM_SIZE:
        raise ValueError(f"Frame too short: {len(decoded)} bytes")
    cmd, seq, payload_len = struct.unpack('<BBH', decoded[:HEADER_SIZE])
    payload = decoded[HEADER_SIZE:HEADER_SIZE + payload_len]
    received_checksum = decoded[HEADER_SIZE + payload_len]
    expected_checksum = compute_checksum(decoded[:HEADER_SIZE + payload_len])
    if received_checksum != expected_checksum:
        raise ValueError(
            f"Checksum mismatch: got {received_checksum}, expected {expected_checksum}"
        )
    if len(payload) != payload_len:
        raise ValueError(f"Payload length mismatch: {len(payload)} != {payload_len}")
    return Frame(cmd, seq, payload)


class SerialProtocol:
    """Manages serial connection and framed communication with ESP32."""

    def __init__(self, port: str = "auto", baud: int = 921600):
        self._port = port
        self._baud = baud
        self._serial = None
        self._send_seq = 0
        self._recv_seq = 0
        self._recv_seq_initialized = False
        self._buffer = bytearray()
        self._last_heartbeat = 0.0
        self.connected = False

    def connect(self) -> bool:
        """Open serial connection. If port='auto', scan COM1-COM20."""
        if self._port == "auto":
            ports = [p.device for p in serial.tools.list_ports.comports()]
            if not ports:
                # Fallback: scan COM1-COM20 on Windows
                ports = []
                for i in range(1, 21):
                    port_name = f"COM{i}"
                    try:
                        s = serial.Serial(port_name, self._baud, timeout=0.1)
                        s.close()
                        ports.append(port_name)
                    except Exception:
                        pass
            for p in ports:
                if self._try_connect(p):
                    return True
            logger.warning("No ESP32 found on any COM port")
            return False
        else:
            return self._try_connect(self._port)

    def _try_connect(self, port: str) -> bool:
        try:
            self._serial = serial.Serial(port, self._baud, timeout=0.1)
            self.connected = True
            self._buffer.clear()
            self._recv_seq_initialized = False
            logger.info(f"Connected to ESP32 on {port} @ {self._baud} baud")
            return True
        except Exception as e:
            logger.debug(f"Failed to connect {port}: {e}")
            return False

    def close(self):
        if self._serial and self._serial.is_open:
            self._serial.close()
        self.connected = False

    def read_frame(self, timeout: float = None) -> Frame | None:
        """Read and parse one frame. Returns None on timeout."""
        if not self._serial or not self._serial.is_open:
            return None
        if timeout is not None:
            self._serial.timeout = timeout
        try:
            while True:
                byte = self._serial.read(1)
                if not byte:
                    return None
                self._buffer.append(byte[0])
                if byte[0] == 0:
                    # Try to decode — the buffer might contain a partial previous frame
                    frame_data = bytes(self._buffer)
                    self._buffer.clear()
                    if len(frame_data) < 2:
                        continue
                    try:
                        frame = parse_frame(frame_data)
                        if self._recv_seq_initialized:
                            expected = (self._recv_seq + 1) & 0xFF
                            if frame.seq != expected:
                                gap = (frame.seq - expected) & 0xFF
                                logger.debug(f"Dropped {gap} frames (seq jump {expected}->{frame.seq})")
                        self._recv_seq = frame.seq
                        self._recv_seq_initialized = True
                        return frame
                    except ValueError as e:
                        logger.debug(f"Frame decode error: {e}")
                        continue
        except Exception as e:
            logger.error(f"Serial read error: {e}")
            self.connected = False
            return None

    # --- Send methods ---

    def _send_frame(self, cmd: int, payload: bytes = b''):
        seq = self._send_seq
        self._send_seq = (self._send_seq + 1) & 0xFF
        data = build_frame(cmd, seq, payload)
        if self._serial and self._serial.is_open:
            self._serial.write(data)

    def send_emotion(self, emotion_value: int):
        self._send_frame(CMD.EMOTION, bytes([emotion_value & 0xFF]))

    def send_tts_chunk(self, pcm_chunk: bytes):
        self._send_frame(CMD.TTS_AUDIO, pcm_chunk)

    def send_tts_done(self):
        self._send_frame(CMD.TTS_DONE)

    def send_heartbeat_ack(self, echo_seq: int):
        self._send_frame(CMD.HEARTBEAT_ACK, bytes([echo_seq & 0xFF]))

    def send_diag_display(self, emotion_value: int):
        self._send_frame(CMD.DIAG_DISPLAY, bytes([emotion_value & 0xFF]))

    def send_diag_speaker(self, pcm: bytes):
        self._send_frame(CMD.DIAG_SPEAKER, pcm)

    def send_diag_mic_start(self):
        self._send_frame(CMD.DIAG_MIC_START)

    def send_diag_mic_stop(self):
        self._send_frame(CMD.DIAG_MIC_STOP)

    # --- High-level helpers ---

    def send_tts_audio(self, pcm: bytes, chunk_size: int = 512):
        """Send PCM audio to ESP32 speaker in chunks."""
        for offset in range(0, len(pcm), chunk_size):
            chunk = pcm[offset:offset + chunk_size]
            self.send_tts_chunk(chunk)
        self.send_tts_done()
```

- [ ] **Step 2: Run Python to verify no syntax errors**

Run: `python -c "from modules.serial_protocol import SerialProtocol, Frame, cobs_encode, cobs_decode, build_frame, parse_frame, CMD; print('OK')"`
Expected: `OK`

- [ ] **Step 3: Write tests for serial protocol**

Create `tests/test_serial_protocol.py`:

```python
import pytest
from modules.serial_protocol import (
    cobs_encode, cobs_decode, build_frame, parse_frame,
    compute_checksum, Frame, CMD, MAX_PAYLOAD
)


class TestCOBS:
    def test_empty(self):
        encoded = cobs_encode(b'')
        assert encoded == b'\x01\x00'
        assert cobs_decode(encoded) == b''

    def test_no_zeros(self):
        data = b'\x01\x02\x03\x04'
        encoded = cobs_encode(data)
        assert cobs_decode(encoded) == data

    def test_with_zeros(self):
        data = b'\x00\x01\x00\x02\x00'
        encoded = cobs_encode(data)
        assert cobs_decode(encoded) == data

    def test_long_no_zeros(self):
        data = bytes(range(1, 256)) * 2  # 510 bytes, no zeros
        encoded = cobs_encode(data)
        assert cobs_decode(encoded) == data

    def test_roundtrip_pcm_like(self):
        import struct
        # Simulate 16-bit PCM: alternating high/low bytes
        data = b''.join(struct.pack('<h', i % 256 - 128) for i in range(256))
        encoded = cobs_encode(data)
        assert cobs_decode(encoded) == data


class TestChecksum:
    def test_empty(self):
        assert compute_checksum(b'') == 0

    def test_single_byte(self):
        assert compute_checksum(b'\x55') == 0x55

    def test_multi_byte(self):
        assert compute_checksum(b'\x12\x34\x56') == 0x12 ^ 0x34 ^ 0x56


class TestFrame:
    def test_build_parse_roundtrip(self):
        payload = b'hello'
        frame_data = build_frame(CMD.AUDIO_CHUNK, 5, payload)
        frame = parse_frame(frame_data)
        assert frame.cmd == CMD.AUDIO_CHUNK
        assert frame.seq == 5
        assert frame.payload == payload

    def test_build_parse_empty_payload(self):
        frame_data = build_frame(CMD.HEARTBEAT, 0)
        frame = parse_frame(frame_data)
        assert frame.cmd == CMD.HEARTBEAT
        assert frame.payload == b''

    def test_build_parse_max_payload(self):
        payload = b'\xAB' * MAX_PAYLOAD
        frame_data = build_frame(CMD.TTS_AUDIO, 42, payload)
        frame = parse_frame(frame_data)
        assert len(frame.payload) == MAX_PAYLOAD

    def test_build_rejects_oversize(self):
        with pytest.raises(ValueError):
            build_frame(CMD.AUDIO_CHUNK, 0, b'x' * (MAX_PAYLOAD + 1))

    def test_checksum_detects_corruption(self):
        frame_data = build_frame(CMD.EMOTION, 0, b'\x00')
        corrupted = bytearray(frame_data)
        corrupted[3] ^= 0x01  # flip a bit in COBS-encoded data
        with pytest.raises(ValueError, match="[Cc]hecksum"):
            parse_frame(bytes(corrupted))

    def test_delimiter_detection(self):
        frame_data = build_frame(CMD.HEARTBEAT_ACK, 7, b'\x03')
        assert frame_data[-1] == 0  # ends with delimiter


class TestCMD:
    def test_no_overlap(self):
        all_cmds = [v for k, v in vars(CMD).items() if not k.startswith('_')]
        assert len(all_cmds) == len(set(all_cmds)), "CMD values must be unique"

    def test_directions_separated(self):
        esp32_cmds = {CMD.AUDIO_CHUNK, CMD.AUDIO_DONE, CMD.HEARTBEAT}
        pc_cmds = {CMD.EMOTION, CMD.TTS_AUDIO, CMD.TTS_DONE, CMD.HEARTBEAT_ACK,
                   CMD.DIAG_DISPLAY, CMD.DIAG_SPEAKER, CMD.DIAG_MIC_START, CMD.DIAG_MIC_STOP}
        assert esp32_cmds.isdisjoint(pc_cmds)
```

- [ ] **Step 4: Run serial protocol tests**

Run: `pytest tests/test_serial_protocol.py -v`
Expected: All tests PASS

- [ ] **Step 5: Commit**

```bash
git add modules/serial_protocol.py tests/test_serial_protocol.py
git commit -m "feat: add COBS serial protocol module with XOR checksum"
```

---

### Task 4: Migrate config from arduino to serial section

**Files:**
- Modify: `config.example.yaml:31-35`

- [ ] **Step 1: Replace arduino section with serial section**

In `config.example.yaml`, replace lines 31-35:

Current:
```yaml
arduino:
  enabled: true
  port: "auto"
  baud: 9600
  scan_range: [1, 2, 3, 4, 5, 6, 7, 8, 9, 10]
```

Replace with:
```yaml
serial:
  port: "auto"       # "auto" scans COM1-COM20, or specify like "COM3"
  baud: 921600
```

- [ ] **Step 2: Commit**

```bash
git add config.example.yaml
git commit -m "feat: replace arduino config section with serial section (921600 baud)"
```

---

## Chunk 2: STT + TTS Adapt + main.py Integration

### Task 5: Add PCM recognition to STT module

**Files:**
- Modify: `modules/stt.py` (add method after line 86)

- [ ] **Step 1: Add `recognize_from_pcm` method**

Add after the `_recognize_google` method (after line 86):

```python
    def recognize_from_pcm(self, pcm_bytes: bytes, sample_rate: int = 16000,
                           sample_width: int = 2) -> str:
        """Convert raw PCM to AudioData, then run STT."""
        try:
            audio_data = sr.AudioData(pcm_bytes, sample_rate, sample_width)
            if self._provider == "azure":
                return self._recognize_azure(audio_data)
            else:
                return self._recognize_google(audio_data)
        except Exception as e:
            logger.error(f"PCM recognition error: {e}")
            return ""
```

- [ ] **Step 2: Verify Python syntax**

Run: `python -c "from modules.stt import SpeechRecognizer; print('OK')"`
Expected: `OK`

- [ ] **Step 3: Commit**

```bash
git add modules/stt.py
git commit -m "feat: add recognize_from_pcm() to STT module"
```

---

### Task 6: Add PCM synthesis to TTS module

**Files:**
- Modify: `modules/tts.py` (add method)
- Modify: `requirements.txt` (add pydub)

- [ ] **Step 1: Add `pydub` to requirements.txt**

Append after line 9:
```
pydub>=0.25.0
```

- [ ] **Step 2: Add `synthesize_to_pcm` method to `modules/tts.py`**

Add method after `_speak_async` (after line 45):

```python
    def synthesize_to_pcm(self, text: str, sample_rate: int = 16000) -> bytes:
        """Synthesize text to 16kHz mono S16_LE PCM bytes.

        Uses edge-tts -> MP3 -> pydub decode -> resample to target rate.
        Returns empty bytes on failure.
        """
        if not text:
            return b''

        try:
            from pydub import AudioSegment
            import io

            # Collect MP3 chunks from edge-tts
            mp3_buffer = io.BytesIO()
            async def _collect():
                communicate = edge_tts.Communicate(
                    text, voice=self._voice, rate=self._rate
                )
                async for chunk in communicate.stream():
                    if chunk["type"] == "audio":
                        mp3_buffer.write(chunk["data"])

            asyncio.run(_collect())

            mp3_buffer.seek(0)
            if mp3_buffer.getbuffer().nbytes == 0:
                logger.error("TTS returned no audio data")
                return b''

            audio = AudioSegment.from_mp3(mp3_buffer)
            audio = audio.set_frame_rate(sample_rate)
            audio = audio.set_channels(1)
            audio = audio.set_sample_width(2)
            return audio.raw_data

        except Exception as e:
            logger.error(f"TTS PCM synthesis failed: {e}")
            return b''
```

- [ ] **Step 3: Verify Python syntax**

Run: `python -c "from modules.tts import TextToSpeech; print('OK')"`
Expected: `OK`

- [ ] **Step 4: Commit**

```bash
git add modules/tts.py requirements.txt
git commit -m "feat: add synthesize_to_pcm() to TTS module with pydub MP3 decoding"
```

---

### Task 7: Rewrite main.py for serial-driven loop

**Files:**
- Modify: `main.py` (full rewrite of imports and main loop)

- [ ] **Step 1: Rewrite imports and config validation**

Replace `main.py` content. Keep `load_config()` and `validate_config()` mostly the same, but update imports and the validation to use `serial` instead of `arduino`:

```python
# main.py
"""iBot 主程序 — 串口驱动版本 (ESP32 hybrid architecture)"""
import os
import sys
import logging
import yaml
from pathlib import Path

from modules.emotion import normalize
from modules.stt import SpeechRecognizer
from modules.tts import TextToSpeech
from modules.llm import create_llm_backend
from modules.serial_protocol import SerialProtocol, CMD, EMOTION_ENUM

# 配置日志
log_level_str = os.environ.get("IBOT_LOG_LEVEL", "INFO").upper()
log_level = getattr(logging, log_level_str, logging.INFO)

logging.basicConfig(
    level=log_level,
    format="[%(levelname)s] %(message)s"
)
logger = logging.getLogger(__name__)


def load_config() -> dict:
    """加载配置文件"""
    config_path = Path(__file__).parent / "config.yaml"
    if not config_path.exists():
        logger.error(f"配置文件不存在: {config_path}")
        logger.error("请复制 config.example.yaml 为 config.yaml 并填入你的 API key")
        sys.exit(1)
    try:
        with open(config_path, "r", encoding="utf-8") as f:
            return yaml.safe_load(f)
    except yaml.YAMLError as e:
        logger.error(f"配置文件解析失败: {e}")
        sys.exit(1)


def validate_config(config: dict) -> None:
    """验证配置"""
    required = {
        "llm.backend": config.get("llm", {}).get("backend"),
        "stt.provider": config.get("stt", {}).get("provider"),
        "tts.voice": config.get("tts", {}).get("voice"),
        "serial.port": config.get("serial", {}).get("port"),
    }
    for key, value in required.items():
        if value is None:
            logger.error(f"配置缺少必需字段: {key}")
            sys.exit(1)

    valid_backends = {"deepseek", "llama_cpp"}
    if config["llm"]["backend"] not in valid_backends:
        logger.error(f"llm.backend 无效: {config['llm']['backend']}，有效: {valid_backends}")
        sys.exit(1)

    valid_providers = {"azure", "google"}
    if config["stt"]["provider"] not in valid_providers:
        logger.error(f"stt.provider 无效: {config['stt']['provider']}，有效: {valid_providers}")
        sys.exit(1)

    if config["llm"]["backend"] == "deepseek":
        if not config.get("llm", {}).get("deepseek", {}).get("api_key"):
            logger.error("llm.backend=deepseek 但缺少 llm.deepseek.api_key")
            sys.exit(1)

    if config["stt"]["provider"] == "azure":
        azure = config.get("stt", {}).get("azure", {})
        if not azure.get("key") or not azure.get("region"):
            logger.error("stt.provider=azure 但缺少 stt.azure.key 或 stt.azure.region")
            sys.exit(1)


def main():
    """主程序 — 串口驱动循环"""
    config = load_config()
    validate_config(config)

    # 初始化模块
    logger.info("初始化模块...")

    # STT
    try:
        stt = SpeechRecognizer(config["stt"])
        logger.info("✅ STT 初始化完成")
    except Exception as e:
        logger.error(f"STT 初始化失败: {e}")
        sys.exit(1)

    # LLM
    try:
        llm = create_llm_backend(config["llm"])
        logger.info(f"✅ LLM 初始化完成 ({config['llm']['backend']})")
    except Exception as e:
        logger.error(f"LLM 初始化失败: {e}")
        sys.exit(1)

    # TTS (non-fatal)
    tts = None
    try:
        tts = TextToSpeech(config.get("tts", {}))
        logger.info("✅ TTS 初始化完成")
    except Exception as e:
        logger.error(f"TTS 初始化失败，将继续运行但无语音播报: {e}")

    # Serial (non-fatal — allows retry)
    serial_config = config.get("serial", {})
    proto = SerialProtocol(
        port=serial_config.get("port", "auto"),
        baud=serial_config.get("baud", 921600)
    )

    if not proto.connect():
        logger.warning("⚠️ ESP32 连接失败，将继续重试...")
    else:
        logger.info("✅ Serial 初始化完成")

    # 主循环
    logger.info("⚡ iBot 启动成功，等待 ESP32 音频数据...")
    audio_buffer = bytearray()

    try:
        while True:
            frame = proto.read_frame(timeout=0.1)
            if frame is None:
                # Try reconnect if needed
                if not proto.connected:
                    proto.connect()
                continue

            if frame.cmd == CMD.AUDIO_CHUNK:
                audio_buffer.extend(frame.payload)

            elif frame.cmd == CMD.AUDIO_DONE:
                if len(audio_buffer) == 0:
                    continue
                pcm = bytes(audio_buffer)
                audio_buffer.clear()
                logger.info(f"收到音频: {len(pcm)} bytes")

                text = stt.recognize_from_pcm(pcm)
                if not text:
                    proto.send_emotion(EMOTION_ENUM["DEFAULT"])
                    continue

                logger.info(f"🔉 用户说: {text}")

                try:
                    result = llm.generate_reply(text)
                except Exception as e:
                    logger.error(f"LLM error: {e}")
                    result = {"reply": "你好！", "emotion": "DEFAULT"}

                reply = result["reply"]
                emotion = normalize(result["emotion"])
                logger.info(f"🤖 iBot: {reply} ({emotion})")

                # Send emotion to ESP32
                emotion_val = EMOTION_ENUM.get(emotion, EMOTION_ENUM["DEFAULT"])
                proto.send_emotion(emotion_val)

                # Synthesize and send TTS audio
                if tts:
                    try:
                        tts_pcm = tts.synthesize_to_pcm(reply)
                        if tts_pcm:
                            proto.send_tts_audio(tts_pcm, chunk_size=512)
                    except Exception as e:
                        logger.error(f"TTS error: {e}")
                        proto.send_tts_done()
                else:
                    proto.send_tts_done()

            elif frame.cmd == CMD.HEARTBEAT:
                proto.send_heartbeat_ack(frame.seq)

    except KeyboardInterrupt:
        logger.info("🛑 程序手动终止")
    finally:
        proto.close()
        if tts:
            tts.close()
        logger.info("👋 iBot 已退出")


if __name__ == "__main__":
    main()
```

- [ ] **Step 2: Verify Python syntax**

Run: `python -c "import main; print('OK')"`
Expected: `OK` (won't run main loop since no ESP32 connected, but import should succeed)

- [ ] **Step 3: Commit**

```bash
git add main.py
git commit -m "feat: rewrite main.py for serial-driven ESP32 hybrid loop"
```

---

### Task 8: Run full PC-side test suite

- [ ] **Step 1: Run all tests**

Run: `pytest tests/ -v`
Expected: All tests PASS (test_emotion, test_serial_protocol; test_llm/* tests may need mocks)

- [ ] **Step 2: Verify all tests pass, fix any failures**

- [ ] **Step 3: Run all tests**

Run: `pytest tests/ -v`
Expected: All PASS

---

## Chunk 3: ESP32 Firmware

### Task 9: Create ESP32 firmware project

**Files:**
- Create: `RobotAI/config.h`
- Create: `RobotAI/serial_proto.h`
- Create: `RobotAI/emotions.h`
- Create: `RobotAI/audio.h`
- Create: `RobotAI/input.h`
- Create: `RobotAI/state_machine.h`
- Create: `RobotAI/RobotAI.ino`

All files go in `Y:/Document/iBot/RobotAI/`. Each header is self-contained (Arduino `.h` style with inline implementations).

- [ ] **Step 1: Create directory**

```bash
mkdir -p RobotAI
```

- [ ] **Step 2: Create `RobotAI/config.h`**

```cpp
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
```

- [ ] **Step 3: Create `RobotAI/serial_proto.h`**

```cpp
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
```

- [ ] **Step 4: Create `RobotAI/emotions.h`**

```cpp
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
```

- [ ] **Step 5: Create `RobotAI/audio.h`**

```cpp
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
```

- [ ] **Step 6: Create `RobotAI/input.h`**

```cpp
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
```

- [ ] **Step 7: Create `RobotAI/state_machine.h`**

```cpp
// RobotAI/state_machine.h — State machine
#ifndef ROBOTAI_STATE_MACHINE_H
#define ROBOTAI_STATE_MACHINE_H

#include <Arduino.h>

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
```

- [ ] **Step 8: Create `RobotAI/RobotAI.ino`**

```cpp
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
```

- [ ] **Step 9: Verify the project compiles (requires Arduino IDE or arduino-cli with ESP32 board package)**

Note: Compilation requires the following libraries installed in Arduino IDE:
- `Adafruit SSD1306` + `Adafruit GFX Library`
- `FluxGarage RoboEyes`

If arduino-cli is available:
```bash
arduino-cli compile --fqbn esp32:esp32:esp32 RobotAI/
```

- [ ] **Step 10: Commit**

```bash
git add RobotAI/
git commit -m "feat: add ESP32 firmware with state machine, I2S audio, COBS serial proto"
```

---

## Chunk 4: Website

### Task 10: Create guided setup website

**Files:**
- Create: `docs/website/index.html`

- [ ] **Step 1: Create directory**

```bash
mkdir -p docs/website
```

- [ ] **Step 2: Create `docs/website/index.html`**

Full single-file website with retro-futuristic cyberpunk terminal aesthetic. Three stages: Wiring Wizard, Configuration Builder, Diagnostic Checker.

```html
<!DOCTYPE html>
<html lang="zh-CN">
<head>
<meta charset="UTF-8">
<meta name="viewport" content="width=device-width, initial-scale=1.0">
<title>iBot Setup — AI Desktop Robot</title>
<style>
  @import url('https://fonts.googleapis.com/css2?family=JetBrains+Mono:wght@400;700&display=swap');

  :root {
    --bg: #0a0a0a;
    --green: #00ff41;
    --green-dim: #00cc34;
    --amber: #ffb000;
    --red: #ff3344;
    --surface: #111;
    --surface2: #1a1a1a;
    --border: #222;
    --text: #c0c0c0;
    --radius: 4px;
  }

  * { margin: 0; padding: 0; box-sizing: border-box; }

  body {
    background: var(--bg);
    color: var(--green);
    font-family: 'JetBrains Mono', 'Cascadia Code', 'Consolas', monospace;
    min-height: 100vh;
    overflow-x: hidden;
  }

  /* CRT scanline overlay */
  body::after {
    content: '';
    position: fixed;
    top: 0; left: 0; right: 0; bottom: 0;
    background: repeating-linear-gradient(
      0deg,
      transparent,
      transparent 2px,
      rgba(0,0,0,0.15) 2px,
      rgba(0,0,0,0.15) 4px
    );
    pointer-events: none;
    z-index: 9999;
  }

  /* Noise texture */
  .noise {
    position: fixed;
    top: 0; left: 0; right: 0; bottom: 0;
    opacity: 0.03;
    background-image: url("data:image/svg+xml,%3Csvg viewBox='0 0 256 256' xmlns='http://www.w3.org/2000/svg'%3E%3Cfilter id='n'%3E%3CfeTurbulence type='fractalNoise' baseFrequency='0.9' numOctaves='4' stitchTiles='stitch'/%3E%3C/filter%3E%3Crect width='100%25' height='100%25' filter='url(%23n)'/%3E%3C/svg%3E");
    pointer-events: none;
    z-index: 9998;
  }

  header {
    text-align: center;
    padding: 2rem 1rem 1rem;
    border-bottom: 1px solid var(--border);
  }

  header h1 {
    font-size: 1.4rem;
    text-shadow: 0 0 10px var(--green), 0 0 40px var(--green-dim);
    letter-spacing: 0.1em;
  }

  header .sub {
    color: var(--amber);
    font-size: 0.75rem;
    margin-top: 0.25rem;
  }

  /* Progress */
  .progress {
    display: flex;
    justify-content: center;
    gap: 2rem;
    padding: 1rem;
    border-bottom: 1px solid var(--border);
  }

  .progress .step {
    font-size: 0.7rem;
    color: #444;
    cursor: pointer;
    transition: color 0.3s;
  }

  .progress .step.active { color: var(--green); text-shadow: 0 0 6px var(--green); }
  .progress .step.done { color: var(--green-dim); }

  /* Stage containers */
  .stage { display: none; max-width: 960px; margin: 0 auto; padding: 2rem 1rem; }
  .stage.active { display: block; animation: fadeIn 0.4s ease; }

  @keyframes fadeIn { from { opacity: 0; transform: translateY(8px); } to { opacity: 1; transform: translateY(0); } }

  /* Wiring wizard layout */
  .wizard-layout { display: grid; grid-template-columns: 280px 1fr; gap: 2rem; }

  @media (max-width: 768px) {
    .wizard-layout { grid-template-columns: 1fr; }
    .progress { gap: 1rem; }
    .progress .step { font-size: 0.6rem; }
  }

  .step-list { list-style: none; }

  .step-list li {
    padding: 0.75rem 1rem;
    margin-bottom: 0.5rem;
    background: var(--surface);
    border: 1px solid var(--border);
    border-radius: var(--radius);
    cursor: pointer;
    transition: all 0.3s;
    font-size: 0.8rem;
  }

  .step-list li:hover { border-color: #444; }
  .step-list li.active {
    border-color: var(--green);
    background: #0a1a0a;
    color: var(--green);
    box-shadow: 0 0 12px rgba(0,255,65,0.1);
  }
  .step-list li.done { border-color: #1a3a1a; color: var(--green-dim); }

  .step-list li .num {
    display: inline-block;
    width: 1.5rem;
    height: 1.5rem;
    line-height: 1.5rem;
    text-align: center;
    margin-right: 0.5rem;
    border: 1px solid currentColor;
    border-radius: 50%;
    font-size: 0.7rem;
  }

  .step-list li.done .num { background: #1a3a1a; }

  /* SVG diagram */
  .diagram-container {
    background: var(--surface);
    border: 1px solid var(--border);
    border-radius: var(--radius);
    padding: 1rem;
    min-height: 400px;
    display: flex;
    align-items: center;
    justify-content: center;
  }

  .diagram-container svg { max-width: 100%; height: auto; }

  /* Terminal forms */
  .terminal-form { background: var(--surface); border: 1px solid var(--border); border-radius: var(--radius); padding: 1.5rem; }

  .terminal-line {
    display: flex;
    align-items: baseline;
    gap: 0.5rem;
    margin-bottom: 1rem;
    font-size: 0.85rem;
  }

  .terminal-line .prompt { color: var(--green); white-space: nowrap; }
  .terminal-line .prompt::before { content: '> '; }

  .terminal-line input, .terminal-line select {
    background: transparent;
    border: none;
    border-bottom: 1px dashed var(--border);
    color: var(--text);
    font-family: inherit;
    font-size: inherit;
    padding: 0.25rem 0.5rem;
    flex: 1;
    outline: none;
    caret-color: var(--green);
  }

  .terminal-line input:focus, .terminal-line select:focus { border-bottom-color: var(--green); }

  /* Buttons */
  .btn {
    display: inline-block;
    padding: 0.5rem 1.5rem;
    font-family: inherit;
    font-size: 0.8rem;
    cursor: pointer;
    border: 1px solid var(--green);
    background: transparent;
    color: var(--green);
    border-radius: var(--radius);
    transition: all 0.3s;
    text-transform: uppercase;
    letter-spacing: 0.05em;
  }

  .btn:hover { background: #0a2a0a; box-shadow: 0 0 12px rgba(0,255,65,0.2); }
  .btn.amber { border-color: var(--amber); color: var(--amber); }
  .btn.amber:hover { background: #2a1a00; box-shadow: 0 0 12px rgba(255,176,0,0.2); }
  .btn.small { padding: 0.25rem 0.75rem; font-size: 0.7rem; }

  .btn-row { display: flex; gap: 1rem; margin-top: 1.5rem; justify-content: flex-end; }

  /* Diagnostic output */
  .diag-output {
    background: var(--surface);
    border: 1px solid var(--border);
    border-radius: var(--radius);
    padding: 1rem;
    min-height: 300px;
    font-size: 0.75rem;
    line-height: 1.8;
  }

  .diag-line { padding: 0.15rem 0; }
  .diag-line .status { margin-right: 0.5rem; }
  .diag-line.running { color: var(--amber); }
  .diag-line.pass { color: var(--green); }
  .diag-line.fail { color: var(--red); }

  /* Level bar */
  .level-bar {
    width: 100%;
    height: 8px;
    background: var(--surface2);
    border-radius: 4px;
    margin: 0.5rem 0;
    overflow: hidden;
  }

  .level-bar .fill {
    height: 100%;
    background: var(--green);
    border-radius: 4px;
    transition: width 0.1s;
  }

  /* Cursor blink */
  .cursor::after {
    content: '█';
    animation: blink 1s step-end infinite;
  }

  @keyframes blink { 50% { opacity: 0; } }

  /* Download area */
  .download-area {
    background: #0a1a0a;
    border: 1px solid var(--green);
    border-radius: var(--radius);
    padding: 1rem;
    margin-top: 1rem;
    display: none;
  }

  .download-area.show { display: block; }

  code.block {
    display: block;
    background: var(--bg);
    padding: 1rem;
    border-radius: var(--radius);
    margin: 0.5rem 0;
    font-size: 0.75rem;
    white-space: pre-wrap;
    border: 1px solid var(--border);
  }
</style>
</head>
<body>
<div class="noise"></div>

<header>
  <h1>iBot Setup</h1>
  <div class="sub">AI Desktop Robot — Guided Setup</div>
</header>

<nav class="progress" id="progress">
  <span class="step active" data-stage="1">1. Wiring</span>
  <span class="step" data-stage="2">2. Configure</span>
  <span class="step" data-stage="3">3. Diagnose</span>
</nav>

<!-- STAGE 1: Wiring Wizard -->
<div class="stage active" id="stage1">
  <div class="wizard-layout">
    <div>
      <ol class="step-list" id="wiring-steps">
        <li class="active" data-step="0"><span class="num">1</span>Power the ESP32</li>
        <li data-step="1"><span class="num">2</span>Connect OLED (I2C)</li>
        <li data-step="2"><span class="num">3</span>Connect Mic (INMP441)</li>
        <li data-step="3"><span class="num">4</span>Connect Speaker (MAX98357A)</li>
        <li data-step="4"><span class="num">5</span>Button (GPIO 0)</li>
        <li data-step="5"><span class="num">6</span>Plug in USB</li>
      </ol>
    </div>
    <div class="diagram-container" id="diagram">
      <svg viewBox="0 0 500 400" xmlns="http://www.w3.org/2000/svg" id="wiring-svg">
        <!-- ESP32 board -->
        <rect x="150" y="50" width="200" height="300" rx="4" fill="#1a1a2e" stroke="#333" stroke-width="2"/>
        <text x="250" y="90" text-anchor="middle" fill="#c0c0c0" font-size="11" font-family="monospace">ESP32-WROOM-32D</text>

        <!-- Pin labels: left side -->
        <g font-size="8" font-family="monospace" fill="#888">
          <text x="130" y="130" text-anchor="end">GND</text>
          <text x="130" y="150" text-anchor="end">3.3V</text>
          <text x="130" y="180" text-anchor="end">GPIO 21 (SDA)</text>
          <text x="130" y="200" text-anchor="end">GPIO 22 (SCL)</text>
          <text x="130" y="230" text-anchor="end">GPIO 14 (SCK)</text>
          <text x="130" y="250" text-anchor="end">GPIO 15 (WS)</text>
          <text x="130" y="270" text-anchor="end">GPIO 32 (SD)</text>
          <text x="130" y="300" text-anchor="end">GPIO 0 (BTN)</text>
        </g>

        <!-- Pin labels: right side -->
        <g font-size="8" font-family="monospace" fill="#888">
          <text x="370" y="230" text-anchor="start">GPIO 26 (BCLK)</text>
          <text x="370" y="250" text-anchor="start">GPIO 25 (LRC)</text>
          <text x="370" y="270" text-anchor="start">GPIO 33 (DIN)</text>
          <text x="370" y="310" text-anchor="start">GND</text>
          <text x="370" y="330" text-anchor="start">5V / VIN</text>
        </g>

        <!-- OLED -->
        <rect x="20" y="130" width="90" height="50" rx="3" fill="#111" stroke="#444" stroke-width="1" id="oled-box"/>
        <text x="65" y="155" text-anchor="middle" fill="#aaa" font-size="8" font-family="monospace">OLED</text>
        <text x="65" y="170" text-anchor="middle" fill="#666" font-size="7" font-family="monospace">SSD1306</text>

        <!-- INMP441 Mic -->
        <rect x="300" y="50" width="70" height="40" rx="3" fill="#111" stroke="#444" stroke-width="1" id="mic-box"/>
        <text x="335" y="72" text-anchor="middle" fill="#aaa" font-size="8" font-family="monospace">INMP441</text>

        <!-- MAX98357A -->
        <rect x="380" y="130" width="80" height="40" rx="3" fill="#111" stroke="#444" stroke-width="1" id="spkr-box"/>
        <text x="420" y="152" text-anchor="middle" fill="#aaa" font-size="8" font-family="monospace">MAX98357A</text>

        <!-- Button -->
        <circle cx="60" cy="290" r="8" fill="#222" stroke="#555" stroke-width="1" id="btn-circle"/>
        <text x="60" y="308" text-anchor="middle" fill="#666" font-size="7" font-family="monospace">BUTTON</text>

        <!-- Connections (initially dim) -->
        <g stroke="#00ff41" stroke-width="1.5" fill="none" opacity="0.15" id="connections">
          <!-- OLED SDA/SCL -->
          <path d="M110,180 L150,180"/>
          <path d="M110,200 L150,200"/>
          <!-- INMP441 -->
          <path d="M370,62 L350,62 L350,230 L150,230"/>
          <path d="M370,70 L345,70 L345,250 L150,250"/>
          <path d="M370,78 L340,78 L340,270 L150,270"/>
          <!-- MAX98357A -->
          <path d="M380,145 L360,145 L350,145 L350,230"/>
          <path d="M380,155 L355,155 L355,250"/>
          <path d="M380,165 L360,165 L350,165 L350,270"/>
          <!-- Button -->
          <path d="M68,290 L150,300"/>
        </g>
      </svg>
      <div id="step-detail" style="font-size:0.75rem;margin-top:1rem;color:var(--amber);text-align:center;"></div>
    </div>
  </div>
  <div class="btn-row">
    <button class="btn" id="prev-step-btn" disabled>&lt; Back</button>
    <button class="btn" id="mark-done-btn">✓ Mark Complete</button>
    <button class="btn amber" id="to-config-btn" style="display:none;">Next: Configure →</button>
  </div>
</div>

<!-- STAGE 2: Configuration Builder -->
<div class="stage" id="stage2">
  <div class="terminal-form">
    <div class="terminal-line">
      <span class="prompt">deepseek_api_key</span>
      <input type="password" id="cfg-apikey" placeholder="sk-...">
      <button class="btn small" id="test-key-btn">Test</button>
    </div>
    <div class="terminal-line">
      <span class="prompt">deepseek_model</span>
      <input type="text" id="cfg-model" value="deepseek-chat" placeholder="deepseek-chat">
    </div>
    <div class="terminal-line">
      <span class="prompt">stt_provider</span>
      <select id="cfg-stt">
        <option value="google">google</option>
        <option value="azure">azure</option>
      </select>
    </div>
    <div class="terminal-line">
      <span class="prompt">stt_language</span>
      <input type="text" id="cfg-lang" value="zh-CN" placeholder="zh-CN">
    </div>
    <div class="terminal-line">
      <span class="prompt">tts_voice</span>
      <input type="text" id="cfg-voice" value="zh-CN-XiaoxiaoNeural" placeholder="zh-CN-XiaoxiaoNeural">
    </div>
    <div class="terminal-line">
      <span class="prompt">serial_port</span>
      <input type="text" id="cfg-port" value="auto" placeholder="auto or COM3">
      <button class="btn small" id="detect-port-btn">Detect</button>
    </div>
    <div class="terminal-line">
      <span class="prompt">serial_baud</span>
      <input type="text" id="cfg-baud" value="921600" placeholder="921600">
    </div>
  </div>
  <div class="btn-row">
    <button class="btn amber" id="gen-config-btn">Generate config.yaml</button>
  </div>
  <div class="download-area" id="download-area">
    <p style="color:var(--green);">✓ config.yaml generated</p>
    <button class="btn small" id="download-btn">Download config.yaml</button>
    <p style="margin-top:1rem;color:var(--amber);">Terminal commands:</p>
    <code class="block">pip install -r requirements.txt
# Copy config.yaml next to main.py
python main.py</code>
  </div>
</div>

<!-- STAGE 3: Diagnostic Checker -->
<div class="stage" id="stage3">
  <div class="diag-output" id="diag-output">
    <div class="diag-line">iBot Diagnostic Checker v1.0</div>
    <div class="diag-line" style="color:var(--amber);">Connect ESP32 via USB, then press Start.</div>
  </div>
  <div class="level-bar" id="level-bar" style="display:none;">
    <div class="fill" id="level-fill" style="width:0%;"></div>
  </div>
  <div class="btn-row">
    <button class="btn" id="start-diag-btn">▶ Start Diagnostics</button>
  </div>
</div>

<script>
// ===== Navigation =====
let currentStage = 1;

function showStage(n) {
  document.querySelectorAll('.stage').forEach(s => s.classList.remove('active'));
  document.getElementById('stage' + n).classList.add('active');
  document.querySelectorAll('#progress .step').forEach(s => {
    const sn = parseInt(s.dataset.stage);
    s.classList.toggle('active', sn === n);
    s.classList.toggle('done', sn < n);
  });
  currentStage = n;

  // Show/hide nav buttons
  document.getElementById('to-config-btn').style.display = n === 1 && wiringStep >= 5 ? '' : 'none';
}

document.querySelectorAll('#progress .step').forEach(s => {
  s.addEventListener('click', () => showStage(parseInt(s.dataset.stage)));
});

document.getElementById('to-config-btn').addEventListener('click', () => showStage(2));

// ===== Stage 1: Wiring Wizard =====
let wiringStep = 0;
const stepDetails = [
  'Connect ESP32 to your computer via USB cable. The onboard LED should light up. <br>Windows: check Device Manager → Ports for "COMx".',
  'OLED uses I2C:<br>SDA → GPIO 21<br>SCL → GPIO 22<br>VCC → 3.3V<br>GND → GND',
  'INMP441 Mic uses I2S:<br>SCK → GPIO 14<br>WS → GPIO 15<br>SD → GPIO 32<br>VDD → 3.3V<br>GND → GND',
  'MAX98357A Speaker uses I2S:<br>BCLK → GPIO 26<br>LRC → GPIO 25<br>DIN → GPIO 33<br>VIN → 5V<br>GND → GND',
  'Button:<br>One leg → GPIO 0<br>Other leg → GND<br>(Built-in BOOT button works too — no wiring needed!)',
  'Plug in the USB cable to your computer.<br>ESP32 should power on. OLED will show robot eyes.<br>✓ You\'re ready for configuration!'
];

function updateWiringStep() {
  document.querySelectorAll('#wiring-steps li').forEach((li, i) => {
    li.classList.toggle('active', i === wiringStep);
    li.classList.toggle('done', i < wiringStep);
  });
  document.getElementById('step-detail').innerHTML = stepDetails[wiringStep];
  document.getElementById('prev-step-btn').disabled = wiringStep === 0;
  document.getElementById('mark-done-btn').style.display = wiringStep >= 5 ? 'none' : '';
  document.getElementById('to-config-btn').style.display = wiringStep >= 5 ? '' : 'none';

  // Highlight connections in SVG
  const conns = document.querySelectorAll('#connections path, #connections line, #connections polyline');
  conns.forEach((c, i) => c.setAttribute('opacity', '0.15'));
  const highlightGroups = {
    0: [], // power — no connections to highlight
    1: [0, 1], // OLED: SDA, SCL
    2: [2, 3, 4], // Mic: SCK, WS, SD
    3: [5, 6, 7], // Speaker: BCLK, LRC, DIN
    4: [8], // Button
    5: [0, 1, 2, 3, 4, 5, 6, 7, 8] // All
  };
  (highlightGroups[wiringStep] || []).forEach(i => {
    conns[i] && conns[i].setAttribute('opacity', '1');
  });
}

document.getElementById('mark-done-btn').addEventListener('click', () => {
  if (wiringStep < 5) {
    wiringStep++;
    updateWiringStep();
  }
});

document.getElementById('prev-step-btn').addEventListener('click', () => {
  if (wiringStep > 0) {
    wiringStep--;
    updateWiringStep();
  }
});

// ===== Stage 2: Config Builder =====
document.getElementById('gen-config-btn').addEventListener('click', () => {
  const config = {
    llm: {
      backend: 'deepseek',
      deepseek: {
        api_key: document.getElementById('cfg-apikey').value || 'sk-your-api-key-here',
        base_url: 'https://api.deepseek.com',
        model: document.getElementById('cfg-model').value || 'deepseek-chat',
        system_prompt: '你是一个简短、精炼的中文助手，每次回答一句话或两句话。你的名字是iBot，是一个桌宠机器人'
      }
    },
    stt: {
      provider: document.getElementById('cfg-stt').value,
      timeout: 5,
      device_index: null,
      google: { language: document.getElementById('cfg-lang').value }
    },
    tts: {
      voice: document.getElementById('cfg-voice').value,
      rate: '+50%'
    },
    serial: {
      port: document.getElementById('cfg-port').value || 'auto',
      baud: parseInt(document.getElementById('cfg-baud').value) || 921600
    }
  };

  let yaml = '# iBot Configuration\n# Generated by iBot Setup Wizard\n\n';
  yaml += 'llm:\n  backend: ' + config.llm.backend + '\n';
  yaml += '  deepseek:\n    api_key: "' + config.llm.deepseek.api_key + '"\n';
  yaml += '    base_url: "' + config.llm.deepseek.base_url + '"\n';
  yaml += '    model: "' + config.llm.deepseek.model + '"\n';
  yaml += '    system_prompt: "' + config.llm.deepseek.system_prompt + '"\n\n';
  yaml += 'stt:\n  provider: ' + config.stt.provider + '\n';
  yaml += '  timeout: 5\n';
  yaml += '  google:\n    language: ' + config.stt.google.language + '\n\n';
  yaml += 'tts:\n  voice: "' + config.tts.voice + '"\n';
  yaml += '  rate: "+50%"\n\n';
  yaml += 'serial:\n  port: "' + config.serial.port + '"\n';
  yaml += '  baud: ' + config.serial.baud + '\n';

  window._generatedConfig = yaml;
  document.getElementById('download-area').classList.add('show');
});

document.getElementById('download-btn').addEventListener('click', () => {
  const blob = new Blob([window._generatedConfig], {type: 'text/yaml'});
  const url = URL.createObjectURL(blob);
  const a = document.createElement('a');
  a.href = url;
  a.download = 'config.yaml';
  a.click();
  URL.revokeObjectURL(url);
});

document.getElementById('detect-port-btn').addEventListener('click', async () => {
  try {
    const port = await navigator.serial.requestPort();
    document.getElementById('cfg-port').value = 'auto'; // Web Serial found one
    alert('Port detected! Set to "auto" — ESP32 will be found automatically.');
  } catch (e) {
    alert('No port selected. Enter manually (e.g. COM3).');
  }
});

document.getElementById('test-key-btn').addEventListener('click', async () => {
  const key = document.getElementById('cfg-apikey').value.trim();
  if (!key.startsWith('sk-')) { alert('Invalid API key format. Should start with sk-'); return; }
  const btn = document.getElementById('test-key-btn');
  btn.textContent = '...';
  try {
    const resp = await fetch('https://api.deepseek.com/v1/models', {
      headers: { 'Authorization': 'Bearer ' + key }
    });
    if (resp.ok) {
      alert('API key is valid! DeepSeek API connected.');
    } else {
      alert('API key rejected (status ' + resp.status + '). Check your key.');
    }
  } catch (e) {
    alert('Connection failed: ' + e.message + '. The API test may be blocked by CORS in browser. Try the key in config.yaml directly.');
  }
  btn.textContent = 'Test';
});

// ===== Stage 3: Diagnostics =====
document.getElementById('start-diag-btn').addEventListener('click', async () => {
  const output = document.getElementById('diag-output');
  output.innerHTML = '<div class="diag-line">iBot Diagnostic Checker v1.0</div>';

  function log(msg, cls) {
    const div = document.createElement('div');
    div.className = 'diag-line ' + (cls || '');
    div.innerHTML = msg;
    output.appendChild(div);
    output.scrollTop = output.scrollHeight;
  }

  // Test 1: COM port scan
  log('... Scanning COM ports', 'running');
  let ports = [];
  try {
    ports = await navigator.serial.getPorts();
  } catch (e) {}
  if (ports.length > 0) {
    log('✅ Found ' + ports.length + ' serial port(s)', 'pass');
  } else {
    log('⚠ No serial ports found. Plug in ESP32 and reload.', 'fail');
  }

  // Test 2: ESP32 heartbeat
  log('... Connecting to ESP32', 'running');
  let esp32 = null;
  try {
    esp32 = await navigator.serial.requestPort();
    await esp32.open({ baudRate: 921600 });
    log('✅ Serial connection opened', 'pass');
  } catch (e) {
    log('❌ Could not connect to ESP32: ' + e.message, 'fail');
  }

  // Test 3: OLED emotion cycle
  if (esp32) {
    log('... Testing OLED emotions (look at the robot!)', 'running');
    // Build and send DIAG_DISPLAY frames (simplified — serial writes raw bytes)
    const writer = esp32.writable.getWriter();
    const emotions = [0x00, 0x01, 0x02, 0x03]; // HAPPY, TIRED, ANGRY, DEFAULT
    const names = ['HAPPY', 'TIRED', 'ANGRY', 'DEFAULT'];
    for (let i = 0; i < emotions.length; i++) {
      // Build a minimal DIAG_DISPLAY frame (simplified COBS)
      const pre_cobs = new Uint8Array([0x24, i, 1, 0, emotions[i], 0x24 ^ i ^ 1 ^ 0 ^ emotions[i]]);
      // COBS encode
      const encoded = cobsEncodeJS(pre_cobs);
      await writer.write(encoded);
      log('    Displaying: ' + names[i], 'running');
      await new Promise(r => setTimeout(r, 1000));
    }
    writer.releaseLock();
    log('✅ OLED emotion cycle complete — confirm visually', 'pass');
  }

  // Test 4: Speaker test
  if (esp32) {
    log('... Testing speaker (listen for "你好，我是iBot")', 'running');
    try {
      const writer = esp32.writable.getWriter();
      // Generate a simple 1kHz sine tone as "hello" test (16kHz mono S16_LE, 0.5s)
      const toneLen = 8000; // 0.5s @ 16kHz
      const tone = new Int16Array(toneLen);
      for (let i = 0; i < toneLen; i++) {
        tone[i] = Math.floor(Math.sin(2 * Math.PI * 1000 * i / 16000) * 8000);
      }
      const pcm = new Uint8Array(tone.buffer);
      // Send DIAG_SPEAKER frame with PCM tone
      const header = new Uint8Array([0x25, 4, pcm.length & 0xFF, (pcm.length >> 8) & 0xFF]);
      const pre_cobs = new Uint8Array(header.length + pcm.length + 1);
      pre_cobs.set(header);
      pre_cobs.set(pcm, header.length);
      pre_cobs[pre_cobs.length - 1] = computeChecksum(pre_cobs.subarray(0, pre_cobs.length - 1));
      await writer.write(cobsEncodeJS(pre_cobs));
      writer.releaseLock();
      log('✅ Test tone sent — confirm you heard a beep from the speaker', 'pass');
      log('   Full TTS test: run python main.py for actual speech', '');
    } catch (e) {
      log('❌ Speaker test failed: ' + e.message, 'fail');
    }
  }

  // Test 5: Mic level
  if (esp32) {
    log('... Testing microphone (streaming levels for 3s)', 'running');
    document.getElementById('level-bar').style.display = 'block';
    try {
      const writer = esp32.writable.getWriter();
      // Send DIAG_MIC_START
      const startFrame = new Uint8Array([0x26, 5, 0, 0, 0x26 ^ 5]);
      await writer.write(cobsEncodeJS(startFrame));
      writer.releaseLock();

      // Read AUDIO_CHUNK frames for 3 seconds
      const reader = esp32.readable.getReader();
      const startTime = Date.now();
      let buffer = [];
      while (Date.now() - startTime < 3000) {
        try {
          const { value, done } = await reader.read();
          if (done) break;
          if (value) buffer.push(...value);
          // Try to parse a frame from buffer
          const delimIdx = buffer.indexOf(0);
          if (delimIdx >= 0) {
            const frameData = buffer.splice(0, delimIdx + 1);
            // Heuristic: if we have a payload, show level
            const level = Math.min(100, (frameData.length / 512) * 100);
            document.getElementById('level-fill').style.width = level + '%';
          }
        } catch { break; }
      }
      reader.releaseLock();

      // Send DIAG_MIC_STOP
      const writer2 = esp32.writable.getWriter();
      const stopFrame = new Uint8Array([0x27, 6, 0, 0, 0x27 ^ 6]);
      await writer2.write(cobsEncodeJS(stopFrame));
      writer2.releaseLock();

      document.getElementById('level-bar').style.display = 'none';
      log('✅ Mic streaming complete — level bar should have moved while speaking', 'pass');
    } catch (e) {
      log('❌ Mic test failed: ' + e.message, 'fail');
      document.getElementById('level-bar').style.display = 'none';
    }
  }

  log('', '');
  log('Diagnostics complete. Flash firmware and run main.py for full test.', '');

  function computeChecksum(data) {
    let c = 0;
    for (const b of data) c ^= b;
    return c;
  }
});

// Minimal COBS encode for JS (diagnostic commands only)
function cobsEncodeJS(data) {
  const result = [];
  let codeIdx = 0;
  let code = 1;
  result.push(0);
  for (const byte of data) {
    if (byte === 0) {
      result[codeIdx] = code;
      code = 1;
      result.push(0);
      codeIdx = result.length - 1;
    } else {
      result.push(byte);
      code++;
      if (code === 0xFF) {
        result[codeIdx] = code;
        code = 1;
        result.push(0);
        codeIdx = result.length - 1;
      }
    }
  }
  result[codeIdx] = code;
  result.push(0);
  return new Uint8Array(result);
}
</script>
</body>
</html>
```

- [ ] **Step 3: Commit**

```bash
git add docs/website/index.html
git commit -m "feat: add iBot guided setup website (wiring wizard + config + diagnostics)"
```

---

### Task 11: Final review and tag

- [ ] **Step 1: Run full test suite one final time**

Run: `pytest tests/ -v`
Expected: All tests PASS

- [ ] **Step 2: Verify git status is clean**

Run: `git status`
Expected: working tree clean

- [ ] **Step 3: Commit any remaining files**

```bash
git add -A
git commit -m "chore: final integration, all tests passing"
```
