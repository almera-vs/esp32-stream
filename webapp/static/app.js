"use strict";

// ---------- shared ----------
const $ = (id) => document.getElementById(id);
function wsURL(path) {
  const proto = location.protocol === "https:" ? "wss:" : "ws:";
  return `${proto}//${location.host}${path}`;
}

// ---------- CSI ----------
const CSI = {
  ws: null, on: false,
  frames: [],            // recent Float32 amplitude arrays
  HISTORY: 200,
  noise: 0, disp: 1.0, THR: 2.2,
  rate: 0, rssi: 0, nsub: 0, count: 0, lastT: performance.now(),
  lastDraw: 0,
};

function parseCSI(buf) {
  const dv = new DataView(buf);
  const nsub = dv.getUint16(6, true);
  const rssi = dv.getInt8(16);
  const iq = new Int8Array(buf, 20, nsub * 2);
  const amp = new Float32Array(nsub);
  for (let k = 0; k < nsub; k++) {
    const i = iq[2 * k], q = iq[2 * k + 1];
    amp[k] = Math.hypot(i, q);
  }
  return { amp, rssi, nsub };
}

function csiConnect() {
  CSI.ws = new WebSocket(wsURL("/ws/csi"));
  CSI.ws.binaryType = "arraybuffer";
  CSI.ws.onmessage = (e) => {
    const { amp, rssi, nsub } = parseCSI(e.data);
    CSI.rssi = rssi; CSI.nsub = nsub; CSI.count++;
    CSI.frames.push(amp);
    if (CSI.frames.length > CSI.HISTORY) CSI.frames.shift();
  };
  CSI.ws.onclose = () => { if (CSI.on) setTimeout(csiConnect, 1000); };
}
function csiDisconnect() { if (CSI.ws) { CSI.ws.onclose = null; CSI.ws.close(); CSI.ws = null; } }

// matplotlib viridis colormap, 256 RGB entries.
const VIRIDIS = new Uint8Array([
68,1,84,68,2,86,69,4,87,69,5,89,70,7,90,70,8,92,70,10,93,70,11,94,71,13,96,71,14,97,71,16,99,71,17,100,71,19,101,72,20,103,72,22,104,72,23,105,
72,24,106,72,26,108,72,27,109,72,28,110,72,29,111,72,31,112,72,32,113,72,33,115,72,35,116,72,36,117,72,37,118,72,38,119,72,40,120,72,41,121,71,42,122,71,44,122,
71,45,123,71,46,124,71,47,125,70,48,126,70,50,126,70,51,127,70,52,128,69,53,129,69,55,129,69,56,130,68,57,131,68,58,131,68,59,132,67,61,132,67,62,133,66,63,133,
66,64,134,66,65,134,65,66,135,65,68,135,64,69,136,64,70,136,63,71,136,63,72,137,62,73,137,62,74,137,62,76,138,61,77,138,61,78,138,60,79,138,60,80,139,59,81,139,
59,82,139,58,83,139,58,84,140,57,85,140,57,86,140,56,88,140,56,89,140,55,90,140,55,91,141,54,92,141,54,93,141,53,94,141,53,95,141,52,96,141,52,97,141,51,98,141,
51,99,141,50,100,142,50,101,142,49,102,142,49,103,142,49,104,142,48,105,142,48,106,142,47,107,142,47,108,142,46,109,142,46,110,142,46,111,142,45,112,142,45,113,142,44,113,142,
44,114,142,44,115,142,43,116,142,43,117,142,42,118,142,42,119,142,42,120,142,41,121,142,41,122,142,41,123,142,40,124,142,40,125,142,39,126,142,39,127,142,39,128,142,38,129,142,
38,130,142,38,130,142,37,131,142,37,132,142,37,133,142,36,134,142,36,135,142,35,136,142,35,137,142,35,138,141,34,139,141,34,140,141,34,141,141,33,142,141,33,143,141,33,144,141,
33,145,140,32,146,140,32,146,140,32,147,140,31,148,140,31,149,139,31,150,139,31,151,139,31,152,139,31,153,138,31,154,138,30,155,138,30,156,137,30,157,137,31,158,137,31,159,136,
31,160,136,31,161,136,31,161,135,31,162,135,32,163,134,32,164,134,33,165,133,33,166,133,34,167,133,34,168,132,35,169,131,36,170,131,37,171,130,37,172,130,38,173,129,39,173,129,
40,174,128,41,175,127,42,176,127,44,177,126,45,178,125,46,179,124,47,180,124,49,181,123,50,182,122,52,182,121,53,183,121,55,184,120,56,185,119,58,186,118,59,187,117,61,188,116,
63,188,115,64,189,114,66,190,113,68,191,112,70,192,111,72,193,110,74,193,109,76,194,108,78,195,107,80,196,106,82,197,105,84,197,104,86,198,103,88,199,101,90,200,100,92,200,99,
94,201,98,96,202,96,99,203,95,101,203,94,103,204,92,105,205,91,108,205,90,110,206,88,112,207,87,115,208,86,117,208,84,119,209,83,122,209,81,124,210,80,127,211,78,129,211,77,
132,212,75,134,213,73,137,213,72,139,214,70,142,214,69,144,215,67,147,215,65,149,216,64,152,216,62,155,217,60,157,217,59,160,218,57,162,218,55,165,219,54,168,219,52,170,220,50,
173,220,48,176,221,47,178,221,45,181,222,43,184,222,41,186,222,40,189,223,38,192,223,37,194,223,35,197,224,33,200,224,32,202,225,31,205,225,29,208,225,28,210,226,27,213,226,26,
216,226,25,218,227,25,221,227,24,223,227,24,226,228,24,229,228,25,231,228,25,234,229,26,236,229,27,239,229,28,241,229,29,244,230,30,246,230,32,248,230,33,251,231,35,253,231,37
]);

