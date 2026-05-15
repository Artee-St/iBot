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
        assert normalize("SAD") == "SAD"
        assert normalize("DEFAULT") == "DEFAULT"

    def test_case_insensitive(self):
        assert normalize("happy") == "HAPPY"
        assert normalize("Happy") == "HAPPY"
        assert normalize("tired") == "TIRED"

    def test_invalid_returns_default(self):
        assert normalize("unknown") == "DEFAULT"
        assert normalize("") == "DEFAULT"
        assert normalize("excited") == "DEFAULT"

class TestConstants:
    def test_default_reply(self):
        assert DEFAULT_REPLY == "你好！"

    def test_valid_emotions_set(self):
        assert VALID_EMOTIONS == {"HAPPY", "SAD", "TIRED", "ANGRY", "DEFAULT"}
