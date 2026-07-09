import asyncio
import socket
from server.keepalive import Keepalive


async def test_sends_only_when_active():
    # Bind a receiver to act as the "ESP".
    recv = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    recv.bind(("127.0.0.1", 0))
    recv.setblocking(False)
    port = recv.getsockname()[1]

    active = {"on": True}
    ka = Keepalive(get_esp_ip=lambda: "127.0.0.1",
                   is_active=lambda: active["on"],
                   port=port, hz=200)
    ka.start()
    await asyncio.sleep(0.15)

    loop = asyncio.get_running_loop()
    # Should have received at least one keepalive while active.
    data = await asyncio.wait_for(loop.sock_recv(recv, 8), 1)
    assert data == b"k"

    # Turn inactive, drain, confirm no new packets arrive.
    active["on"] = False
    await asyncio.sleep(0.05)
    try:
        while True:
            recv.recv(8)
    except BlockingIOError:
        pass
    await asyncio.sleep(0.1)
    try:
        recv.recv(8)
        assert False, "expected no keepalive while inactive"
    except BlockingIOError:
        pass

    await ka.stop()
    recv.close()