// Waterfall + motion render loop, throttled to ~80 ms - decouples the paint
// rate from the ~50 Hz data rate.
const wf = $("waterfall"), wctx = wf.getContext("2d");
const mc = $("motion-chart"), mctx = mc.getContext("2d");
function renderCSI() {
  requestAnimationFrame(renderCSI);
  const now = performance.now();
  if (now - CSI.lastDraw < 80) return;
  CSI.lastDraw = now;

  // rate counter
  if (now - CSI.lastT >= 1000) {
    CSI.rate = CSI.count / ((now - CSI.lastT) / 1000);
    CSI.count = 0; CSI.lastT = now;
  }

  // ESP sometimes sends 64 vs 128 subcarriers - keep only the dominant size
  const frames = CSI.frames;
  if (frames.length >= 3) {
    const counts = new Map();
    for (const a of frames) counts.set(a.length, (counts.get(a.length) || 0) + 1);
    let ref = 0, best = 0;
    for (const [len, n] of counts) if (n > best) { best = n; ref = len; }
    const cols = frames.filter((a) => a.length === ref);
    if (cols.length >= 3) {
      drawWaterfall(cols, ref);
      updateMotion(cols);
    }
  }

  $("csi-title").textContent =
    `${CSI.rate.toFixed(0)} CSI/s | ${CSI.nsub} subcarriers | RSSI ${CSI.rssi} dBm`;
}

function drawWaterfall(cols, nsub) {
  const W = cols.length, H = nsub;
  if (wf.width !== W || wf.height !== H) { wf.width = W; wf.height = H; }
  // per-subcarrier mean for background subtraction
  const mean = new Float32Array(H);
  for (let y = 0; y < H; y++) {
    let s = 0; for (let x = 0; x < W; x++) s += cols[x][y];
    mean[y] = s / W;
  }
  // deviation from background; color scale clipped at the 99th percentile
  // so single-frame outliers don't wash out the map
  const dev = new Float32Array(W * H);
  for (let x = 0; x < W; x++)
    for (let y = 0; y < H; y++)
      dev[x * H + y] = Math.abs(cols[x][y] - mean[y]);
  const sorted = Float32Array.from(dev).sort();
  const clim = Math.max(1.0, sorted[Math.floor(0.99 * (sorted.length - 1))]);

  const img = wctx.createImageData(W, H);
  for (let x = 0; x < W; x++) {
    for (let y = 0; y < H; y++) {
      const t = Math.min(1, dev[x * H + y] / clim);
      const ci = (t * 255 | 0) * 3;
      const py = (H - 1 - y);                              // origin bottom
      const o = (py * W + x) * 4;
      img.data[o] = VIRIDIS[ci];
      img.data[o + 1] = VIRIDIS[ci + 1];
      img.data[o + 2] = VIRIDIS[ci + 2];
      img.data[o + 3] = 255;
    }
  }
  wctx.putImageData(img, 0, 0);
}

