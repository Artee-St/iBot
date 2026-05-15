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
    arduino_port = arduino_config.get("port", "auto")
    arduino_baud = arduino_config.get("baud", 9600)
    
    if arduino_enabled:
        arduino = ArduinoConnection()
        scan_range = arduino_config.get("scan_range", list(range(1, 11)))
        
        if not arduino.connect(arduino_port, arduino_baud, scan_range):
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
                        send_port = arduino_port if arduino_port != "auto" else None
                        arduino.send_emotion(emotion, port=send_port, baud=arduino_baud)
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
