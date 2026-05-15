import pytest
from modules.llm.base import LLMBackend, DEFAULT_RESULT
from modules.emotion import DEFAULT_REPLY, VALID_EMOTIONS

class TestConstants:
    def test_default_result_structure(self):
        assert isinstance(DEFAULT_RESULT, dict)
        assert "reply" in DEFAULT_RESULT
        assert "emotion" in DEFAULT_RESULT

    def test_default_result_values(self):
        assert DEFAULT_RESULT["reply"] == DEFAULT_REPLY
        assert DEFAULT_RESULT["emotion"] == "DEFAULT"

class TestLLMBackend:
    def test_is_abstract(self):
        with pytest.raises(TypeError):
            LLMBackend()

    def test_subclass_must_implement(self):
        class IncompleteBackend(LLMBackend):
            pass
        
        with pytest.raises(TypeError):
            IncompleteBackend()

    def test_valid_subclass(self):
        class ValidBackend(LLMBackend):
            def generate_reply(self, user_text: str) -> dict:
                return DEFAULT_RESULT
        
        backend = ValidBackend()
        result = backend.generate_reply("test")
        assert result == DEFAULT_RESULT
