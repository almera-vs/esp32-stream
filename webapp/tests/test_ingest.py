import asyncio
import socket
from server.ingest import start_udp


async def test_start_udp_receives_packets():
    got = []
    loop = asyncio.get_running_loop()
    transport = await start_udp(loop, "127.0.0.1", 0,
                                lambda data, addr: got.append((data, addr)))
    port = transport.get_extra_info("sockname")[1]

    s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    s.sendto(b"ping", ("127.0.0.1", port))
    await asyncio.sleep(0.1)
    s.close()
    transport.close()

    assert len(got) == 1
    assert got[0][0] == b"ping"
    assert got[0][1][0] == "127.0.0.1"
