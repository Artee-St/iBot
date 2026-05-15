# iBot 模块化重构 Implementation Plan

> **For agentic workers:** REQUIRED: Use superpowers:subagent-driven-development (if subagents available) or superpowers:executing-plans to implement this plan. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** 将 iBot 从单文件脚本重构为模块化架构，支持 DeepSeek API 和 llama.cpp server 两种 LLM 后端可切换。

**Architecture:** 按功能划分模块 (emotion, stt, tts, llm/*, arduino)，通过 config.yaml 驱动行为，main.py 组装主循环。每个模块有清晰边界和可测试接口。

**Tech Stack:** Python 3.10+, openai SDK, speech_recognition, azure-cognitiveservices-speech, edge-tts, pyyaml, pyserial, requests, pytest

---

## File Structure

```
iBot/
├── config.example.yaml          # 新建 - 配置模板
├── requirements.txt             # 新建 - Python 依赖
├── main.py                      # 新建 - 主循环
├── modules/
│   ├── __init__.py              # 新建 - 包初始化
│   ├── emotion.py               # 新建 - 情绪常量与校验
│   ├── stt.py                   # 新建 - 语音识别
│   ├── tts.py                   # 新建 - 语音合成
│   ├── arduino.py               # 新建 - 串口通信
│   └── llm/
│       ├── __init__.py          # 新建 - LLM 工厂
│       ├── base.py              # 新建 - 抽象基类
│       ├── deepseek.py          # 新建 - DeepSeek API
│       └── llama_cpp.py         # 新建 - llama.cpp server
└── tests/
    ├── __init__.py              # 新建
    ├── test_emotion.py          # 新建
    ├── test_stt.py              # 新建
    ├── test_tts.py              # 新建
    ├── test_arduino.py          # 新建
    └── test_llm/
        ├── __init__.py          # 新建
        ├── test_base.py         # 新建
        ├── test_deepseek.py     # 新建
        └── test_llama_cpp.py    # 新建
```

---

## Chunk 1: Foundation - emotion, config, requirements

### Task 1: emotion.py + tests

**Files:**
- Create: `modules/emotion.py`
- Create: `tests/test_emotion.py`

- [ ] **Step 1: Write tests for emotion module**

```python
# tests/test_emotion.py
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
```

- [ ] **Step 2: Run tests to verify they fail**

```bash
cd "Y:\Document\iBot"
python -m pytest tests/test_emotion.py -v
```
Expected: FAIL with "ModuleNotFoundError: No module named 'modules'"

- [ ] **Step 3: Implement emotion.py**

```python
# modules/emotion.py
"""情绪常量与校验模块"""

VALID_EMOTIONS = {"HAPPY", "SAD", "TIRED", "ANGRY", "DEFAULT"}
DEFAULT_REPLY = "你好！"


def validate(raw_emotion: str) -> bool:
    """检查是否为合法情绪值"""
    return raw_emotion.upper() in VALID_EMOTIONS


def normalize(raw_emotion: str) -> str:
    """将任意输入映射到合法情绪值
    
    策略: 转大写 → 精确匹配 → 失败则返回 DEFAULT
    """
    normalized = raw_emotion.strip().upper()
    if normalized in VALID_EMOTIONS:
        return normalized
    return "DEFAULT"
```

- [ ] **Step 4: Create modules/__init__.py**

```python
# modules/__init__.py
```

- [ ] **Step 5: Run tests to verify they pass**

```bash
cd "Y:\Document\iBot"
python -m pytest tests/test_emotion.py -v
```
Expected: All tests PASS

---

### Task 2: config.example.yaml + requirements.txt

**Files:**
- Create: `config.example.yaml`
- Create: `requirements.txt`

- [ ] **Step 1: Create config.example.yaml**

```yaml
# iBot 配置文件 - 从本文件复制为 config.yaml 后修改
# 不要直接修改本文件 (会被 git 跟踪)

llm:
  backend: deepseek  # deepseek | llama_cpp
  deepseek:
    api_key: "sk-your-api-key-here"
    base_url: "https://api.deepseek.com"
    model: "deepseek-chat"
    system_prompt: "你是一个简短、精炼的中文助手，每次回答一句话或两句话。你的名字是iBot，是一个桌宠机器人"
  llama_cpp:
    base_url: "http://localhost:8080"
    model: "default"
    timeout: 30

stt:
  provider: google  # azure | google
  timeout: 5
  device_index: null
  azure:
    key: "your-azure-key-here"
    region: "eastasia"
    language: "zh-CN"
  google:
    language: "zh-CN"

tts:
  voice: "zh-CN-XiaoxiaoNeural"
  rate: "+50%"

arduino:
  enabled: true
  port: "auto"
  baud: 9600
  scan_range: [1, 2, 3, 4, 5, 6, 7, 8, 9, 10]
```

- [ ] **Step 2: Create requirements.txt**

```
openai>=1.0.0
speechrecognition>=3.10.0
azure-cognitiveservices-speech>=1.30.0
edge-tts>=6.1.0
pyyaml>=6.0
pyserial>=3.5
requests>=2.31.0
pyaudio>=0.2.13
pytest>=7.0.0
```

注: pyaudio 在 Windows 上需通过 `pip install pipwin; pipwin install pyaudio` 安装。

---

## Chunk 2: LLM Module

### Task 3: llm/base.py + tests

**Files:**
- Create: `modules/llm/base.py`
- Create: `modules/llm/__init__.py`
- Create: `tests/test_llm/test_base.py`

- [ ] **Step 1: Write tests for LLM base**

```python
# tests/test_llm/test_base.py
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
```

- [ ] **Step 2: Run tests to verify they fail**

```bash
cd "Y:\Document\iBot"
python -m pytest tests/test_llm/test_base.py -v
```
Expected: FAIL with "ModuleNotFoundError"

- [ ] **Step 3: Implement llm/base.py**

```python
# modules/llm/base.py
"""LLM 后端抽象基类"""
from abc import ABC, abstractmethod
from modules.emotion import DEFAULT_REPLY

DEFAULT_RESULT = {"reply": DEFAULT_REPLY, "emotion": "DEFAULT"}


class LLMBackend(ABC):
    """LLM 后端抽象基类
    
    所有 LLM 后端必须继承此类并实现 generate_reply 方法。
    无状态设计: 每次调用独立，不维护对话历史。
    """
    
    @abstractmethod
    def generate_reply(self, user_text: str) -> dict:
        """生成回复和情绪
        
        Args:
            user_text: 用户输入的文本
            
        Returns:
            {"reply": str, "emotion": str}
            异常时返回 DEFAULT_RESULT
        """
        pass
```

- [ ] **Step 4: Create modules/llm/__init__.py (empty for now, factory added later)**

```python
# modules/llm/__init__.py
from modules.llm.base import LLMBackend, DEFAULT_RESULT

__all__ = ["LLMBackend", "DEFAULT_RESULT"]
```

- [ ] **Step 5: Run tests to verify they pass**

```bash
cd "Y:\Document\iBot"
python -m pytest tests/test_llm/test_base.py -v
```
Expected: All tests PASS

---

### Task 4: llm/deepseek.py + tests

**Files:**
- Create: `modules/llm/deepseek.py`
- Create: `tests/test_llm/test_deepseek.py`

- [ ] **Step 1: Write tests for DeepSeek backend (mocked)**

```python
# tests/test_llm/test_deepseek.py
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
```

- [ ] **Step 2: Run tests to verify they fail**

```bash
cd "Y:\Document\iBot"
python -m pytest tests/test_llm/test_deepseek.py -v
```
Expected: FAIL

- [ ] **Step 3: Implement llm/deepseek.py**

```python
# modules/llm/deepseek.py
"""DeepSeek API LLM 后端"""
import json
import logging
from openai import OpenAI
from modules.llm.base import LLMBackend, DEFAULT_RESULT
from modules.emotion import normalize, VALID_EMOTIONS

logger = logging.getLogger(__name__)

FUNCTION_DEFINITION = {
    "name": "set_mood_reply",
    "parameters": {
        "type": "object",
        "properties": {
            "reply": {"type": "string"},
            "emotion": {"type": "string", "enum": list(VALID_EMOTIONS)}
        },
        "required": ["reply", "emotion"]
    }
}


class DeepSeekBackend(LLMBackend):
    """DeepSeek API 后端，使用 Function Calling 获取结构化输出"""
    
    def __init__(self, config: dict):
        self._api_key = config["api_key"]
        self._base_url = config.get("base_url", "https://api.deepseek.com")
        self._model = config.get("model", "deepseek-chat")
        self._system_prompt = config.get(
            "system_prompt",
            "你是一个简短、精炼的中文助手，每次回答一句话或两句话。你的名字是iBot，是一个桌宠机器人"
        )
        self._client = OpenAI(api_key=self._api_key, base_url=self._base_url)
    
    def generate_reply(self, user_text: str) -> dict:
        try:
            response = self._client.chat.completions.create(
                model=self._model,
                messages=[
                    {"role": "system", "content": self._system_prompt},
                    {"role": "user", "content": user_text}
                ],
                functions=[FUNCTION_DEFINITION],
                function_call={"name": "set_mood_reply"},
                temperature=0.7,
                max_tokens=60
            )
            
            message = response.choices[0].message
            
            if hasattr(message, "function_call") and message.function_call:
                args = message.function_call.arguments
                if isinstance(args, str):
                    args = json.loads(args)
                reply = args.get("reply", DEFAULT_RESULT["reply"])
                emotion = normalize(args.get("emotion", "DEFAULT"))
            else:
                reply = message.content or DEFAULT_RESULT["reply"]
                emotion = "DEFAULT"
            
            return {"reply": reply, "emotion": emotion}
            
        except Exception as e:
            logger.error(f"DeepSeek API error: {e}")
            return DEFAULT_RESULT
```

- [ ] **Step 4: Run tests to verify they pass**

```bash
cd "Y:\Document\iBot"
python -m pytest tests/test_llm/test_deepseek.py -v
```
Expected: All tests PASS

---

### Task 5: llm/llama_cpp.py + tests

**Files:**
- Create: `modules/llm/llama_cpp.py`
- Create: `tests/test_llm/test_llama_cpp.py`

- [ ] **Step 1: Write tests for llama.cpp backend (mocked)**

```python
# tests/test_llm/test_llama_cpp.py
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
    def test_invalid_json_returns_default(self, mock_post, mock_config):
        mock_response = Mock()
        mock_response.json.return_value = {
            "choices": [{"message": {"content": "not json at all"}}]
        }
        mock_post.return_value = mock_response
        
        backend = LlamaCppBackend(mock_config)
        result = backend.generate_reply("你好")
        
        assert result["reply"] == "not json at all"
        assert result["emotion"] == "DEFAULT"
```

- [ ] **Step 2: Run tests to verify they fail**

```bash
cd "Y:\Document\iBot"
python -m pytest tests/test_llm/test_llama_cpp.py -v
```
Expected: FAIL

- [ ] **Step 3: Implement llm/llama_cpp.py**

```python
# modules/llm/llama_cpp.py
"""llama.cpp server LLM 后端"""
import json
import re
import logging
import requests
from modules.llm.base import LLMBackend, DEFAULT_RESULT
from modules.emotion import normalize

logger = logging.getLogger(__name__)

PROMPT_TEMPLATE = """你是桌宠 iBot。用户说一句话后：
1. 给出友好的回答 reply
2. 判断你的情绪 emotion（HAPPY, SAD, TIRED, ANGRY, DEFAULT）

严格只输出 JSON，不要任何文字解释：
{{"reply": "这里是回答", "emotion": "这里是情绪"}}

用户说: "{user_text}"
"""


class LlamaCppBackend(LLMBackend):
    """llama.cpp server 后端，通过 HTTP API 调用"""
    
    def __init__(self, config: dict):
        self._base_url = config.get("base_url", "http://localhost:8080")
        self._model = config.get("model", "default")
        self._timeout = config.get("timeout", 30)
    
    def generate_reply(self, user_text: str) -> dict:
        try:
            payload = {
                "model": self._model,
                "messages": [
                    {"role": "user", "content": PROMPT_TEMPLATE.format(user_text=user_text)}
                ],
                "temperature": 0.7,
                "max_tokens": 100
            }
            
            response = requests.post(
                f"{self._base_url}/v1/chat/completions",
                json=payload,
                headers={"Content-Type": "application/json"},
                timeout=self._timeout
            )
            response.raise_for_status()
            
            data = response.json()
            content = data["choices"][0]["message"]["content"]
            
            match = re.search(r"\{.*\}", content, re.DOTALL)
            if match:
                result = json.loads(match.group(0))
                reply = result.get("reply", content)
                emotion = normalize(result.get("emotion", "DEFAULT"))
            else:
                reply = content
                emotion = "DEFAULT"
            
            return {"reply": reply, "emotion": emotion}
            
        except Exception as e:
            logger.error(f"llama.cpp server error: {e}")
            return DEFAULT_RESULT
```

- [ ] **Step 4: Run tests to verify they pass**

```bash
cd "Y:\Document\iBot"
python -m pytest tests/test_llm/test_llama_cpp.py -v
```
Expected: All tests PASS

---

### Task 6: llm/__init__.py factory

**Files:**
- Modify: `modules/llm/__init__.py`

- [ ] **Step 1: Write tests for factory**

```python
# Add to tests/test_llm/test_base.py or create test_factory.py
import pytest
from modules.llm import create_llm_backend

class TestCreateLLMBackend:
    def test_create_deepseek(self):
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
```

- [ ] **Step 2: Run tests to verify they fail**

```bash
cd "Y:\Document\iBot"
python -m pytest tests/test_llm/test_base.py::TestCreateLLMBackend -v
```
Expected: FAIL (create_llm_backend not defined)

- [ ] **Step 3: Implement factory in llm/__init__.py**

```python
# modules/llm/__init__.py
"""LLM 后端工厂"""
from modules.llm.base import LLMBackend, DEFAULT_RESULT

__all__ = ["LLMBackend", "DEFAULT_RESULT", "create_llm_backend"]


def create_llm_backend(config: dict) -> LLMBackend:
    """根据配置创建 LLM 后端实例
    
    Args:
        config: llm 配置字典
        
    Returns:
        LLMBackend 实例
        
    Raises:
        ValueError: 如果 backend 类型未知
    """
    backend = config.get("backend", "")
    
    if backend == "deepseek":
        from modules.llm.deepseek import DeepSeekBackend
        return DeepSeekBackend(config["deepseek"])
    elif backend == "llama_cpp":
        from modules.llm.llama_cpp import LlamaCppBackend
        return LlamaCppBackend(config["llama_cpp"])
    else:
        raise ValueError(f"Unknown LLM backend: {backend}. Valid options: deepseek, llama_cpp")
```

- [ ] **Step 4: Run tests to verify they pass**

```bash
cd "Y:\Document\iBot"
python -m pytest tests/test_llm/ -v
```
Expected: All tests PASS

---

## Chunk 3: STT and TTS Modules

### Task 7: stt.py + tests

**Files:**
- Create: `tests/__init__.py` (empty, for pytest discovery)
- Create: `tests/test_llm/__init__.py` (empty, for pytest discovery)
- Create: `modules/stt.py`
- Create: `tests/test_stt.py`

- [ ] **Step 1: Create test package init files**

```python
# tests/__init__.py
# tests/test_llm/__init__.py
```

- [ ] **Step 2: Write tests for STT module (mocked)**

```python
# tests/test_stt.py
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
        recognizer = SpeechRecognizer(google_config)
        assert recognizer._provider == "google"
        assert recognizer._language == "zh-CN"
        mock_recognizer.assert_called_once()

    @patch("modules.stt.sr.Recognizer")
    def test_init_azure(self, mock_recognizer, azure_config):
        with patch("modules.stt.SpeechConfig") as mock_config, \
             patch("modules.stt.AzureRecognizer") as mock_rec:
            recognizer = SpeechRecognizer(azure_config)
            assert recognizer._provider == "azure"
            mock_config.assert_called_once()

    @patch("modules.stt.sr.Recognizer")
    def test_init_azure_missing_key_raises(self, mock_recognizer):
        bad_config = {
            "provider": "azure",
            "azure": {"region": "eastasia"}  # no key
        }
        with pytest.raises(ValueError, match="key"):
            SpeechRecognizer(bad_config)

    @patch("modules.stt.sr.Recognizer")
    def test_listen_timeout_returns_empty(self, mock_recognizer, google_config):
        mock_instance = Mock()
        mock_recognizer.return_value = mock_instance
        mock_instance.listen.side_effect = Exception("sr.WaitTimeoutError")
        
        recognizer = SpeechRecognizer(google_config)
        # listen() catches Exception and returns ""
        with patch("modules.stt.sr.Microphone"):
            result = recognizer.listen()
        assert result == ""
```

- [ ] **Step 2: Run tests to verify they fail**

```bash
cd "Y:\Document\iBot"
python -m pytest tests/test_stt.py -v
```
Expected: FAIL

- [ ] **Step 3: Implement stt.py**

```python
# modules/stt.py
"""语音识别模块 - 支持 Azure 和 Google"""
import logging
import speech_recognition as sr

logger = logging.getLogger(__name__)

# Azure SDK imports (optional, only needed if provider is azure)
try:
    from azure.cognitiveservices.speech import SpeechConfig, SpeechRecognizer as AzureRecognizer
    AZURE_AVAILABLE = True
except ImportError:
    AZURE_AVAILABLE = False


class SpeechRecognizer:
    """语音识别器"""
    
    def __init__(self, config: dict):
        self._provider = config.get("provider", "google")
        self._timeout = config.get("timeout", 5)
        self._device_index = config.get("device_index")
        
        self._recognizer = sr.Recognizer()
        
        if self._provider == "azure":
            self._init_azure(config.get("azure", {}))
        else:
            self._init_google(config.get("google", {}))
    
    def _init_azure(self, azure_config: dict):
        """初始化 Azure STT"""
        if not AZURE_AVAILABLE:
            raise ImportError("Azure STT requires 'azure-cognitiveservices-speech' package")
        
        key = azure_config.get("key")
        region = azure_config.get("region")
        language = azure_config.get("language", "zh-CN")
        
        if not key or not region:
            raise ValueError("Azure STT requires 'key' and 'region' in config")
        
        self._azure_key = key
        self._azure_region = region
        self._azure_language = language
        
        speech_config = SpeechConfig(subscription=key, region=region)
        speech_config.speech_recognition_language = language
        self._azure_recognizer = AzureRecognizer(speech_config=speech_config)
    
    def _init_google(self, google_config: dict):
        """初始化 Google STT"""
        self._language = google_config.get("language", "zh-CN")
    
    def listen(self, timeout: int = None) -> str:
        """监听用户语音并返回文本
        
        Args:
            timeout: 超时时间 (秒)，默认使用配置值
            
        Returns:
            识别的文本，无语音/超时返回空字符串
        """
        if timeout is None:
            timeout = self._timeout
        
        try:
            with sr.Microphone(device_index=self._device_index) as source:
                self._recognizer.adjust_for_ambient_noise(source, duration=1)
                logger.info("🎤 请说话...")
                audio = self._recognizer.listen(source, timeout=timeout)
            
            if self._provider == "azure":
                return self._recognize_azure(audio)
            else:
                return self._recognize_google(audio)
                
        except sr.WaitTimeoutError:
            logger.info("❌ 监听超时")
            return ""
        except sr.UnknownValueError:
            logger.info("❌ 无法识别语音")
            return ""
        except Exception as e:
            logger.error(f"语音识别错误: {e}")
            return ""
    
    def _recognize_azure(self, audio) -> str:
        """Azure 识别 (使用 speech_recognition 的 Azure 支持)"""
        return self._recognizer.recognize_azure(audio, key=self._azure_key, location=self._azure_region)
    
    def _recognize_google(self, audio) -> str:
        """Google 识别"""
        return self._recognizer.recognize_google(audio, language=self._language)
```

- [ ] **Step 4: Run tests to verify they pass**

```bash
cd "Y:\Document\iBot"
python -m pytest tests/test_stt.py -v
```
Expected: All tests PASS

---

### Task 8: tts.py + tests

**Files:**
- Create: `modules/tts.py`
- Create: `tests/test_tts.py`

- [ ] **Step 1: Write tests for TTS module (mocked)**

```python
# tests/test_tts.py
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
        tts.speak("")  # Should return without calling edge_tts
        mock_edge.Communicate.assert_not_called()

    @patch("modules.tts.edge_tts")
    @patch("modules.tts.asyncio")
    def test_speak_none_returns_early(self, mock_asyncio, mock_edge, tts_config):
        tts = TextToSpeech(tts_config)
        tts.speak(None)
        mock_edge.Communicate.assert_not_called()

    @patch("modules.tts.edge_tts")
    @patch("modules.tts.asyncio")
    def test_speak_error_caught(self, mock_asyncio, mock_edge, tts_config):
        mock_asyncio.run.side_effect = Exception("Network error")
        
        tts = TextToSpeech(tts_config)
        tts.speak("你好")  # Should not raise
        
        mock_asyncio.run.assert_called_once()
```

- [ ] **Step 2: Run tests to verify they fail**

```bash
cd "Y:\Document\iBot"
python -m pytest tests/test_tts.py -v
```
Expected: FAIL

- [ ] **Step 3: Implement tts.py**

```python
# modules/tts.py
"""语音合成模块 - 使用 edge-tts + pyaudio 播放"""
import asyncio
import logging
import io
import edge_tts
import pyaudio

logger = logging.getLogger(__name__)


class TextToSpeech:
    """语音合成器"""
    
    def __init__(self, config: dict):
        self._voice = config.get("voice", "zh-CN-XiaoxiaoNeural")
        self._rate = config.get("rate", "+0%")
        self._audio = pyaudio.PyAudio()
    
    def speak(self, text: str) -> None:
        """播报文本
        
        Args:
            text: 要播报的文本
        """
        if not text:
            return
        
        try:
            asyncio.run(self._speak_async(text))
        except Exception as e:
            logger.error(f"TTS 播报失败: {e}")
    
    async def _speak_async(self, text: str) -> None:
        """异步播报并播放音频"""
        communicate = edge_tts.Communicate(text, voice=self._voice, rate=self._rate)
        
        stream = self._audio.open(
            format=pyaudio.paInt16,
            channels=1,
            rate=24000,  # edge-tts default sample rate
            output=True
        )
        
        try:
            async for chunk in communicate.stream():
                if chunk["type"] == "audio":
                    stream.write(chunk["data"])
        finally:
            stream.stop_stream()
            stream.close()
    
    def close(self):
        """释放音频设备"""
        if self._audio:
            self._audio.terminate()
```

- [ ] **Step 4: Run tests to verify they pass**

```bash
cd "Y:\Document\iBot"
python -m pytest tests/test_tts.py -v
```
Expected: All tests PASS

---

## Chunk 4: Arduino Module

### Task 9: arduino.py + tests

**Files:**
- Create: `modules/arduino.py`
- Create: `tests/test_arduino.py`

- [ ] **Step 1: Write tests for Arduino module (mocked)**

```python
# tests/test_arduino.py
import pytest
from unittest.mock import Mock, patch, MagicMock
from modules.arduino import ArduinoConnection

class TestArduinoConnection:
    @patch("modules.arduino.serial.Serial")
    def test_connect_explicit_port(self, mock_serial):
        conn = ArduinoConnection()
        conn.connect("COM3", 9600)
        
        mock_serial.assert_called_once_with("COM3", 9600, timeout=1)
        assert conn.connected is True

    @patch("modules.arduino.serial.Serial")
    def test_connect_auto_finds_port(self, mock_serial):
        mock_serial.side_effect = [Exception("fail"), Mock(), None]  # COM1 fails, COM2 works
        
        conn = ArduinoConnection()
        conn.connect("auto", 9600, scan_range=[1, 2])
        
        assert conn.connected is True

    @patch("modules.arduino.serial.Serial")
    def test_connect_auto_no_port_found(self, mock_serial):
        mock_serial.side_effect = Exception("fail")
        
        conn = ArduinoConnection()
        conn.connect("auto", 9600, scan_range=[1])
        
        assert conn.connected is False

    @patch("modules.arduino.serial.Serial")
    def test_send_emotion(self, mock_serial):
        mock_instance = Mock()
        mock_serial.return_value = mock_instance
        
        conn = ArduinoConnection()
        conn.connect("COM3", 9600)
        conn.send_emotion("HAPPY")
        
        mock_instance.write.assert_called_once_with(b"HAPPY\n")

    def test_send_emotion_not_connected(self):
        conn = ArduinoConnection()
        conn.connected = False
        conn.send_emotion("HAPPY")  # Should not raise
```

- [ ] **Step 2: Run tests to verify they fail**

```bash
cd "Y:\Document\iBot"
python -m pytest tests/test_arduino.py -v
```
Expected: FAIL

- [ ] **Step 3: Implement arduino.py**

```python
# modules/arduino.py
"""Arduino 串口通信模块"""
import logging
import serial

logger = logging.getLogger(__name__)


class ArduinoConnection:
    """Arduino 串口连接管理器"""
    
    def __init__(self):
        self._serial = None
        self.connected = False
    
    def connect(self, port: str, baud: int = 9600, scan_range: list = None) -> bool:
        """连接到 Arduino
        
        Args:
            port: 端口号 ("auto" 或具体端口如 "COM3")
            baud: 波特率
            scan_range: 自动检测时扫描的端口号列表 [1, 2, ...]
            
        Returns:
            是否连接成功
        """
        if port == "auto":
            return self._auto_connect(baud, scan_range or list(range(1, 11)))
        else:
            return self._connect_port(port, baud)
    
    def _auto_connect(self, baud: int, scan_range: list) -> bool:
        """自动扫描可用端口"""
        for port_num in scan_range:
            if port_num >= 10:
                port_name = f"\\\\.\\COM{port_num}"
            else:
                port_name = f"COM{port_num}"
            
            if self._connect_port(port_name, baud):
                return True
        
        logger.warning("未找到可用的 Arduino 端口")
        self.connected = False
        return False
    
    def _connect_port(self, port: str, baud: int) -> bool:
        """连接指定端口"""
        try:
            self._serial = serial.Serial(port, baud, timeout=1)
            self.connected = True
            logger.info(f"📟 已连接到 Arduino: {port}")
            return True
        except Exception as e:
            logger.debug(f"端口 {port} 连接失败: {e}")
            return False
    
    def send_emotion(self, emotion: str, port: str = None, baud: int = 9600) -> None:
        """发送情绪指令
        
        Args:
            emotion: 情绪字符串 (HAPPY, SAD, TIRED, ANGRY, DEFAULT)
            port: 重连时使用的端口 (若为 None 则不重连)
            baud: 重连时使用的波特率
        """
        if not self.connected:
            if port:
                logger.info("尝试重连 Arduino...")
                if not self._connect_port(port, baud):
                    logger.warning("Arduino 重连失败，跳过情绪指令")
                    return
            else:
                logger.warning("Arduino 未连接，跳过情绪指令")
                return
        
        try:
            self._serial.write(f"{emotion}\n".encode())
            logger.info(f"📟 发送指令: {emotion}")
        except Exception as e:
            logger.warning(f"发送失败: {e}")
            self.connected = False
    
    def close(self) -> None:
        """关闭连接"""
        if self._serial and self.connected:
            try:
                self._serial.close()
            except Exception:
                pass
            self.connected = False
            logger.info("📟 Arduino 连接已关闭")
```

- [ ] **Step 4: Run tests to verify they pass**

```bash
cd "Y:\Document\iBot"
python -m pytest tests/test_arduino.py -v
```
Expected: All tests PASS

---

## Chunk 5: Main Loop Integration

### Task 10: main.py

**Files:**
- Create: `main.py`

- [ ] **Step 1: Implement main.py**

```python
# main.py
"""iBot 主程序 - 模块化版本"""
import os
import sys
import logging
import yaml
from pathlib import Path

from modules.emotion import normalize
from modules.stt import SpeechRecognizer
from modules.tts import TextToSpeech
from modules.llm import create_llm_backend
from modules.arduino import ArduinoConnection

# 配置日志 (支持 IBOT_LOG_LEVEL 环境变量)
log_level_str = os.environ.get("IBOT_LOG_LEVEL", "INFO").upper()
log_level = getattr(logging, log_level_str, logging.INFO)

logging.basicConfig(
    level=log_level,
    format="[%(levelname)s] %(message)s"
)
logger = logging.getLogger(__name__)


def load_config() -> dict:
    """加载配置文件"""
    config_path = Path(__file__).parent / "config.yaml"
    
    if not config_path.exists():
        logger.error(f"配置文件不存在: {config_path}")
        logger.error("请复制 config.example.yaml 为 config.yaml 并填入你的 API key")
        sys.exit(1)
    
    try:
        with open(config_path, "r", encoding="utf-8") as f:
            return yaml.safe_load(f)
    except yaml.YAMLError as e:
        logger.error(f"配置文件解析失败: {e}")
        sys.exit(1)


def validate_config(config: dict) -> None:
    """验证配置"""
    # 通用验证
    required = {
        "llm.backend": config.get("llm", {}).get("backend"),
        "stt.provider": config.get("stt", {}).get("provider"),
        "tts.voice": config.get("tts", {}).get("voice"),
    }
    
    for key, value in required.items():
        if value is None:
            logger.error(f"配置缺少必需字段: {key}")
            sys.exit(1)
    
    # 值验证
    valid_backends = {"deepseek", "llama_cpp"}
    if config["llm"]["backend"] not in valid_backends:
        logger.error(f"llm.backend 无效值: {config['llm']['backend']}，有效选项: {valid_backends}")
        sys.exit(1)
    
    valid_providers = {"azure", "google"}
    if config["stt"]["provider"] not in valid_providers:
        logger.error(f"stt.provider 无效值: {config['stt']['provider']}，有效选项: {valid_providers}")
        sys.exit(1)
    
    # 条件验证
    if config["llm"]["backend"] == "deepseek":
        if not config.get("llm", {}).get("deepseek", {}).get("api_key"):
            logger.error("llm.backend=deepseek 但缺少 llm.deepseek.api_key")
            sys.exit(1)
    
    if config["stt"]["provider"] == "azure":
        azure = config.get("stt", {}).get("azure", {})
        if not azure.get("key") or not azure.get("region"):
            logger.error("stt.provider=azure 但缺少 stt.azure.key 或 stt.azure.region")
            sys.exit(1)


def main():
    """主程序"""
    config = load_config()
    validate_config(config)
    
    # 初始化模块
    logger.info("初始化模块...")
    
    # STT (fatal if fails)
    try:
        stt = SpeechRecognizer(config["stt"])
        logger.info("✅ STT 初始化完成")
    except Exception as e:
        logger.error(f"STT 初始化失败: {e}")
        sys.exit(1)
    
    # LLM (fatal if fails)
    try:
        llm = create_llm_backend(config["llm"])
        logger.info(f"✅ LLM 初始化完成 ({config['llm']['backend']})")
    except Exception as e:
        logger.error(f"LLM 初始化失败: {e}")
        sys.exit(1)
    
    # TTS (non-fatal if fails)
    tts = None
    try:
        tts = TextToSpeech(config.get("tts", {}))
        logger.info("✅ TTS 初始化完成")
    except Exception as e:
        logger.error(f"TTS 初始化失败，将继续运行但无语音播报: {e}")
    
    # Arduino (non-fatal if fails)
    arduino_config = config.get("arduino", {})
    arduino_enabled = arduino_config.get("enabled", True)
    if not isinstance(arduino_enabled, bool):
        arduino_enabled = True
    
    arduino = None
    if arduino_enabled:
        arduino = ArduinoConnection()
        port = arduino_config.get("port", "auto")
        baud = arduino_config.get("baud", 9600)
        scan_range = arduino_config.get("scan_range", list(range(1, 11)))
        
        if not arduino.connect(port, baud, scan_range):
            logger.warning("⚠️ Arduino 连接失败，将继续运行但无表情显示")
        else:
            logger.info("✅ Arduino 初始化完成")
    else:
        logger.info("⏭️ Arduino 已禁用")
    
    # 主循环
    logger.info("⚡ iBot 启动成功，开始监听...")
    
    try:
        while True:
            try:
                # 1. 监听用户
                user_text = stt.listen()
                if not user_text:
                    continue
                
                # 2. 生成回复
                try:
                    result = llm.generate_reply(user_text)
                except Exception as e:
                    logger.error(f"LLM 运行时错误: {e}")
                    result = {"reply": "你好！", "emotion": "DEFAULT"}
                
                reply = result["reply"]
                emotion = normalize(result["emotion"])
                
                logger.info(f"🤖 iBot 回复: {reply} (情绪: {emotion})")
                
                # 3. 语音播报
                if tts:
                    try:
                        tts.speak(reply)
                    except Exception as e:
                        logger.error(f"TTS 运行时错误: {e}")
                
                # 4. 发送情绪到 Arduino
                if arduino:
                    try:
                        arduino_port = arduino_config.get("port", "auto")
                        arduino.send_emotion(emotion, port=arduino_port if arduino_port != "auto" else None, baud=baud)
                    except Exception as e:
                        logger.warning(f"Arduino 运行时错误: {e}")
                        
            except Exception as e:
                logger.error(f"主循环异常: {e}")
                continue
                
    except KeyboardInterrupt:
        logger.info("🛑 程序手动终止")
    finally:
        if arduino:
            arduino.close()
        if tts:
            tts.close()
        logger.info("👋 iBot 已退出")


if __name__ == "__main__":
    main()
```

---

## Chunk 6: Deployment Documentation

### Task 11: windows-deployment.md

**Files:**
- Create: `docs/windows-deployment.md`

- [ ] **Step 1: Create deployment guide**

```markdown
# iBot Windows 部署指南

## 1. 安装 Python

1. 下载 Python 3.10+ : https://www.python.org/downloads/
2. 安装时**务必勾选** "Add Python to PATH"
3. 验证安装:
   ```bash
   python --version
   ```

## 2. 安装依赖

```bash
pip install -r requirements.txt
```

### PyAudio 安装 (Windows 必需)

```bash
pip install pipwin
pipwin install pyaudio
```

## 3. 配置文件

```bash
copy config.example.yaml config.yaml
```

编辑 `config.yaml`，填入你的:
- DeepSeek API key (如使用 deepseek 后端)
- Azure STT key/region (如使用 azure STT)

## 4. llama.cpp server 部署 (可选，本地模型)

1. 下载预编译二进制: https://github.com/ggerganov/llama.cpp/releases
   - Windows CUDA: `llama-<version>-bin-win-cuda-x64.zip`
   - Windows CPU: `llama-<version>-bin-win-x64.zip`

2. 下载模型文件 (GGUF 格式)，如:
   - Qwen2.5-1.5B-Instruct.Q4_K_M.gguf

3. 启动 server:
   ```bash
   llama-server.exe -m <模型路径> -c 2048 --host 127.0.0.1 --port 8080
   ```

4. 在 `config.yaml` 中设置:
   ```yaml
   llm:
     backend: llama_cpp
   ```

## 5. Arduino 驱动安装

1. 确认你的 Arduino 使用的 USB 转串口芯片:
   - CH340: https://sparks.gogo.co.nz/ch340.html
   - CP2102: https://www.silabs.com/developers/usb-to-uart-bridge-vcp-drivers
   - FTDI: https://ftdichip.com/drivers/vcp-drivers/

2. 安装驱动后，打开设备管理器 → 端口 (COM 和 LPT) 查看 COM 端口号

3. 在 `config.yaml` 中设置:
   ```yaml
   arduino:
     port: "COM3"  # 替换为你的端口号
   ```

## 6. 麦克风权限

Windows 设置 → 隐私和安全性 → 麦克风 → 确保:
- "麦克风访问" 已开启
- "允许桌面应用访问麦克风" 已开启

## 7. 运行

```bash
python main.py
```

## 8. 开机自启 (可选)

1. 按 `Win + R`，输入 `shell:startup`，打开启动文件夹
2. 创建 `main.py` 的快捷方式
3. 将快捷方式复制到启动文件夹
```

---

## Verification

After all tasks are complete, run the full test suite:

```bash
cd "Y:\Document\iBot"
python -m pytest tests/ -v
```

Expected: All tests PASS

Then test the main loop manually:
1. Copy `config.example.yaml` to `config.yaml`
2. Fill in your API key
3. Run `python main.py`
4. Speak to the microphone and verify:
   - Speech is recognized
   - LLM generates a reply
   - TTS speaks the reply
   - Arduino receives emotion command (if connected)
