# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

## Project overview

iBot is a desktop pet robot that listens to voice input, generates AI responses with emotion classification, speaks responses via TTS, and drives an Arduino-powered OLED display with animated eyes (`FluxGarage_RoboEyes` library).

## Commands

```bash
# Install dependencies (Windows)
pip install -r requirements.txt
pip install pipwin && pipwin install pyaudio

# Copy and edit config before running
cp config.example.yaml config.yaml

# Run
python main.py

# Run tests
pytest

# Run a single test file
pytest tests/test_emotion.py

# Set log level
$env:IBOT_LOG_LEVEL = "DEBUG"; python main.py
```

## Architecture

The main loop in `main.py` follows a pipeline: **STT → LLM → emotion normalize → TTS → Arduino**. Each stage is an independent module with graceful degradation (TTS and Arduino are non-fatal if they fail).

```
main.py          — Entry point: YAML config loading, validation, pipeline loop
modules/
  stt.py         — SpeechRecognizer: Google Speech Recognition or Azure Cognitive Services
  llm/           — LLM backend factory + two implementations
    base.py      — Abstract LLMBackend with generate_reply(user_text) -> dict
    deepseek.py  — DeepSeek API via OpenAI SDK, uses Function Calling for structured {reply, emotion} output
    llama_cpp.py — llama.cpp server via HTTP /v1/chat/completions, regex-extracts JSON from completion
  emotion.py     — VALID_EMOTIONS = {HAPPY, SAD, TIRED, ANGRY, DEFAULT}, normalize(), validate()
  tts.py         — TextToSpeech: edge-tts streaming to pyaudio (async, 24kHz mono int16)
  arduino.py     — ArduinoConnection: serial port auto-detect (COM1-COM10 scan) with reconnect on send failure
tests/           — pytest with unittest.mock for hardware mocking (serial.Serial, pyaudio)
iBot code/       — Legacy monolithic scripts (iBot_gpt.py, iBot_ds_api.py, iBot_ds_locally.py)
docs/            — Windows deployment guide
```

## Key design points

- **Config-driven**: `config.yaml` selects STT provider, LLM backend, TTS voice, and Arduino settings. `config.example.yaml` is the template (tracked in git); `config.yaml` is gitignored.
- **LLM factory**: `modules/llm/__init__.py` exports `create_llm_backend(config)` which dispatches to `DeepSeekBackend` or `LlamaCppBackend` based on `llm.backend` config key.
- **Emotion normalization**: All LLM outputs pass through `emotion.normalize()` which uppercases and falls back to `"DEFAULT"` for unknown values. Arduino receives these 5 enum values directly (the `.ino` firmware maps them to `RoboEyes` moods).
- **Hardware is mocked in tests**: Tests patch `serial.Serial`, `pyaudio.PyAudio`, etc. No real hardware connection needed for test runs.
- **No conversation history**: LLM backends are stateless — each `generate_reply()` call is independent.
- **Legacy code**: The `iBot code/` directory contains the original monolithic scripts (pre-modularization). The modular `main.py` + `modules/` is the current architecture.
