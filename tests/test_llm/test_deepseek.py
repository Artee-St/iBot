import pytest
from unittest.mock import Mock, patch
from modules.llm.deepseek import DeepSeekBackend
from modules.llm.base import DEFAULT_RESULT
from modules.emotion import VALID_EMOTIONS


@pytest.fixture
def mock_config():
    return {
        "api_key": "test-key",
        "base_url": "https://api.test.com",
        "model": "test-model",
        "system_prompt": "test prompt"
    }


class TestDeepSeekBackend:
    @patch("modules.llm.deepseek.OpenAI")
    def test_init(self, mock_openai, mock_config):
        backend = DeepSeekBackend(mock_config)
        assert backend._api_key == "test-key"
        mock_openai.assert_called_once_with(
            api_key="test-key",
            base_url="https://api.test.com"
        )

    @patch("modules.llm.deepseek.OpenAI")
    def test_successful_function_call(self, mock_openai, mock_config):
        mock_client = Mock()
        mock_openai.return_value = mock_client

        mock_response = Mock()
        mock_message = Mock()
        mock_function_call = Mock()
        mock_function_call.arguments = '{"reply": "你好", "emotion": "HAPPY"}'
        mock_message.function_call = mock_function_call
        mock_response.choices = [Mock(message=mock_message)]

        mock_client.chat.completions.create.return_value = mock_response

        backend = DeepSeekBackend(mock_config)
        result = backend.generate_reply("你好")

        assert result["reply"] == "你好"
        assert result["emotion"] == "HAPPY"

    @patch("modules.llm.deepseek.OpenAI")
    def test_api_error_returns_default(self, mock_openai, mock_config):
        mock_client = Mock()
        mock_openai.return_value = mock_client
        mock_client.chat.completions.create.side_effect = Exception("API Error")

        backend = DeepSeekBackend(mock_config)
        result = backend.generate_reply("你好")

        assert result == DEFAULT_RESULT

    @patch("modules.llm.deepseek.OpenAI")
    def test_invalid_emotion_normalized(self, mock_openai, mock_config):
        mock_client = Mock()
        mock_openai.return_value = mock_client

        mock_response = Mock()
        mock_message = Mock()
        mock_function_call = Mock()
        mock_function_call.arguments = '{"reply": "你好", "emotion": "excited"}'
        mock_message.function_call = mock_function_call
        mock_response.choices = [Mock(message=mock_message)]

        mock_client.chat.completions.create.return_value = mock_response

        backend = DeepSeekBackend(mock_config)
        result = backend.generate_reply("你好")

        assert result["emotion"] == "DEFAULT"
