import pytest
from unittest.mock import Mock, patch
from modules.llm.llama_cpp import LlamaCppBackend
from modules.llm.base import DEFAULT_RESULT


@pytest.fixture
def mock_config():
    return {
        "base_url": "http://localhost:8080",
        "model": "test-model",
        "timeout": 10
    }


class TestLlamaCppBackend:
    def test_init(self, mock_config):
        backend = LlamaCppBackend(mock_config)
        assert backend._base_url == "http://localhost:8080"
        assert backend._model == "test-model"
        assert backend._timeout == 10

    @patch("modules.llm.llama_cpp.requests.post")
    def test_successful_json_response(self, mock_post, mock_config):
        mock_response = Mock()
        mock_response.json.return_value = {
            "choices": [{"message": {"content": '{"reply": "你好", "emotion": "HAPPY"}'}}]
        }
        mock_post.return_value = mock_response
        
        backend = LlamaCppBackend(mock_config)
        result = backend.generate_reply("你好")
        
        assert result["reply"] == "你好"
        assert result["emotion"] == "HAPPY"

    @patch("modules.llm.llama_cpp.requests.post")
    def test_network_error_returns_default(self, mock_post, mock_config):
        mock_post.side_effect = Exception("Connection refused")
        
        backend = LlamaCppBackend(mock_config)
        result = backend.generate_reply("你好")
        
        assert result == DEFAULT_RESULT

    @patch("modules.llm.llama_cpp.requests.post")
    def test_invalid_json_fallback(self, mock_post, mock_config):
        mock_response = Mock()
        mock_response.json.return_value = {
            "choices": [{"message": {"content": "not json at all"}}]
        }
        mock_post.return_value = mock_response
        
        backend = LlamaCppBackend(mock_config)
        result = backend.generate_reply("你好")
        
        assert result["reply"] == "not json at all"
        assert result["emotion"] == "DEFAULT"
