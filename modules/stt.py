"""语音识别模块 - 支持 Azure 和 Google"""
import logging
import speech_recognition as sr

logger = logging.getLogger(__name__)

# Azure SDK imports (optional, only needed if provider is azure)
try:
    from azure.cognitiveservices.speech import SpeechConfig, SpeechRecognizer as AzureRecognizer
    AZURE_AVAILABLE = True
except ImportError:
    AZURE_AVAILABLE = False


class SpeechRecognizer:
    """语音识别器"""
    
    def __init__(self, config: dict):
        self._provider = config.get("provider", "google")
        self._timeout = config.get("timeout", 5)
        self._device_index = config.get("device_index")
        
        self._recognizer = sr.Recognizer()
        
        if self._provider == "azure":
            self._init_azure(config.get("azure", {}))
        else:
            self._init_google(config.get("google", {}))
    
    def _init_azure(self, azure_config: dict):
        """初始化 Azure STT"""
        if not AZURE_AVAILABLE:
            raise ImportError("Azure STT requires 'azure-cognitiveservices-speech' package")
        
        key = azure_config.get("key")
        region = azure_config.get("region")
        language = azure_config.get("language", "zh-CN")
        
        if not key or not region:
            raise ValueError("Azure STT requires 'key' and 'region' in config")
        
        self._azure_key = key
        self._azure_region = region
        self._azure_language = language
        
        speech_config = SpeechConfig(subscription=key, region=region)
        speech_config.speech_recognition_language = language
        self._azure_recognizer = AzureRecognizer(speech_config=speech_config)
    
    def _init_google(self, google_config: dict):
        """初始化 Google STT"""
        self._language = google_config.get("language", "zh-CN")
    
    def listen(self, timeout: int = None) -> str:
        """监听用户语音并返回文本"""
        if timeout is None:
            timeout = self._timeout
        
        try:
            with sr.Microphone(device_index=self._device_index) as source:
                self._recognizer.adjust_for_ambient_noise(source, duration=1)
                logger.info("🎤 请说话...")
                audio = self._recognizer.listen(source, timeout=timeout)
            
            if self._provider == "azure":
                return self._recognize_azure(audio)
            else:
                return self._recognize_google(audio)
                
        except sr.WaitTimeoutError:
            logger.info("❌ 监听超时")
            return ""
        except sr.UnknownValueError:
            logger.info("❌ 无法识别语音")
            return ""
        except Exception as e:
            logger.error(f"语音识别错误: {e}")
            return ""
    
    def _recognize_azure(self, audio) -> str:
        """Azure 识别"""
        return self._recognizer.recognize_azure(audio, key=self._azure_key, location=self._azure_region)
    
    def _recognize_google(self, audio) -> str:
        """Google 识别"""
        return self._recognizer.recognize_google(audio, language=self._language)

    def recognize_from_pcm(self, pcm_bytes: bytes, sample_rate: int = 16000,
                           sample_width: int = 2) -> str:
        """Convert raw PCM to AudioData, then run STT."""
        try:
            audio_data = sr.AudioData(pcm_bytes, sample_rate, sample_width)
            if self._provider == "azure":
                return self._recognize_azure(audio_data)
            else:
                return self._recognize_google(audio_data)
        except Exception as e:
            logger.error(f"PCM recognition error: {e}")
            return ""
