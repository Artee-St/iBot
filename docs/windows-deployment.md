# iBot Windows 部署指南

## 1. 安装 Python

1. 下载 Python 3.10+ : https://www.python.org/downloads/
2. 安装时**务必勾选** "Add Python to PATH"
3. 验证安装:
   ```bash
   python --version
   ```

## 2. 安装依赖

```bash
pip install -r requirements.txt
```

### PyAudio 安装 (Windows 必需)

```bash
pip install pipwin
pipwin install pyaudio
```

## 3. 配置文件

```bash
copy config.example.yaml config.yaml
```

编辑 `config.yaml`，填入你的:
- DeepSeek API key (如使用 deepseek 后端)
- Azure STT key/region (如使用 azure STT)

## 4. llama.cpp server 部署 (可选，本地模型)

1. 下载预编译二进制: https://github.com/ggerganov/llama.cpp/releases
   - Windows CUDA: `llama-<version>-bin-win-cuda-x64.zip`
   - Windows CPU: `llama-<version>-bin-win-x64.zip`

2. 下载模型文件 (GGUF 格式)，如:
   - Qwen2.5-1.5B-Instruct.Q4_K_M.gguf

3. 启动 server:
   ```bash
   llama-server.exe -m <模型路径> -c 2048 --host 127.0.0.1 --port 8080
   ```

4. 在 `config.yaml` 中设置:
   ```yaml
   llm:
     backend: llama_cpp
   ```

## 5. Arduino 驱动安装

1. 确认你的 Arduino 使用的 USB 转串口芯片:
   - CH340: https://sparks.gogo.co.nz/ch340.html
   - CP2102: https://www.silabs.com/developers/usb-to-uart-bridge-vcp-drivers
   - FTDI: https://ftdichip.com/drivers/vcp-drivers/

2. 安装驱动后，打开设备管理器 → 端口 (COM 和 LPT) 查看 COM 端口号

3. 在 `config.yaml` 中设置:
   ```yaml
   arduino:
     port: "COM3"  # 替换为你的端口号
   ```

## 6. 麦克风权限

Windows 设置 → 隐私和安全性 → 麦克风 → 确保:
- "麦克风访问" 已开启
- "允许桌面应用访问麦克风" 已开启

## 7. 运行

```bash
python main.py
```

## 8. 开机自启 (可选)

1. 按 `Win + R`，输入 `shell:startup`，打开启动文件夹
2. 创建 `main.py` 的快捷方式
3. 将快捷方式复制到启动文件夹
