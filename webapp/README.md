# ESP32 CSI + Audio web app (runs on the Pi)

Single aiohttp server: ingests ESP32 audio (UDP 5006) + CSI (UDP 5005),
sends keepalive to the ESP (UDP 5008) while a CSI client is connected, and
serves the browser app on port 8080.

## Run locally

    python3 -m venv .venv && .venv/bin/pip install -r requirements.txt
    .venv/bin/python -m server.app          # http://localhost:8080

## Tests

    .venv/bin/pip install -r requirements-dev.txt
    .venv/bin/python -m pytest

## Deploy to a Raspberry Pi (systemd)

    rsync -a --exclude .venv --exclude recordings ./ <user>@<pi-host>:/opt/csi-audio/
    ssh <user>@<pi-host> 'python3 -m venv /opt/csi-audio/.venv && \
        /opt/csi-audio/.venv/bin/pip install -r /opt/csi-audio/requirements.txt'
    ssh <user>@<pi-host> 'cp /opt/csi-audio/csi-audio.service /etc/systemd/system/ && \
        systemctl daemon-reload && systemctl enable --now csi-audio.service'

Then open `http://<pi-host>:8080`.

Environment variables: `PORT` (default 8080), `REC_DIR` (default `webapp/recordings`).
