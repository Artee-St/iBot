"""语音合成模块 - 使用 edge-tts + pyaudio 播放"""
import asyncio
import logging
import edge_tts
import pyaudio

logger = logging.getLogger(__name__)


class TextToSpeech:
    """语音合成器"""

    def __init__(self, config: dict):
        self._voice = config.get("voice", "zh-CN-XiaoxiaoNeural")
        self._rate = config.get("rate", "+0%")
        self._audio = pyaudio.PyAudio()

    def speak(self, text: str) -> None:
        """播报文本"""
        if not text:
            return

        try:
            asyncio.run(self._speak_async(text))
        except Exception as e:
            logger.error(f"TTS 播报失败: {e}")

    async def _speak_async(self, text: str) -> None:
        """异步播报并播放音频"""
        communicate = edge_tts.Communicate(text, voice=self._voice, rate=self._rate)

        stream = self._audio.open(
            format=pyaudio.paInt16,
            channels=1,
            rate=24000,
            output=True
        )

        try:
            async for chunk in communicate.stream():
                if chunk["type"] == "audio":
                    stream.write(chunk["data"])
        finally:
            stream.stop_stream()
            stream.close()

    def synthesize_to_pcm(self, text: str, sample_rate: int = 16000) -> bytes:
        """Synthesize text to 16kHz mono S16_LE PCM bytes.

        Uses edge-tts -> MP3 -> pydub decode -> resample to target rate.
        Returns empty bytes on failure.
        """
        if not text:
            return b''

        try:
            from pydub import AudioSegment
            import io

            mp3_buffer = io.BytesIO()
            async def _collect():
                communicate = edge_tts.Communicate(
                    text, voice=self._voice, rate=self._rate
                )
                async for chunk in communicate.stream():
                    if chunk["type"] == "audio":
                        mp3_buffer.write(chunk["data"])

            asyncio.run(_collect())

            mp3_buffer.seek(0)
            if mp3_buffer.getbuffer().nbytes == 0:
                logger.error("TTS returned no audio data")
                return b''

            audio = AudioSegment.from_mp3(mp3_buffer)
            audio = audio.set_frame_rate(sample_rate)
            audio = audio.set_channels(1)
            audio = audio.set_sample_width(2)
            return audio.raw_data

        except Exception as e:
            logger.error(f"TTS PCM synthesis failed: {e}")
            return b''

    def close(self):
        """释放音频设备"""
        if self._audio:
            self._audio.terminate()
