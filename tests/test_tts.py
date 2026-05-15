import pytest
from unittest.mock import Mock, patch, AsyncMock
from modules.tts import TextToSpeech

@pytest.fixture
def tts_config():
    return {
        "voice": "zh-CN-XiaoxiaoNeural",
        "rate": "+50%"
    }

class TestTextToSpeech:
    def test_init(self, tts_config):
        tts = TextToSpeech(tts_config)
        assert tts._voice == "zh-CN-XiaoxiaoNeural"
        assert tts._rate == "+50%"

    @patch("modules.tts.edge_tts")
    @patch("modules.tts.asyncio")
    def test_speak_empty_returns_early(self, mock_asyncio, mock_edge, tts_config):
        tts = TextToSpeech(tts_config)
        tts.speak("")
        mock_asyncio.run.assert_not_called()

    @patch("modules.tts.edge_tts")
    @patch("modules.tts.asyncio")
    def test_speak_none_returns_early(self, mock_asyncio, mock_edge, tts_config):
        tts = TextToSpeech(tts_config)
        tts.speak(None)
        mock_asyncio.run.assert_not_called()

    @patch("modules.tts.edge_tts")
    @patch("modules.tts.asyncio")
    def test_speak_error_caught(self, mock_asyncio, mock_edge, tts_config):
        mock_asyncio.run.side_effect = Exception("Network error")
        
        tts = TextToSpeech(tts_config)
        tts.speak("你好")  # Should not raise
        
        mock_asyncio.run.assert_called_once()
