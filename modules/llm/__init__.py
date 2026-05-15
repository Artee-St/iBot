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
