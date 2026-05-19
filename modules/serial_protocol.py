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
    # Reserve space for first code byte
    result = bytearray([0])
    code_idx = 0
    code = 1
    for byte in data:
        if byte == 0:
            result[code_idx] = code
            code = 1
            result.append(0)  # placeholder for next code byte
            code_idx = len(result) - 1
        else:
            result.append(byte)
            code += 1
            if code == 0xFF:
                result[code_idx] = 0xFF
                code = 1
                result.append(0)  # placeholder for next code byte
                code_idx = len(result) - 1
    result[code_idx] = code
    result.append(0)  # frame delimiter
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
        # code includes itself; data bytes are code-1
        data_count = code - 1
        end = i + data_count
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
