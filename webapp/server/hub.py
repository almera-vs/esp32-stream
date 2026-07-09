import asyncio


class Hub:
    """Fan-out pub/sub. Each subscriber gets its own bounded queue; on overflow
    the oldest item is dropped so a slow consumer loses frames instead of
    accumulating latency."""

    def __init__(self, maxsize: int = 32):
        self._queues: "set[asyncio.Queue]" = set()
        self._maxsize = maxsize

    def subscribe(self) -> "asyncio.Queue":
        q: asyncio.Queue = asyncio.Queue(maxsize=self._maxsize)
        self._queues.add(q)
        return q

    def unsubscribe(self, q: "asyncio.Queue") -> None:
        self._queues.discard(q)

    @property
    def count(self) -> int:
        return len(self._queues)

    def publish(self, data: bytes) -> None:
        for q in self._queues:
            if q.full():
                try:
                    q.get_nowait()  # drop oldest
                except asyncio.QueueEmpty:
                    pass
            try:
                q.put_nowait(data)
            except asyncio.QueueFull:
                pass
