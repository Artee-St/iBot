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
