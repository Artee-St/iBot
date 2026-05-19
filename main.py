# main.py
"""iBot 主程序 — 串口驱动版本 (ESP32 hybrid architecture)"""
import os
import sys
import logging
import yaml
from pathlib import Path

from modules.emotion import normalize
from modules.stt import SpeechRecognizer
from modules.tts import TextToSpeech
from modules.llm import create_llm_backend
from modules.serial_protocol import SerialProtocol, CMD, EMOTION_ENUM

# 配置日志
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
    required = {
        "llm.backend": config.get("llm", {}).get("backend"),
        "stt.provider": config.get("stt", {}).get("provider"),
        "tts.voice": config.get("tts", {}).get("voice"),
        "serial.port": config.get("serial", {}).get("port"),
    }
    for key, value in required.items():
        if value is None:
            logger.error(f"配置缺少必需字段: {key}")
            sys.exit(1)

    valid_backends = {"deepseek", "llama_cpp"}
    if config["llm"]["backend"] not in valid_backends:
        logger.error(f"llm.backend 无效: {config['llm']['backend']}，有效: {valid_backends}")
        sys.exit(1)

    valid_providers = {"azure", "google"}
    if config["stt"]["provider"] not in valid_providers:
        logger.error(f"stt.provider 无效: {config['stt']['provider']}，有效: {valid_providers}")
        sys.exit(1)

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
    """主程序 — 串口驱动循环"""
    config = load_config()
    validate_config(config)

    # 初始化模块
    logger.info("初始化模块...")

    # STT
    try:
        stt = SpeechRecognizer(config["stt"])
        logger.info("✅ STT 初始化完成")
    except Exception as e:
        logger.error(f"STT 初始化失败: {e}")
        sys.exit(1)

    # LLM
    try:
        llm = create_llm_backend(config["llm"])
        logger.info(f"✅ LLM 初始化完成 ({config['llm']['backend']})")
    except Exception as e:
        logger.error(f"LLM 初始化失败: {e}")
        sys.exit(1)

    # TTS (non-fatal)
    tts = None
    try:
        tts = TextToSpeech(config.get("tts", {}))
        logger.info("✅ TTS 初始化完成")
    except Exception as e:
        logger.error(f"TTS 初始化失败，将继续运行但无语音播报: {e}")

    # Serial (non-fatal — allows retry)
    serial_config = config.get("serial", {})
    proto = SerialProtocol(
        port=serial_config.get("port", "auto"),
        baud=serial_config.get("baud", 921600)
    )

    if not proto.connect():
        logger.warning("⚠️ ESP32 连接失败，将继续重试...")
    else:
        logger.info("✅ Serial 初始化完成")

    # 主循环
    logger.info("⚡ iBot 启动成功，等待 ESP32 音频数据...")
    audio_buffer = bytearray()

    try:
        while True:
            frame = proto.read_frame(timeout=0.1)
            if frame is None:
                # Try reconnect if needed
                if not proto.connected:
                    proto.connect()
                continue

            if frame.cmd == CMD.AUDIO_CHUNK:
                audio_buffer.extend(frame.payload)

            elif frame.cmd == CMD.AUDIO_DONE:
                if len(audio_buffer) == 0:
                    continue
                pcm = bytes(audio_buffer)
                audio_buffer.clear()
                logger.info(f"收到音频: {len(pcm)} bytes")

                text = stt.recognize_from_pcm(pcm)
                if not text:
                    proto.send_emotion(EMOTION_ENUM["DEFAULT"])
                    continue

                logger.info(f"🔉 用户说: {text}")

                try:
                    result = llm.generate_reply(text)
                except Exception as e:
                    logger.error(f"LLM error: {e}")
                    result = {"reply": "你好！", "emotion": "DEFAULT"}

                reply = result["reply"]
                emotion = normalize(result["emotion"])
                logger.info(f"🤖 iBot: {reply} ({emotion})")

                # Send emotion to ESP32
                emotion_val = EMOTION_ENUM.get(emotion, EMOTION_ENUM["DEFAULT"])
                proto.send_emotion(emotion_val)

                # Synthesize and send TTS audio
                if tts:
                    try:
                        tts_pcm = tts.synthesize_to_pcm(reply)
                        if tts_pcm:
                            proto.send_tts_audio(tts_pcm, chunk_size=512)
                    except Exception as e:
                        logger.error(f"TTS error: {e}")
                        proto.send_tts_done()
                else:
                    proto.send_tts_done()

            elif frame.cmd == CMD.HEARTBEAT:
                proto.send_heartbeat_ack(frame.seq)

    except KeyboardInterrupt:
        logger.info("🛑 程序手动终止")
    finally:
        proto.close()
        if tts:
            tts.close()
        logger.info("👋 iBot 已退出")


if __name__ == "__main__":
    main()
