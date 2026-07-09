import struct
from server.csi import csi_payload, CSI_MAGIC


def _frame(magic=CSI_MAGIC, nsub=64):
    # 20-byte header (<IBBHIIbb2x) + nsub*2 IQ bytes
    hdr = struct.pack("<IBBHIIbb2x", magic, 1, 1, nsub, 2452, 7, -80, -98)
    return hdr + bytes(range(nsub * 2 % 256)) + bytes(nsub * 2)


def test_valid_frame_passes_through():
    data = _frame()
    assert csi_payload(data) == data


def test_wrong_magic_rejected():
    assert csi_payload(_frame(magic=0xDEADBEEF)) is None


def test_too_short_rejected():
    assert csi_payload(b"\x01\x02\x03") is None
