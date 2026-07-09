#!/usr/bin/env python3
# Raw dump of CSI bytes from a pcap: header + first IQ bytes for a few frames.
# Companion to csi_analyze.py for eyeballing suspicious payloads.
#
# Usage: python3 csi_raw.py capture.pcap
import struct, sys
d = open(sys.argv[1], "rb").read()
end = "<" if d[:4] == b"\xd4\xc3\xb2\xa1" else ">"
off = 24
frames = []
while off + 16 <= len(d):
    ts, us, incl, orig = struct.unpack(end + "IIII", d[off:off+16]); off += 16
    pkt = d[off:off+incl]; off += incl
    if len(pkt) < 42:
        continue
    ihl = (pkt[14] & 0x0f) * 4
    p = pkt[14+ihl+8:]
    if len(p) < 20 or struct.unpack_from("<I", p, 0)[0] != 0xC5110001:
        continue
    frames.append(p)

print("frames:", len(frames))
for i, p in enumerate(frames[:4]):
    magic, node, nant, nsub, freq, seq, rssi, noise = struct.unpack_from("<IBBHIIbb2x", p, 0)
    iq = p[20:20+min(32, nsub*2)]
    signed = [x-256 if x > 127 else x for x in iq]
    print("frame %d: seq=%d nsub=%d freq=%d rssi=%d noise=%d  first IQ(signed)=%s"
          % (i, seq, nsub, freq, rssi, noise, signed))
# Are IQ payloads identical across frames?
iqs = [p[20:] for p in frames]
print("distinct IQ payloads:", len({bytes(x) for x in iqs}), "/", len(iqs))
# Is the sequence number increasing?
seqs = [struct.unpack_from("<I", p, 12)[0] for p in frames]
print("seq range: %d..%d  (increasing => transmissions are fresh)" % (min(seqs), max(seqs)))
