# RoboDrive backend

Run the placeholder HTTP server with Python 3 from this repository:

```sh
python3 server.py
```

It listens on `127.0.0.1:8000`. In another terminal, check the status and body:

```sh
curl -i http://127.0.0.1:8000/
```

The response is HTTP `200 OK` with the plain-text body `OK`. Press Ctrl+C to stop the server.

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
