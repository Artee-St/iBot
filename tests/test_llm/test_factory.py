import pytest
from unittest.mock import patch
from modules.llm import create_llm_backend

class TestCreateLLMBackend:
    @patch("modules.llm.deepseek.OpenAI")
    def test_create_deepseek(self, mock_openai):
        config = {
            "backend": "deepseek",
            "deepseek": {
                "api_key": "test-key",
                "base_url": "https://api.test.com",
                "model": "test-model"
            }
        }
        backend = create_llm_backend(config)
        from modules.llm.deepseek import DeepSeekBackend
        assert isinstance(backend, DeepSeekBackend)

    def test_create_llama_cpp(self):
        config = {
            "backend": "llama_cpp",
            "llama_cpp": {
                "base_url": "http://localhost:8080",
                "model": "test-model"
            }
        }
        backend = create_llm_backend(config)
        from modules.llm.llama_cpp import LlamaCppBackend
        assert isinstance(backend, LlamaCppBackend)

    def test_unknown_backend_raises_error(self):
        config = {"backend": "unknown"}
        with pytest.raises(ValueError, match="Unknown LLM backend"):
            create_llm_backend(config)
