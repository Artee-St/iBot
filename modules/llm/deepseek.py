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
