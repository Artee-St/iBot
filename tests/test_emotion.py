import pytest
from modules.emotion import VALID_EMOTIONS, DEFAULT_REPLY, normalize, validate

class TestValidate:
    def test_valid_emotions(self):
        for emotion in VALID_EMOTIONS:
            assert validate(emotion) is True

    def test_invalid_emotion(self):
        assert validate("INVALID") is False
        assert validate("") is False
        assert validate("excited") is False

class TestNormalize:
    def test_exact_match(self):
        assert normalize("HAPPY") == "HAPPY"
        assert normalize("DEFAULT") == "DEFAULT"

    def test_case_insensitive(self):
        assert normalize("happy") == "HAPPY"
        assert normalize("Happy") == "HAPPY"
        assert normalize("tired") == "TIRED"

    def test_invalid_returns_default(self):
        assert normalize("unknown") == "DEFAULT"
        assert normalize("") == "DEFAULT"
        assert normalize("excited") == "DEFAULT"

    def test_former_sad_returns_default(self):
        """SAD was removed — should now fall back to DEFAULT"""
        assert normalize("SAD") == "DEFAULT"

class TestConstants:
    def test_default_reply(self):
        assert DEFAULT_REPLY == "你好！"

    def test_valid_emotions_set(self):
        assert VALID_EMOTIONS == {"HAPPY", "TIRED", "ANGRY", "DEFAULT"}
