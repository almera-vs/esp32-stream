import asyncio
from typing import Callable, Tuple


class _UDPProtocol(asyncio.DatagramProtocol):
    def __init__(self, on_packet: Callable[[bytes, Tuple], None]):
        self._on_packet = on_packet

    def datagram_received(self, data: bytes, addr: Tuple) -> None:
        self._on_packet(data, addr)


async def start_udp(loop, host: str, port: int,
                    on_packet: Callable[[bytes, Tuple], None]):
    """Bind a UDP datagram endpoint; call on_packet(data, addr) per datagram.
    Returns the transport (call .close() to stop; .get_extra_info('sockname')
    gives the bound (host, port))."""
    transport, _ = await loop.create_datagram_endpoint(
        lambda: _UDPProtocol(on_packet), local_addr=(host, port))
    return transport
