import pytest
from unittest.mock import Mock, patch
from modules.stt import SpeechRecognizer

@pytest.fixture
def google_config():
    return {
        "provider": "google",
        "timeout": 5,
        "device_index": None,
        "google": {"language": "zh-CN"}
    }

@pytest.fixture
def azure_config():
    return {
        "provider": "azure",
        "timeout": 5,
        "device_index": None,
        "azure": {
            "key": "test-key",
            "region": "eastasia",
            "language": "zh-CN"
        }
    }

class TestSpeechRecognizer:
    @patch("modules.stt.sr.Recognizer")
    def test_init_google(self, mock_recognizer, google_config):
        with patch("modules.stt.AZURE_AVAILABLE", False):
            recognizer = SpeechRecognizer(google_config)
            assert recognizer._provider == "google"
            assert recognizer._language == "zh-CN"
            mock_recognizer.assert_called_once()

    @patch("modules.stt.sr.Recognizer")
    def test_init_azure_missing_key_raises(self, mock_recognizer):
        bad_config = {
            "provider": "azure",
            "azure": {"region": "eastasia"}
        }
        with patch("modules.stt.AZURE_AVAILABLE", True):
            with pytest.raises(ValueError, match="key"):
                SpeechRecognizer(bad_config)

    @patch("modules.stt.sr.Recognizer")
    def test_listen_error_returns_empty(self, mock_recognizer, google_config):
        mock_instance = Mock()
        mock_recognizer.return_value = mock_instance
        mock_instance.listen.side_effect = Exception("fail")
        
        with patch("modules.stt.AZURE_AVAILABLE", False):
            recognizer = SpeechRecognizer(google_config)
            with patch("modules.stt.sr.Microphone"):
                result = recognizer.listen()
            assert result == ""
