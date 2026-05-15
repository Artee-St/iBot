# iBot 模块化重构设计

**日期**: 2026-05-15
**状态**: 待审核

## 目标

将 iBot 从单文件脚本重构为模块化架构，支持 DeepSeek API 和 llama.cpp server 两种 LLM 后端可切换，语音识别支持 Azure/Google，TTS 使用 edge-tts，并提供 Windows 部署指导。

## 架构

```
iBot/
├── config.yaml              # 配置中心 (用户从 config.example.yaml 复制)
├── config.example.yaml      # 配置模板 (含占位符，提交到 git)
├── main.py                  # 主循环入口
├── requirements.txt         # Python 依赖
├── modules/
│   ├── __init__.py
│   ├── stt.py               # 语音识别 (Azure/Google)
│   ├── tts.py               # 语音合成 (edge-tts)
│   ├── llm/
│   │   ├── __init__.py      # LLM 后端工厂
│   │   ├── base.py          # 抽象接口定义
│   │   ├── deepseek.py      # DeepSeek API 实现
│   │   └── llama_cpp.py     # llama.cpp server 实现
│   ├── arduino.py           # 串口通信
│   └── emotion.py           # 情绪常量与校验
└── docs/
    └── windows-deployment.md  # Windows 部署指南
```

## 模块设计

### emotion.py
- 集中管理情绪枚举: `HAPPY`, `SAD`, `TIRED`, `ANGRY`, `DEFAULT`
- 定义默认回复常量: `DEFAULT_REPLY = "你好！"`
- 提供 `normalize(raw_emotion) -> str` 函数，将任意输入映射到合法值
  - 策略: 转大写 → 精确匹配 → 失败则返回 `DEFAULT`
  - 示例: `"happy"` → `"HAPPY"`, `"sad"` → `"SAD"`, `"unknown"` → `"DEFAULT"`
- 替代原代码中散落的硬编码字典

### stt.py
- `SpeechRecognizer` 类，根据 config 选择 Azure 或 Google
- Azure: 使用 `azure-cognitiveservices-speech` SDK
  - 初始化: 使用 `SpeechConfig(key, region)` 创建 `SpeechRecognizer`
  - 语言: 从 config 的 `stt.azure.language` 读取 (默认 `zh-CN`)
- Google: 使用 `speech_recognition` 库 (免费)
  - 初始化: 创建 `sr.Recognizer()` 实例
  - 语言: 从 config 的 `stt.google.language` 读取 (默认 `zh-CN`)
- 接口: `listen(timeout) -> str`
  - 使用系统默认麦克风 (可通过 `device_index` 指定)
  - 调用 `recognizer.listen(source, timeout=timeout)`
  - Azure: 使用 `recognize_once_async()` 获取结果
  - Google: 使用 `recognizer.recognize_google(audio, language=language)`
- 无语音/超时: 返回空字符串 `""`
- 初始化失败: 打印 ERROR 日志并退出程序 (STT 为必需组件，无法降级)
  - Azure: 缺少 key/region → 退出
  - Google: 无额外依赖，几乎不会失败

### llm/base.py
- 从 `emotion` 模块导入 `DEFAULT_REPLY` (emotion.py 不依赖 llm，无循环依赖风险)
- 定义默认回复常量: `DEFAULT_RESULT = {"reply": DEFAULT_REPLY, "emotion": "DEFAULT"}`
- 抽象基类 `LLMBackend`，定义接口:
  ```python
  class LLMBackend(ABC):
      @abstractmethod
      def generate_reply(self, user_text: str) -> dict:
          """返回 {"reply": str, "emotion": str}，异常时返回 DEFAULT_RESULT"""
  ```
- 无状态设计: 每次调用独立，不维护对话历史 (适合桌宠场景)

### llm/__init__.py (工厂)
- `create_llm_backend(config) -> LLMBackend`
- 根据 `config["llm"]["backend"]` 动态导入对应实现:
  - `"deepseek"` → 导入 `deepseek.DeepSeekBackend(config["llm"]["deepseek"])`
  - `"llama_cpp"` → 导入 `llama_cpp.LlamaCppBackend(config["llm"]["llama_cpp"])`
- 未知后端: 抛出 `ValueError(f"Unknown LLM backend: {backend}. Valid options: deepseek, llama_cpp")`

### llm/deepseek.py
- 继承 `LLMBackend`
- 使用 OpenAI 兼容 SDK 调用 DeepSeek API
- Function Calling 定义:
  ```python
  {
    "name": "set_mood_reply",
    "parameters": {
      "type": "object",
      "properties": {
        "reply": {"type": "string"},
        "emotion": {"type": "string", "enum": ["HAPPY", "SAD", "TIRED", "ANGRY", "DEFAULT"]}
      },
      "required": ["reply", "emotion"]
    }
  }
  ```
