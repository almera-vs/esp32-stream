import struct

CSI_MAGIC = 0xC5110001
_HEADER = struct.Struct("<IBBHIIbb2x")  # 20 bytes, matches firmware RuView header


def csi_payload(data: bytes):
    """Return the datagram unchanged if it is a valid CSI frame, else None.
    The browser parses the header + IQ; the server only gates on the magic."""
    if len(data) < _HEADER.size:
        return None
    magic = struct.unpack_from("<I", data, 0)[0]
    if magic != CSI_MAGIC:
        return None
    return data
