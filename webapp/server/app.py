import asyncio
import os
from pathlib import Path

from aiohttp import web, WSMsgType

from .hub import Hub
from .recorder import Recorder
from .ingest import start_udp
from .keepalive import Keepalive
from .csi import csi_payload

STATIC = Path(__file__).resolve().parent.parent / "static"


class State:
    def __init__(self, rec_dir: str):
        self.csi = Hub()
        self.audio = Hub()
        self.recorder = Recorder(rec_dir)
        self.esp_ip = None


async def _pump(ws, q, hub):
    """Drain a subscriber queue into the websocket until it closes."""
    try:
        while not ws.closed:
            data = await q.get()
            await ws.send_bytes(data)
    except (ConnectionResetError, asyncio.CancelledError):
        pass
    finally:
        hub.unsubscribe(q)


def make_app(rec_dir: str):
    """Build the aiohttp Application. Returns (app, state). UDP ingest and
    keepalive are started separately by main() (tests call on_csi/on_audio
    directly to inject packets)."""
    state = State(rec_dir)
    app = web.Application()
    app["state"] = state

    def on_csi(data, addr):
        if csi_payload(data) is None:
            return
        state.esp_ip = addr[0]
        state.csi.publish(data)

    def on_audio(data, addr):
        state.esp_ip = addr[0]
        state.audio.publish(data)
        state.recorder.feed(data)

    app["on_csi"] = on_csi
    app["on_audio"] = on_audio

    async def ws_handler(request, hub):
        ws = web.WebSocketResponse()
        await ws.prepare(request)
        q = hub.subscribe()
        pump = asyncio.create_task(_pump(ws, q, hub))
        try:
            async for msg in ws:  # detect close; we ignore any client payloads
                if msg.type in (WSMsgType.CLOSE, WSMsgType.ERROR):
                    break
        finally:
            pump.cancel()
            hub.unsubscribe(q)
        return ws

    async def ws_csi(request):
        return await ws_handler(request, state.csi)

    async def ws_audio(request):
        return await ws_handler(request, state.audio)

    async def rec_start(request):
        try:
            name = state.recorder.start()
        except RuntimeError as e:
            return web.json_response({"error": str(e)}, status=409)
        return web.json_response({"filename": name})

    async def rec_stop(request):
        try:
            info = state.recorder.stop()
        except RuntimeError as e:
            return web.json_response({"error": str(e)}, status=409)
        return web.json_response(info)

    async def rec_list(request):
        return web.json_response(state.recorder.list())

    async def rec_delete(request):
        name = request.match_info["name"]
        try:
            state.recorder.delete(name)
        except ValueError as e:
            return web.json_response({"error": str(e)}, status=400)
        except FileNotFoundError:
            return web.json_response({"error": "not found"}, status=404)
        return web.json_response({"deleted": name})

    async def index(request):
        return web.FileResponse(STATIC / "index.html")

    app.router.add_get("/", index)
    app.router.add_get("/ws/csi", ws_csi)
    app.router.add_get("/ws/audio", ws_audio)
    app.router.add_post("/api/record/start", rec_start)
    app.router.add_post("/api/record/stop", rec_stop)
    app.router.add_get("/api/recordings", rec_list)
    app.router.add_delete("/api/recordings/{name}", rec_delete)
    app.router.add_static("/recordings/", rec_dir)
    app.router.add_static("/static/", str(STATIC))
    return app, state


async def main():
    rec_dir = os.environ.get("REC_DIR",
                             str(Path(__file__).resolve().parent.parent / "recordings"))
    port = int(os.environ.get("PORT", "8080"))
    app, state = make_app(rec_dir)

    loop = asyncio.get_running_loop()
    csi_t = await start_udp(loop, "0.0.0.0", 5005, app["on_csi"])
    aud_t = await start_udp(loop, "0.0.0.0", 5006, app["on_audio"])
    ka = Keepalive(lambda: state.esp_ip, lambda: state.csi.count > 0)
    ka.start()

    runner = web.AppRunner(app)
    await runner.setup()
    site = web.TCPSite(runner, "0.0.0.0", port)
    await site.start()
    print(f"[csi-audio] serving on :{port}, rec_dir={rec_dir}")
    try:
        await asyncio.Event().wait()
    finally:
        await ka.stop()
        csi_t.close()
        aud_t.close()
        await runner.cleanup()


if __name__ == "__main__":
    asyncio.run(main())
