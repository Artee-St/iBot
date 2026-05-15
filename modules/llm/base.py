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
