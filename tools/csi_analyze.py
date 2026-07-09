#!/usr/bin/env python3
# Analyze a pcap of CSI traffic: are the frames CHANGING over time (live)
# or frozen? Schema validation is not data validation - a frozen CSI source
# still produces syntactically valid frames; only the statistics reveal it.
#
# Usage: python3 csi_analyze.py capture.pcap
import struct, math, sys
from collections import defaultdict

d = open(sys.argv[1], "rb").read()
end = "<" if d[:4] == b"\xd4\xc3\xb2\xa1" else ">"
off = 24
byn = defaultdict(list)
rssis = []
while off + 16 <= len(d):
    ts, us, incl, orig = struct.unpack(end + "IIII", d[off:off+16]); off += 16
    pkt = d[off:off+incl]; off += incl
    if len(pkt) < 42:
        continue
    ihl = (pkt[14] & 0x0f) * 4
    p = pkt[14+ihl+8:]
    if len(p) < 20 or struct.unpack_from("<I", p, 0)[0] != 0xC5110001:
        continue
    nsub = struct.unpack_from("<H", p, 6)[0]
    rssi = struct.unpack_from("<b", p, 16)[0]; rssis.append(rssi)
    iq = p[20:20+nsub*2]
    if len(iq) < nsub*2:
        continue
    amp = tuple(math.hypot(struct.unpack("b", bytes([iq[2*k]]))[0],
                           struct.unpack("b", bytes([iq[2*k+1]]))[0]) for k in range(nsub))
    byn[nsub].append(amp)

def std(x):
    m = sum(x)/len(x)
    return math.sqrt(sum((v-m)**2 for v in x)/len(x))

total = sum(len(v) for v in byn.values())
print("total CSI frames=%d  buckets(nsub:count)=%s" % (total, {k: len(v) for k, v in byn.items()}))
for nsub, F in sorted(byn.items()):
    T = len(F)
    if T < 2:
        continue
    uniq = len(set(F))
    tstd = [std([F[t][k] for t in range(T)]) for k in range(nsub)]
    amax = max(v for f in F for v in f)
    print("  nsub=%d: %d frames, unique=%d/%d, temporal std max=%.2f mean=%.2f, ampmax=%.0f"
          % (nsub, T, uniq, T, max(tstd), sum(tstd)/nsub, amax))
if rssis:
    print("rssi: %d..%d" % (min(rssis), max(rssis)))
frozen = all(len(set(v)) == 1 for v in byn.values() if len(v) > 1)
print("VERDICT:", "STILL FROZEN" if frozen else "LIVE CSI - data is varying frame-to-frame")
