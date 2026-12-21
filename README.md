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

## Controller API

The frontend uses these routes alongside the existing MJPEG stream:

| Route | Response |
| --- | --- |
| `GET /api/status` | JSON containing `driveReady`. It is true when the chassis is available and the request has the configured drive key. |
| `GET /api/camera.jpg` | One JPEG frame from the configured MJPEG camera. |
| `POST /api/drive` | Accepts JSON such as `{"throttle":1,"steering":0}` and returns HTTP 204. Include the `X-RoboDrive-Key` header. |

Throttle is `1` for forward, `-1` for reverse and `0` for neutral. Steering is `-1` for left, `1` for right and `0` for neutral. Steering uses the mecanum chassis's lateral movement and combines with throttle for diagonal movement. The server stops the chassis when both inputs are zero or after 400 ms without a successful command refresh.

Motor control is disabled until you set `ROBODRIVE_DRIVE_KEY`. Run the backend with the MasterPi Python SDK on its import path:

```sh
PYTHONPATH="$HOME/MasterPi:$HOME/MasterPi/masterpi_sdk/common_sdk${PYTHONPATH:+:$PYTHONPATH}" \
ROBODRIVE_HOST=0.0.0.0 ROBODRIVE_DRIVE_KEY="$ROBOT_DRIVE_KEY" python3 server.py
```

Set `ROBOT_DRIVE_KEY` before starting the server and use the same value in the trusted frontend build. Set `ROBODRIVE_WEB_ORIGINS` to a comma-separated list of frontend origins if the browser runs anywhere other than `http://localhost:8081` or `http://127.0.0.1:8081`. The HTTP listener is intended for the trusted robot network.

Run the simulated camera and chassis tests with `python3 -m unittest`.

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
