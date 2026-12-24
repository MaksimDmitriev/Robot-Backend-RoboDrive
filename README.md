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

## Deployment guide

Connect the laptop to the robot hotspot. The Pi uses the `pi` account at `192.168.149.1`. These steps assume the robot's camera service is running and the MasterPi SDK is installed in `/home/pi/MasterPi`.

### 1. Start the robot backend

From the `Robot-Backend-RoboDrive` directory on the laptop, copy the backend files to the Pi.

```sh
rsync -av server.py drive.py pi@192.168.149.1:Robot-Backend-RoboDrive/
```

On the Pi, change to the backend directory and run the read command by itself.

```sh
cd /home/pi/Robot-Backend-RoboDrive
read -rs ROBOT_DRIVE_KEY
```

When the terminal waits for input, manually type (or press Cmd+V to paste from the clipboard) `robotDriveKey1` and press Enter. The terminal hides the input. Then run:

```sh
PYTHONPATH="/home/pi/MasterPi:/home/pi/MasterPi/masterpi_sdk/common_sdk${PYTHONPATH:+:$PYTHONPATH}" \
ROBODRIVE_HOST=0.0.0.0 \
ROBODRIVE_DRIVE_KEY="$ROBOT_DRIVE_KEY" \
ROBODRIVE_WEB_ORIGINS="http://192.168.149.1:8082,http://localhost:8081,http://127.0.0.1:8081" \
python3 server.py
```

Keep this terminal open.

### 2. Check the backend from the laptop

```sh
curl -fsSi -H 'Origin: http://192.168.149.1:8082' \
  http://192.168.149.1:8000/api/status
curl -fsS http://192.168.149.1:8000/api/camera.jpg -o robot-frame.jpg
```

Expect HTTP `200`, an `Access-Control-Allow-Origin: http://192.168.149.1:8082` header, and a valid `robot-frame.jpg`. This status request omits the key, so `"driveReady": false` is expected.

### 3. Build and serve the web frontend

From the `React-Native-Frontend-RoboDrive` directory on the laptop, run `npm ci` if this is a fresh checkout. Then run the read command by itself.

```sh
read -rs ROBOT_DRIVE_KEY
```

When the terminal waits for input, manually type `robotDriveKey1` (or press Cmd+V to paste from the clipboard) and press Enter. Use the same laptop terminal for the export:

```sh
EXPO_PUBLIC_ROBODRIVE_URL=http://192.168.149.1:8000 \
EXPO_PUBLIC_ROBODRIVE_DRIVE_KEY="$ROBOT_DRIVE_KEY" \
npx expo export --platform web

rsync -av dist/ pi@192.168.149.1:React-Native-Frontend-RoboDrive/
```

In a separate terminal on the Pi, run the web server from `/home/pi`. Leave the backend running on port `8000`.

```sh
cd /home/pi
python3 -m http.server 8082 --bind 192.168.149.1 \
  --directory React-Native-Frontend-RoboDrive/
```

Open [RoboDrive](http://192.168.149.1:8082/) on the laptop. Click inside the page and test WASD with the wheels lifted. If the page was already open, hard-refresh it after copying a new web build.

### 4. Run or install the iOS and Android apps

Install [Expo Go for SDK 58](https://docs.expo.dev/troubleshooting/expo-go-version-mismatch/) on your phone. Connect it to the robot hotspot. From the frontend checkout on the laptop, use the same terminal and key you used for the web export. If you opened a new terminal, repeat the laptop's manual key entry in step 3.

```sh
EXPO_PUBLIC_ROBODRIVE_URL=http://192.168.149.1:8000 \
EXPO_PUBLIC_ROBODRIVE_DRIVE_KEY="$ROBOT_DRIVE_KEY" \
npx expo start --lan
```

On iOS, scan the QR code with Camera and allow local network access if prompted. On Android, scan it from Expo Go. Keep the Expo server running on the laptop while using Expo Go.

For an app that runs without the laptop, use [Expo EAS internal distribution](https://docs.expo.dev/build/internal-distribution/). Configure a build profile with `"distribution": "internal"` and supply the same backend URL and key to the build.

- **Android** — Build an APK and open the EAS install link on the phone.
- **iOS** — Use an Apple Developer Program account, register the iPhone with `eas device:create`, build with the internal profile, and open the EAS install link on the registered phone.

Configure standalone apps to allow the Pi's local HTTP connection, or use an HTTPS backend. Expo embeds `EXPO_PUBLIC_` values in the app bundles. Keep drive-enabled builds on the trusted robot network. [Android build properties](https://docs.expo.dev/versions/latest/sdk/build-properties/) · [Apple local network access](https://developer.apple.com/documentation/technotes/tn3179-understanding-local-network-privacy) · [Expo environment variables](https://docs.expo.dev/guides/environment-variables/)

## Controller API

The frontend uses these routes alongside `GET /api/stream.mjpg`, which forwards the live MJPEG feed.

| Route | Response |
| --- | --- |
| `GET /api/status` | JSON containing `driveReady`. It is true when the chassis is available and the request has the configured drive key. |
| `GET /api/camera.jpg` | One JPEG frame from the configured MJPEG camera. |
| `POST /api/drive` | Accepts JSON such as `{"throttle":1,"steering":0}` and returns HTTP 204. Include the `X-RoboDrive-Key` header. |

Throttle is `1` for forward (W), `-1` for reverse (S) and `0` for neutral. Steering is `-1` to turn left (A), `1` to turn right (D) and `0` for neutral. Steering rotates the chassis in place when throttle is zero and curves its path when driving forward or in reverse. The server stops the chassis when both inputs are zero or after 400 ms without a successful command refresh.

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
