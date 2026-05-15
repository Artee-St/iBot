import pytest
from unittest.mock import Mock, patch
from modules.arduino import ArduinoConnection

class TestArduinoConnection:
    @patch("modules.arduino.serial.Serial")
    def test_connect_explicit_port(self, mock_serial):
        conn = ArduinoConnection()
        conn.connect("COM3", 9600)
        
        mock_serial.assert_called_once_with("COM3", 9600, timeout=1)
        assert conn.connected is True

    @patch("modules.arduino.serial.Serial")
    def test_connect_auto_finds_port(self, mock_serial):
        mock_serial.side_effect = [Exception("fail"), Mock()]
        
        conn = ArduinoConnection()
        conn.connect("auto", 9600, scan_range=[1, 2])
        
        assert conn.connected is True

    @patch("modules.arduino.serial.Serial")
    def test_connect_auto_no_port_found(self, mock_serial):
        mock_serial.side_effect = Exception("fail")
        
        conn = ArduinoConnection()
        conn.connect("auto", 9600, scan_range=[1])
        
        assert conn.connected is False

    @patch("modules.arduino.serial.Serial")
    def test_send_emotion(self, mock_serial):
        mock_instance = Mock()
        mock_serial.return_value = mock_instance
        
        conn = ArduinoConnection()
        conn.connect("COM3", 9600)
        conn.send_emotion("HAPPY")
        
        mock_instance.write.assert_called_once_with(b"HAPPY\n")

    def test_send_emotion_not_connected(self):
        conn = ArduinoConnection()
        conn.connected = False
        conn.send_emotion("HAPPY")