- 系统提示词: 从 config 读取 (默认 "你是一个简短、精炼的中文助手，每次回答一句话或两句话。你的名字是iBot，是一个桌宠机器人")
- 异常处理: 捕获 `openai.OpenAIError` 及网络异常，返回 `DEFAULT_RESULT`
  - 若模型返回部分/ malformed tool call → 回退到 `message.content` 作为 reply，情绪设为 `DEFAULT` (纯文本无法提取情绪)
- 注: 使用 Function Calling 是因为 DeepSeek API 原生支持，输出结构最稳定

### llm/llama_cpp.py
- 继承 `LLMBackend`
- 导入 `requests` 库
- 通过 HTTP 调用 llama.cpp server 的 `/v1/chat/completions` 端点
- 使用 OpenAI 兼容格式构造请求，`model` 字段从 config 的 `llm.llama_cpp.model` 读取
- HTTP 超时: 默认 30 秒 (从 config 的 `llm.llama_cpp.timeout` 读取)
- 请求头: `Content-Type: application/json`
- Prompt 模板:
  ```
  你是桌宠 iBot。用户说一句话后：
  1. 给出友好的回答 reply
  2. 判断你的情绪 emotion（HAPPY, SAD, TIRED, ANGRY, DEFAULT）
  
  严格只输出 JSON，不要任何文字解释：
  {"reply": "这里是回答", "emotion": "这里是情绪"}
  
  用户说: "{user_text}"
  ```
- 解析: 正则提取 `{...}` → `json.loads()` → 失败则返回 `DEFAULT_RESULT`
  - 若正则未找到 `{...}`: 整个响应作为 reply，情绪设为 `DEFAULT`
- 异常处理: 捕获 `requests.RequestException` 及 JSON 解析错误，返回 `DEFAULT_RESULT`
- 注: 使用 prompt engineering 而非 function calling，因为 llama.cpp server 的 function calling 支持不稳定

### arduino.py
- `ArduinoConnection` 类
- 自动检测: 扫描范围由 config 的 `arduino.scan_range` 定义 (整数列表)，模块内部转换为 COM 端口字符串
  - COM1-COM9: 使用 `"COM{n}"` 格式
  - COM10+: 使用 `"\\\\.\\COM{n}"` 格式 (Windows pyserial 要求)
- `connect(port, baud)` 行为:
  - 若 `port == "auto"`: 触发自动检测扫描，找到第一个可用端口后连接
    - 若扫描完所有端口均不可用: 打印 WARNING 日志，`connected=False`，继续运行 (non-fatal)
  - 若 `port` 为具体端口 (如 `"COM3"`): 直接连接该端口，不扫描
- 串口协议: 发送 `f"{emotion}\n".encode()` (UTF-8 编码，换行符结尾)
- 接口: `connect(port, baud)`, `send_emotion(emotion)`, `close()`
- 断开: 打印 WARNING 日志，`connected` 标记为 False
- 重连: 每次 `send_emotion` 调用时，若未连接则尝试重连一次；重连失败则丢弃本次情绪指令

### main.py
- 加载 config.yaml: 相对于脚本所在目录解析路径
  - 文件不存在: 打印 ERROR 并退出
  - YAML 解析失败 (`yaml.YAMLError`): 打印 ERROR (含具体错误信息) 并退出
- 配置验证:
  - 通用: `llm.backend`, `stt.provider`, `tts.voice`
    - 键缺失: 打印 ERROR 并退出，提示缺少的配置项
    - 无效值: 打印 ERROR 并退出，列出有效选项 (如 `llm.backend` 有效值为 `deepseek`, `llama_cpp`)
  - 条件验证: 若 `llm.backend == "deepseek"` 则验证 `llm.deepseek.api_key`；若 `stt.provider == "azure"` 则验证 `stt.azure.key` 和 `stt.azure.region`
  - `arduino.enabled`: 必须为布尔值，否则使用默认值 `true`
- 初始化各模块:
  - STT: 初始化失败 → 退出程序 (fatal)
  - LLM: 初始化失败 → 退出程序 (fatal)
  - TTS: 初始化失败 → 打印 ERROR，继续运行 (non-fatal，仅无语音播报)
  - Arduino: 若 `arduino.enabled == false` → 跳过初始化；初始化失败 → 打印 WARNING，继续运行 (non-fatal，仅无表情显示)
