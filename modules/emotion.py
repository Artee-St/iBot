"""情绪常量与校验模块"""

VALID_EMOTIONS = {"HAPPY", "SAD", "TIRED", "ANGRY", "DEFAULT"}
DEFAULT_EMOTION = "DEFAULT"
DEFAULT_REPLY = "你好！"


def validate(raw_emotion: str) -> bool:
    """检查是否为合法情绪值"""
    if not isinstance(raw_emotion, str):
        return False
    return raw_emotion.strip().upper() in VALID_EMOTIONS


def normalize(raw_emotion: str) -> str:
    """将任意输入映射到合法情绪值
    
    策略: 转大写 → 精确匹配 → 失败则返回 DEFAULT
    """
    if not isinstance(raw_emotion, str):
        return DEFAULT_EMOTION
    normalized = raw_emotion.strip().upper()
    if normalized in VALID_EMOTIONS:
        return normalized
    return DEFAULT_EMOTION
