# RoboDrive backend

Run the HTTP server with Python 3 from this repository:

```sh
python3 server.py
```

It listens on `127.0.0.1:8000`. In another terminal, check the status and body:

```sh
curl -i http://127.0.0.1:8000/
```

The response is HTTP `200 OK` with the plain-text body `OK`. Press Ctrl+C to stop the server.

## Camera stream

Start the robot's MJPEG camera service on the Raspberry Pi. By default, RoboDrive reads the same upstream URL as the SUTD RA dashboard, `http://127.0.0.1:8080?action=stream`. Set `ROBODRIVE_CAMERA_URL` if your MJPEG source uses a different URL.

To let a web browser on another device reach the backend over the robot's network, run this on the Pi:

```sh
ROBODRIVE_HOST=0.0.0.0 python3 server.py
```

From the browser's device, open `http://<robot-ip>:8000/api/stream.mjpg` with the Pi's IP address. The endpoint forwards the live JPEG frames. It returns HTTP 503 if it cannot open the camera source and HTTP 502 if the source responds with a different format. Use the LAN bind on a trusted network because the feed does not require a login.

## Quick test on the MasterPi

Run this on the Raspberry Pi with the wheels lifted for the first check. It sends
a forward command, waits three seconds, and sends a stop command. Change `3` in
`time.sleep(3)` to test a different duration. Press Ctrl+C to stop early.

```sh
cd ~/MasterPi
PYTHONPATH="$PWD:$PWD/masterpi_sdk/common_sdk${PYTHONPATH:+:$PYTHONPATH}" python3 - <<'PY'
import time
from common import mecanum

chassis = mecanum.MecanumChassis()

try:
    chassis.set_velocity(50, 90, 0)
    time.sleep(3)
finally:
    chassis.set_velocity(0, 0, 0)
PY
```
