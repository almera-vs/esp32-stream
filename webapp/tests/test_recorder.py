import wave
from server.recorder import Recorder


def test_start_feed_stop_writes_wav(tmp_path):
    rec = Recorder(str(tmp_path), rate=16000)
    assert rec.active is False
    name = rec.start()
    assert rec.active is True
    rec.feed(b"\x00\x01" * 1600)  # 1600 frames = 0.1s
    info = rec.stop()
    assert info["filename"] == name
    assert info["bytes"] == 3200
    assert abs(info["seconds"] - 0.1) < 0.001
    assert rec.active is False
    # File is a valid 16k/mono/16-bit WAV with the frames we wrote.
    with wave.open(str(tmp_path / name), "rb") as w:
        assert w.getframerate() == 16000
        assert w.getnchannels() == 1
        assert w.getsampwidth() == 2
        assert w.getnframes() == 1600


def test_double_start_raises(tmp_path):
    rec = Recorder(str(tmp_path))
    rec.start()
    try:
        rec.start()
        assert False, "expected RuntimeError"
    except RuntimeError:
        pass


def test_feed_when_idle_is_noop(tmp_path):
    rec = Recorder(str(tmp_path))
    rec.feed(b"\x00" * 100)  # no active file -> ignored, no crash


def test_list_returns_recordings(tmp_path):
    rec = Recorder(str(tmp_path))
    name = rec.start()
    rec.feed(b"\x00\x00" * 16000)  # 1.0s
    rec.stop()
    listed = rec.list()
    assert any(item["name"] == name for item in listed)
    item = next(i for i in listed if i["name"] == name)
    assert abs(item["seconds"] - 1.0) < 0.05


def test_delete_removes_recording(tmp_path):
    rec = Recorder(str(tmp_path))
    name = rec.start()
    rec.feed(b"\x00\x00" * 1600)
    rec.stop()
    assert (tmp_path / name).exists()
    rec.delete(name)
    assert not (tmp_path / name).exists()
    assert all(i["name"] != name for i in rec.list())


def test_delete_missing_raises(tmp_path):
    rec = Recorder(str(tmp_path))
    try:
        rec.delete("rec-nope.wav")
        assert False, "expected FileNotFoundError"
    except FileNotFoundError:
        pass


def test_delete_rejects_path_traversal(tmp_path):
    rec = Recorder(str(tmp_path))
    for bad in ("../secret.wav", "sub/dir.wav", "rec.txt", "/etc/passwd"):
        try:
            rec.delete(bad)
            assert False, f"expected ValueError for {bad!r}"
        except ValueError:
            pass