- 主循环: listen → 若为空则跳过本轮 → generate → normalize 情绪 → speak → send_emotion
  - STT 运行时错误: 跳过本轮，继续下一轮
  - LLM 运行时错误: 使用 `DEFAULT_RESULT`
  - TTS 运行时错误: 打印 ERROR，继续
  - Arduino 运行时错误: 打印 WARNING，继续
- 情绪归一化: `main.py` 调用 `emotion.normalize()` 后再传给 Arduino
- Graceful shutdown: Ctrl+C 时关闭 Arduino 连接，打印退出信息

### tts.py
- `TextToSpeech` 类，使用 `edge-tts` 库
- 初始化: 从 config 读取 `voice` 和 `rate`
- 接口: `speak(text) -> None`，若 text 为 None 或空则直接返回
- edge-tts 调用方式:
  ```python
  communicate = edge_tts.Communicate(text, voice=voice, rate=rate)
  async for chunk in communicate.stream():
      if chunk["type"] == "audio":
          # 播放音频块
  ```
- edge-tts 为异步库，`speak()` 内部使用 `asyncio.run()` 同步包装
  - 单线程调用，不并发，不存在事件循环冲突
  - 已知限制: 若未来主循环迁移到 async，需重构为 `await speak_async()`
- 异常处理: 捕获 `Exception` (宽泛捕获，覆盖网络/DNS/HTTP 及其他未知错误)，打印 ERROR 日志，不阻塞主循环

## 配置 (config.yaml)

```yaml
llm:
  backend: deepseek  # deepseek | llama_cpp
  deepseek:
    api_key: "sk-xxx"
    base_url: "https://api.deepseek.com"
    model: "deepseek-chat"
    system_prompt: "你是一个简短、精炼的中文助手，每次回答一句话或两句话。你的名字是iBot，是一个桌宠机器人"
  llama_cpp:
    base_url: "http://localhost:8080"
    model: "default"
    timeout: 30  # HTTP 请求超时 (秒)

stt:
  provider: google  # azure | google
  timeout: 5  # 监听超时 (秒)
  device_index: null  # null 表示使用默认麦克风设备
  azure:
    key: "xxx"
    region: "eastasia"
    language: "zh-CN"
  google:
    language: "zh-CN"  # Google STT 也支持配置语言

tts:
  voice: "zh-CN-XiaoxiaoNeural"
  rate: "+50%"  # edge-tts 语速，格式为 +/- 百分比

arduino:
  enabled: true
  port: "auto"  # 自动检测或指定 COM 端口 (如 "COM3")
  baud: 9600
  scan_range: [1, 2, 3, 4, 5, 6, 7, 8, 9, 10]  # 自动检测时扫描的 COM 端口号范围 (整数)
```

## 依赖 (requirements.txt)

```
openai>=1.0.0
speechrecognition>=3.10.0
azure-cognitiveservices-speech>=1.30.0
edge-tts>=6.1.0
pyyaml>=6.0
pyserial>=3.5
requests>=2.31.0
```

注: `speechrecognition` 依赖系统级音频库 (PyAudio/portaudio)。Windows 上需在 `pip install -r requirements.txt` 后手动安装: `pip install pipwin; pipwin install pyaudio`。

## 日志策略

- 使用 Python 标准 `logging` 模块
- 日志级别: INFO (默认)，可通过环境变量 `IBOT_LOG_LEVEL` 设为 DEBUG
- 输出: stdout
- 格式: `[%(levelname)s] %(message)s`
- 各模块通过 `logging.getLogger(__name__)` 获取 logger

## Windows 部署要点

`docs/windows-deployment.md` 将包含以下内容:

1. **Python 3.10+ 安装**: 下载链接、安装时勾选 "Add to PATH"
2. **依赖安装**: 
   - `pip install -r requirements.txt`
   - PyAudio 安装: `pip install pipwin; pipwin install pyaudio`
3. **llama.cpp server 部署** (如选用本地模型):
   - 下载预编译二进制 (Windows CUDA/CPU 版本)
   - 下载模型文件 (如 Qwen2.5-1.5B-Instruct.Q4_K_M.gguf)
   - 启动命令: `llama-server -m <model> -c 2048 --host 127.0.0.1 --port 8080`
4. **Arduino 驱动安装**: CH340/CP2102 驱动下载与安装
5. **串口配置**: 设备管理器查看 COM 端口号，更新 config.yaml
6. **麦克风权限**: Windows 设置 → 隐私 → 麦克风 → 允许应用访问
7. **config.yaml 配置**: 复制 `config.example.yaml` 为 `config.yaml`，填入 API key (config.example.yaml 为配置模板，含占位符，提交到 git)
8. **运行**: `python main.py`
9. **开机自启** (可选): 创建快捷方式放入启动文件夹
