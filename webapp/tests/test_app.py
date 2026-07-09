import asyncio
import socket
import struct
import pytest
from aiohttp import web
from server.app import make_app
from server.csi import CSI_MAGIC


def _csi_frame(nsub=64):
    hdr = struct.pack("<IBBHIIbb2x", CSI_MAGIC, 1, 1, nsub, 2452, 0, -80, -98)
    return hdr + bytes(nsub * 2)


@pytest.fixture
async def client(aiohttp_client, tmp_path):
    app, state = make_app(str(tmp_path))
    cli = await aiohttp_client(app)
    return cli, state


async def test_csi_ws_receives_published_frame(client):
    cli, state = client
    ws = await cli.ws_connect("/ws/csi")
    await asyncio.sleep(0.05)  # let subscribe land
    frame = _csi_frame()
    cli.app["on_csi"](frame, ("192.168.100.81", 5005))
    msg = await asyncio.wait_for(ws.receive(), 1)
    assert msg.data == frame
    assert state.esp_ip == "192.168.100.81"
    await ws.close()


async def test_audio_ws_receives_pcm(client):
    cli, state = client
    ws = await cli.ws_connect("/ws/audio")
    await asyncio.sleep(0.05)
    pcm = b"\x01\x02" * 256
    cli.app["on_audio"](pcm, ("192.168.100.81", 5006))
    msg = await asyncio.wait_for(ws.receive(), 1)
    assert msg.data == pcm
    await ws.close()


async def test_recording_roundtrip(client):
    cli, state = client
    r = await cli.post("/api/record/start")
    name = (await r.json())["filename"]
    cli.app["on_audio"](b"\x00\x01" * 1600, ("192.168.100.81", 5006))
    r = await cli.post("/api/record/stop")
    info = await r.json()
    assert info["bytes"] == 3200
    listing = await (await cli.get("/api/recordings")).json()
    assert any(i["name"] == name for i in listing)
    # WAV is downloadable.
    r = await cli.get(f"/recordings/{name}")
    assert r.status == 200


async def test_double_start_conflicts(client):
    cli, _ = client
    await cli.post("/api/record/start")
    r = await cli.post("/api/record/start")
    assert r.status == 409


async def test_delete_recording(client):
    cli, _ = client
    name = (await (await cli.post("/api/record/start")).json())["filename"]
    cli.app["on_audio"](b"\x00\x01" * 1600, ("192.168.100.81", 5006))
    await cli.post("/api/record/stop")
    r = await cli.delete(f"/api/recordings/{name}")
    assert r.status == 200
    listing = await (await cli.get("/api/recordings")).json()
    assert all(i["name"] != name for i in listing)
    assert (await cli.get(f"/recordings/{name}")).status == 404


async def test_delete_missing_is_404(client):
    cli, _ = client
    r = await cli.delete("/api/recordings/rec-nope.wav")
    assert r.status == 404
