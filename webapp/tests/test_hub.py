import asyncio
from server.hub import Hub


async def test_publish_reaches_subscriber():
    hub = Hub()
    q = hub.subscribe()
    hub.publish(b"hello")
    assert await asyncio.wait_for(q.get(), 1) == b"hello"


async def test_count_tracks_subscribers():
    hub = Hub()
    assert hub.count == 0
    q = hub.subscribe()
    assert hub.count == 1
    hub.unsubscribe(q)
    assert hub.count == 0


async def test_overflow_drops_oldest():
    hub = Hub(maxsize=2)
    q = hub.subscribe()
    hub.publish(b"1")
    hub.publish(b"2")
    hub.publish(b"3")  # should evict "1"
    got = [q.get_nowait(), q.get_nowait()]
    assert got == [b"2", b"3"]
    assert q.empty()