function updateMotion(cols) {
  // per-frame motion = mean |amp(t) - amp(t-1)| across subcarriers
  const T = cols.length;
  const mo = new Float32Array(T - 1);
  for (let t = 1; t < T; t++) {
    let s = 0; const a = cols[t], p = cols[t - 1];
    for (let k = 0; k < a.length; k++) s += Math.abs(a[k] - p[k]);
    mo[t - 1] = s / a.length;
  }
  if (mo.length < 2) return;

  const tail = (arr, n) => {
    let s = 0; const m = Math.min(n, arr.length);
    for (let i = arr.length - m; i < arr.length; i++) s += arr[i];
    return s / m;
  };
  // noise floor: drops fast, rises very slowly (asymmetric EMA) - sustained
  // motion cannot inflate its own detection threshold
  const inst = tail(mo, 3);
  let nf = CSI.noise;
  if (nf === 0 || inst < nf) nf = nf === 0 ? inst : 0.7 * nf + 0.3 * inst;
  else nf = 0.997 * nf + 0.003 * inst;
  CSI.noise = Math.max(0.3, nf);

  const ratio = new Float32Array(mo.length);
  for (let i = 0; i < mo.length; i++) ratio[i] = mo[i] / CSI.noise;
  CSI.disp = 0.5 * CSI.disp + 0.5 * tail(ratio, 3);
  const moving = CSI.disp > CSI.THR;

  drawMotionChart(ratio, moving);
  const banner = $("motion");
  banner.textContent = (moving ? "● MOTION" : "· still") + `  ${CSI.disp.toFixed(1)}×`;
  banner.className = "motion " + (moving ? "moving" : "still");
}

// Motion ratio chart: blue curve, dashed threshold line, green/red fill
// under the curve depending on the motion state.
function drawMotionChart(ratio, moving) {
  const W = mc.width = mc.clientWidth || 800;
  const H = mc.height;
  let mx = 0;
  for (let i = 0; i < ratio.length; i++) if (ratio[i] > mx) mx = ratio[i];
  const ymax = Math.max(CSI.THR * 1.6, mx * 1.15);
  const X = (i) => i / (ratio.length - 1) * W;
  const Y = (v) => H - (v / ymax) * H;

  mctx.fillStyle = moving ? "#2a1414" : "#142a18";
  mctx.fillRect(0, 0, W, H);

  // fill under the curve
  mctx.beginPath();
  mctx.moveTo(0, H);
  for (let i = 0; i < ratio.length; i++) mctx.lineTo(X(i), Y(ratio[i]));
  mctx.lineTo(W, H);
  mctx.closePath();
  mctx.fillStyle = moving ? "rgba(214,39,40,0.25)" : "rgba(44,160,44,0.25)";
  mctx.fill();

  // ratio curve
  mctx.beginPath();
  for (let i = 0; i < ratio.length; i++)
    (i ? mctx.lineTo : mctx.moveTo).call(mctx, X(i), Y(ratio[i]));
  mctx.strokeStyle = "#1f77b4";
  mctx.lineWidth = 1.6;
  mctx.stroke();

  // dashed threshold line
  mctx.beginPath();
  mctx.setLineDash([6, 5]);
  mctx.moveTo(0, Y(CSI.THR));
  mctx.lineTo(W, Y(CSI.THR));
  mctx.strokeStyle = "#888";
  mctx.lineWidth = 1;
  mctx.stroke();
  mctx.setLineDash([]);
}

// ---------- Audio ----------
// AudioWorklet needs a secure context (HTTPS), which a plain-HTTP LAN server
// is not — so playback schedules AudioBufferSource nodes instead: each PCM chunk
// becomes a 16 kHz buffer started at `nextTime`. The jitter buffer is the
// initial lead of `nextTime` over currentTime (latency slider).
const AUD = { ctx: null, gain: null, ws: null, on: false,
              nextTime: 0, targetMs: 200, volume: 1.0 };

async function audioStart() {
  AUD.ctx = new AudioContext();
  AUD.gain = AUD.ctx.createGain();
  AUD.gain.gain.value = AUD.volume;
  AUD.gain.connect(AUD.ctx.destination);
  AUD.nextTime = 0;
  await AUD.ctx.resume();
  audioConnect();
}

