import speech_recognition as sr
import pyttsx3
import serial
import json
import time
import re
from transformers import AutoModelForCausalLM, AutoTokenizer
import torch

# ----------------- 配置 -----------------
MODEL_PATH = "DeepSeek-1.3B"
DEVICE = "mps"  # 如果跑不动可以改成 "cpu"

recognizer = sr.Recognizer()
tts_engine = pyttsx3.init()
arduino = serial.Serial("/dev/cu.usbmodem2401", 9600, timeout=1)

emotion_to_command = {
    "开心": "HAPPY",
    "悲伤": "SAD",
    "疲惫": "TIRED",
    "愤怒": "ANGRY",
    "没有以上情绪": "DEFAULT"
}

# ----------------- 加载模型 -----------------
print("⚡ 正在加载 DeepSeek 1.3B 模型...")
tokenizer = AutoTokenizer.from_pretrained(MODEL_PATH)
model = AutoModelForCausalLM.from_pretrained(MODEL_PATH)
model.to(DEVICE)
print("✅ 模型加载完成")

# ----------------- 函数 -----------------
def listen_user(timeout=5, phrase_time_limit=8):
    try:
        with sr.Microphone() as source:
            recognizer.adjust_for_ambient_noise(source, duration=1)
            print("🎤 请说话...")
            audio = recognizer.listen(source, timeout=timeout, phrase_time_limit=phrase_time_limit)
        text = recognizer.recognize_google(audio, language="zh-CN")  # 改中文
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

def query_local_model(prompt, max_new_tokens=100):
    try:
        inputs = tokenizer(prompt, return_tensors="pt").to(DEVICE)
        outputs = model.generate(**inputs, max_new_tokens=max_new_tokens, do_sample=False)
        text_output = tokenizer.decode(outputs[0], skip_special_tokens=True)
        return text_output
    except Exception as e:
        print("❌ 本地模型调用失败:", e)
        return '{"reply": "Hi!", "emotion": "没有以上情绪"}'

def parse_gpt_output(bot_output):
    try:
        # 用正则提取 { ... } 内容
        match = re.search(r"\{.*\}", bot_output, re.S)
        if match:
            json_str = match.group(0)
            result = json.loads(json_str)
            reply = result.get("reply", "")
            emotion = result.get("emotion", "没有以上情绪")
            return reply, emotion
        else:
            print("⚠️ 未检测到 JSON，使用默认")
            return bot_output, "没有以上情绪"
    except Exception as e:
        print("❌ JSON解析失败:", e)
        return bot_output, "没有以上情绪"

def speak_text(text):
    try:
        tts_engine.say(text)
        tts_engine.runAndWait()
    except Exception as e:
        print("❌ TTS 播报失败:", e)

def send_to_arduino(emotion):
    command = emotion_to_command.get(emotion, "DEFAULT")
    arduino.write(f"{command}\n".encode())
    print(f"📟 发送指令给 Arduino: {command}")

def build_prompt(user_text):
    return f"""
你是桌宠 iBot。用户说一句话后：
1. 给出友好的回答 reply
2. 判断你的情绪 emotion（开心、悲伤、疲惫、愤怒、没有以上情绪）

严格只输出 JSON，不要任何文字解释：
{{"reply": "这里是回答", "emotion": "这里是情绪"}}

用户说: "{user_text}"
"""

# ----------------- 主循环 -----------------
while True:
    try:
        user_text = listen_user()
        if not user_text:
            continue

        prompt = build_prompt(user_text)
        bot_output = query_local_model(prompt)
        bot_reply, bot_emotion = parse_gpt_output(bot_output)

        print(f"🤖 iBot 回复: {bot_reply} | 情绪: {bot_emotion}")

        speak_text(bot_reply)
        send_to_arduino(bot_emotion)

    except KeyboardInterrupt:
        print("🛑 程序手动终止")
        break
    except Exception as e:
        print("❌ 主循环错误:", e)
        time.sleep(1)
        continue
