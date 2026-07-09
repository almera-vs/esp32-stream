import asyncio
import socket
from typing import Callable, Optional


class Keepalive:
    """Sends b"k" to esp_ip:port at `hz` while is_active() is True and the ESP
    IP is known. The browser viewing CSI keeps a client connected, which makes
    is_active() true; nothing is sent when nobody is watching CSI."""

    def __init__(self, get_esp_ip: Callable[[], Optional[str]],
                 is_active: Callable[[], bool], port: int = 5008, hz: int = 50):
        self._get_esp_ip = get_esp_ip
        self._is_active = is_active
        self._port = port
        self._period = 1.0 / hz
        self._sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        self._task = None

    async def _run(self) -> None:
        while True:
            ip = self._get_esp_ip()
            if ip and self._is_active():
                try:
                    self._sock.sendto(b"k", (ip, self._port))
                except OSError:
                    pass
            await asyncio.sleep(self._period)

    def start(self) -> None:
        self._task = asyncio.create_task(self._run())

    async def stop(self) -> None:
        if self._task:
            self._task.cancel()
            try:
                await self._task
            except asyncio.CancelledError:
                pass
            self._task = None
