import logging
import socket
import struct
import time
from typing import Optional

logger = logging.getLogger(__name__)


class PosTcpClient:
    def __init__(self, host: str, port: int, timeout: Optional[float] = None, reconnect_delay: float = 1.0):
        self.host = host
        self.port = port
        self.timeout = timeout
        self.reconnect_delay = reconnect_delay
        self.sock: Optional[socket.socket] = None

    def close(self) -> None:
        if self.sock:
            try:
                self.sock.close()
            finally:
                self.sock = None

    def _connect(self) -> None:
        if self.sock:
            return
        attempt = 0
        while True:
            attempt += 1
            try:
                s = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
                if self.timeout:
                    s.settimeout(self.timeout)
                s.connect((self.host, self.port))
                self.sock = s
                logger.info("Connected to eSocket.POS at %s:%s", self.host, self.port)
                return
            except OSError as exc:
                logger.warning("Connect attempt %s failed: %s", attempt, exc)
                time.sleep(self.reconnect_delay)

    def send_xml(self, xml_payload: str) -> str:
        """
        Send a single XML payload and return the XML response.
        """
        data = xml_payload.encode("utf-8")
        frame = self._build_frame(data)
        self._connect()
        try:
            self._sendall(frame)
            response_bytes = self._recv_frame()
            return response_bytes.decode("utf-8")
        except (OSError, socket.timeout) as exc:
            logger.error("Socket error, closing connection: %s", exc)
            self.close()
            raise

    def send_xml_collect(self, xml_payload: str, stop_predicate) -> list[str]:
        """
        Send XML and collect multiple frames until stop_predicate(xml_text) is True.
        Returns list of XML strings in the order received.
        """
        data = xml_payload.encode("utf-8")
        frame = self._build_frame(data)
        self._connect()
        responses: list[str] = []
        try:
            self._sendall(frame)
            while True:
                resp_bytes = self._recv_frame()
                xml_text = resp_bytes.decode("utf-8")
                responses.append(xml_text)
                if stop_predicate(xml_text):
                    break
            return responses
        except (OSError, socket.timeout) as exc:
            logger.error("Socket error during collect, closing connection: %s", exc)
            self.close()
            raise

    def _sendall(self, data: bytes) -> None:
        assert self.sock is not None, "Socket not connected"
        self.sock.sendall(data)

    @staticmethod
    def _build_frame(payload: bytes) -> bytes:
        length = len(payload)
        if length < 0xFFFF:
            header = bytes([length // 256, length % 256])
        else:
            header = b"\xFF\xFF" + struct.pack(">I", length)
        return header + payload

    def _recv_exact(self, count: int) -> bytes:
        assert self.sock is not None, "Socket not connected"
        chunks = []
        remaining = count
        while remaining:
            chunk = self.sock.recv(remaining)
            if not chunk:
                raise ConnectionError("Socket closed while receiving")
            chunks.append(chunk)
            remaining -= len(chunk)
        return b"".join(chunks)

    def _recv_frame(self) -> bytes:
        header = self._recv_exact(2)
        if header == b"\xFF\xFF":
            length_bytes = self._recv_exact(4)
            length = struct.unpack(">I", length_bytes)[0]
        else:
            length = header[0] * 256 + header[1]
        if length <= 0:
            raise ValueError("Invalid payload length")
        return self._recv_exact(length)

