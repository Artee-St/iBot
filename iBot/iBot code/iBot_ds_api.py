#openai 中文 纯净版 只有第一次朗读有效
import os
import time
import serial
import speech_recognition as sr
import pyttsx3
from openai import OpenAI
import json
import re

# ----------------- 配置 -----------------
USE_ARDUINO = True
ARDUINO_PORT = "/dev/cu.usbmodem1101"
ARDUINO_BAUD = 9600

DS_API_KEY = "sk-7dfc491d567b4f37aa1b56bf9ad7eef6"
VALID_EMOTIONS = {"HAPPY", "TIRED", "ANGRY","SAD", "DEFAULT"}

# ----------------- 函数 -----------------
def listen_user(recognizer, timeout=5, phrase_time_limit=8):
    """监听用户语音并转成文字"""
    try:
        with sr.Microphone() as source:
            recognizer.adjust_for_ambient_noise(source, duration=1)
            print("🎤 请说话...")
            audio = recognizer.listen(source, timeout=timeout, phrase_time_limit=phrase_time_limit)
        text = recognizer.recognize_google(audio, language="zh-CN")  # 中文识别
        print("🔉 用户说:", text)
        return text
    except sr.WaitTimeoutError:
        print("❌ 监听超时")
        return ""
    except sr.UnknownValueError:
        print("❌ 无法识别语音")
        return ""
    except Exception as e:
        print("❌ 语音识别错误:", e)
        return ""

def clean_text(text):
    """清理文本中的 emoji、颜文字"""
    emoji_pattern = re.compile("["
                               u"\U0001F600-\U0001F64F"
                               u"\U0001F300-\U0001F5FF"
                               u"\U0001F680-\U0001F6FF"
                               u"\U0001F1E0-\U0001F1FF"
                               "]+", flags=re.UNICODE)
    return emoji_pattern.sub(r'', text)

def generate_reply(user_text):
    """调用 DeepSeek V3 SDK + Function Calling，返回字典 {"reply":"文本","emotion":"情绪"}"""
    try:
        client = OpenAI(api_key=DS_API_KEY, base_url="https://api.deepseek.com")
        response = client.chat.completions.create(
            model="deepseek-chat",
            messages=[
                {"role": "system", "content": "你是一个简短、精炼的中文助手，每次回答一句话或两句话。你的名字是iBot，是一个桌宠机器人"},
                {"role": "user", "content": user_text}
            ],
            functions=[
                {
                    "name": "set_mood_reply",
                    "description": "生成机器人回复和情绪",
                    "parameters": {
                        "type": "object",
                        "properties": {
                            "reply": {"type": "string"},
                            "emotion": {"type": "string", "enum": list(VALID_EMOTIONS)}
                        },
                        "required": ["reply","emotion"]
                    }
                }
            ],
            function_call={"name": "set_mood_reply"},
            temperature=0.7,
            max_tokens=60
        )

        message = response.choices[0].message
        if hasattr(message, "function_call") and message.function_call:
            args = message.function_call.arguments
            if isinstance(args, str):
                args = json.loads(args)
            reply_text = clean_text(args.get("reply", "你好！"))
            emotion = args.get("emotion", "DEFAULT").upper()
        else:
            reply_text = clean_text(message.content)
            emotion = "DEFAULT"

        if emotion not in VALID_EMOTIONS:
            emotion = "DEFAULT"

        return {"reply": reply_text, "emotion": emotion}

    except Exception as e:
        print("❌ API 生成失败:", e)
        return {"reply": "你好！", "emotion": "DEFAULT"}

def speak_text(tts_engine, text):
    """中文语音播报"""
    try:
        tts_engine.say(text)
        tts_engine.runAndWait()
    except Exception as e:
        print("❌ TTS 播报失败:", e)

def send_to_arduino(arduino, emotion):
    """发送情绪指令给 Arduino"""
    if not USE_ARDUINO or not arduino:
        return
    arduino.write(f"{emotion}\n".encode())
    print(f"📟 发送指令给 Arduino: {emotion}")

# ----------------- 主程序 -----------------
if __name__ == "__main__":
    recognizer = sr.Recognizer()
    tts_engine = pyttsx3.init()
    # 设置中文语音（macOS 可用“ting-ting”，Windows 可选择安装中文语音）
    voices = tts_engine.getProperty('voices')
    for v in voices:
        if any("zh" in lang for lang in v.languages):
            tts_engine.setProperty('voice', v.id)
            break

    arduino = None
    if USE_ARDUINO:
        arduino = serial.Serial(ARDUINO_PORT, ARDUINO_BAUD, timeout=1)

    print("⚡ 使用 DeepSeek V3 + Function Calling（中文）运行")

    while True:
        try:
            user_text = listen_user(recognizer)
            if not user_text:
                continue

            result = generate_reply(user_text)
            reply_text = result["reply"]
            emotion = result["emotion"]

            print(f"🤖 iBot 回复: {reply_text} （情绪: {emotion}）")
            speak_text(tts_engine, reply_text)
            send_to_arduino(arduino, emotion)

        except KeyboardInterrupt:
            print("🛑 程序手动终止")
            break
        except Exception as e:
            print("❌ 主循环错误:", e)
            time.sleep(1)
            continue
