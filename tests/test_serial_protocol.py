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