function audioConnect() {
  AUD.ws = new WebSocket(wsURL("/ws/audio"));
  AUD.ws.binaryType = "arraybuffer";
  AUD.ws.onmessage = (e) => playChunk(e.data);
  AUD.ws.onclose = () => { if (AUD.on) setTimeout(() => AUD.on && audioConnect(), 1000); };
}

function playChunk(buf) {
  const ctx = AUD.ctx;
  if (!ctx || buf.byteLength < 2) return;
  const target = AUD.targetMs / 1000;
  const now = ctx.currentTime;
  // backlog way past target (e.g. after a background-tab stall): drop chunks
  // until the queue drains back to the target latency
  if (AUD.nextTime > now + target + 0.3) return;

  const pcm = new Int16Array(buf);
  const ab = ctx.createBuffer(1, pcm.length, 16000);
  const ch = ab.getChannelData(0);
  for (let i = 0; i < pcm.length; i++) ch[i] = pcm[i] / 32768;
  const src = ctx.createBufferSource();
  src.buffer = ab;
  src.connect(AUD.gain);
  if (AUD.nextTime < now + 0.02) AUD.nextTime = now + target;  // (re)prime
  src.start(AUD.nextTime);
  AUD.nextTime += ab.duration;
}

function audioStop() {
  if (AUD.ws) { AUD.ws.onclose = null; AUD.ws.close(); AUD.ws = null; }
  if (AUD.ctx) { AUD.ctx.close(); AUD.ctx = null; AUD.gain = null; }
  AUD.nextTime = 0;
}

// ---------- Recording ----------
async function recStart() {
  const r = await fetch("/api/record/start", { method: "POST" });
  if (r.ok) { $("rec-btn").textContent = "■ Stop"; $("rec-btn").dataset.on = "1"; }
}
async function recStop() {
  await fetch("/api/record/stop", { method: "POST" });
  $("rec-btn").textContent = "● Record"; $("rec-btn").dataset.on = "";
  await refreshRecordings();
}
async function recDelete(name) {
  if (!confirm(`Delete recording ${name}?`)) return;
  const r = await fetch(`/api/recordings/${encodeURIComponent(name)}`, { method: "DELETE" });
  if (r.ok) await refreshRecordings();
}
async function refreshRecordings() {
  const list = await (await fetch("/api/recordings")).json();
  const ul = $("recordings"); ul.innerHTML = "";
  for (const it of list) {
    const li = document.createElement("li");
    li.innerHTML = `<span>${it.name} — ${it.seconds}s</span>`;
    const a = document.createElement("audio"); a.controls = true; a.src = `/recordings/${it.name}`;
    const dl = document.createElement("a"); dl.href = `/recordings/${it.name}`;
    dl.download = it.name; dl.textContent = "⭳"; dl.title = "Download"; dl.className = "icon";
    const del = document.createElement("button"); del.textContent = "🗑";
    del.title = "Delete"; del.className = "del";
    del.addEventListener("click", () => recDelete(it.name));
    li.appendChild(a); li.appendChild(dl); li.appendChild(del); ul.appendChild(li);
  }
}

// ---------- wiring ----------
window.addEventListener("DOMContentLoaded", () => {
  $("csi-toggle").addEventListener("change", (e) => {
    CSI.on = e.target.checked;
    if (CSI.on) csiConnect(); else csiDisconnect();
  });
  $("audio-toggle").addEventListener("click", async () => {
    const status = $("audio-status");
    if (!AUD.on) {
      try {
        AUD.on = true;
        await audioStart();
        $("audio-toggle").textContent = "🔇 Mute";
        status.textContent = "";
      } catch (err) {
        AUD.on = false;
        audioStop();
        status.textContent = `audio error: ${err.message || err}`;
      }
    } else {
      AUD.on = false;
      audioStop();
      $("audio-toggle").textContent = "🔊 Listen";
    }
  });
  $("volume").addEventListener("input", (e) => {
    AUD.volume = parseFloat(e.target.value);
    if (AUD.gain) AUD.gain.gain.value = AUD.volume;
  });
  $("latency").addEventListener("input", (e) => {
    AUD.targetMs = parseFloat(e.target.value);
    $("latency-val").textContent = `${e.target.value} ms`;
  });
  $("rec-btn").addEventListener("click", () => {
    if ($("rec-btn").dataset.on) recStop(); else recStart();
  });
  refreshRecordings();
  requestAnimationFrame(renderCSI);
});
