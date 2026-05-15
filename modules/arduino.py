"""Arduino 串口通信模块"""
import logging
import serial

logger = logging.getLogger(__name__)


class ArduinoConnection:
    """Arduino 串口连接管理器"""
    
    def __init__(self):
        self._serial = None
        self.connected = False
    
    def connect(self, port: str, baud: int = 9600, scan_range: list = None) -> bool:
        """连接到 Arduino"""
        if port == "auto":
            return self._auto_connect(baud, scan_range or list(range(1, 11)))
        else:
            return self._connect_port(port, baud)
    
    def _auto_connect(self, baud: int, scan_range: list) -> bool:
        """自动扫描可用端口"""
        for port_num in scan_range:
            if port_num >= 10:
                port_name = f"\\\\.\\COM{port_num}"
            else:
                port_name = f"COM{port_num}"
            
            if self._connect_port(port_name, baud):
                return True
        
        logger.warning("未找到可用的 Arduino 端口")
        self.connected = False
        return False
    
    def _connect_port(self, port: str, baud: int) -> bool:
        """连接指定端口"""
        try:
            self._serial = serial.Serial(port, baud, timeout=1)
            self.connected = True
            logger.info(f"📟 已连接到 Arduino: {port}")
            return True
        except Exception as e:
            logger.debug(f"端口 {port} 连接失败: {e}")
            return False
    
    def send_emotion(self, emotion: str, port: str = None, baud: int = 9600) -> None:
        """发送情绪指令"""
        if not self.connected:
            if port:
                logger.info("尝试重连 Arduino...")
                if not self._connect_port(port, baud):
                    logger.warning("Arduino 重连失败，跳过情绪指令")
                    return
            else:
                logger.warning("Arduino 未连接，跳过情绪指令")
                return
        
        try:
            self._serial.write(f"{emotion}\n".encode())
            logger.info(f"📟 发送指令: {emotion}")
        except Exception as e:
            logger.warning(f"发送失败: {e}")
            self.connected = False
    
    def close(self) -> None:
        """关闭连接"""
        if self._serial and self.connected:
            try:
                self._serial.close()
            except Exception:
                pass
            self.connected = False
            logger.info("📟 Arduino 连接已关闭")
