import json
import os
from hmac import compare_digest
from http.client import HTTPException
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from time import monotonic
from urllib.error import HTTPError
from urllib.request import urlopen

from drive import masterpi_drive


CAMERA_LIMIT = 4 * 1024 * 1024
DEFAULT_ORIGINS = ("http://localhost:8081", "http://127.0.0.1:8081")
CONTROLLER_PATHS = {"/api/status", "/api/camera.jpg", "/api/drive"}


def first_jpeg(camera, boundary):
    """Read one complete JPEG from the camera feed within a bounded time and size."""
    delimiter = b"--" + boundary.encode("ascii")
    buffer = bytearray()
    header_end = None
    length = None
    deadline = monotonic() + 3

    while len(buffer) < CAMERA_LIMIT and monotonic() < deadline:
        chunk = camera.read1(min(64 * 1024, CAMERA_LIMIT - len(buffer)))
        if not chunk:
            break
        buffer.extend(chunk)
        if header_end is None:
            start = buffer.find(delimiter + b"\r\n")
            if start < 0 and boundary.startswith("--"):
                # MasterPi can advertise the delimiter itself as the boundary value.
                start = buffer.find(delimiter[2:] + b"\r\n")
                if start >= 0:
                    delimiter = delimiter[2:]
            end = buffer.find(b"\r\n\r\n", start + len(delimiter)) if start >= 0 else -1
            if end < 0:
                if len(buffer) > 8192:
                    break
                continue
            for header in buffer[start + len(delimiter):end].split(b"\r\n"):
                name, _, value = header.partition(b":")
                if name.lower() == b"content-length":
                    length = int(value.strip())
                    if not 4 <= length <= CAMERA_LIMIT:
                        raise ValueError("Invalid camera frame size")
            header_end = end + 4
            next_part = b"\r\n" + delimiter
            search_from = header_end

        if length is not None:
            frame_end = header_end + length
            if len(buffer) < frame_end:
                continue
        else:
            frame_end = buffer.find(next_part, search_from)
            if frame_end < 0:
                search_from = max(header_end, len(buffer) - len(next_part) + 1)
                continue

        jpeg = bytes(buffer[header_end:frame_end])
        if jpeg.startswith(b"\xff\xd8") and jpeg.endswith(b"\xff\xd9"):
            return jpeg
        break

    raise ValueError("Camera did not return a complete JPEG frame")


class RoboDriveServer(ThreadingHTTPServer):
    def __init__(self, address, camera_url, *, drive=None, drive_key="", origins=DEFAULT_ORIGINS):
        self.camera_url = camera_url
        self.drive = drive
        self.drive_key = drive_key.encode()
        self.origins = origins
        super().__init__(address, RoboDriveHandler)

    def server_close(self):
        try:
            if self.drive is not None:
                self.drive.close()
        finally:
            super().server_close()


class RoboDriveHandler(BaseHTTPRequestHandler):
    @property
    def route(self):
        return self.path.partition("?")[0]

    def end_headers(self):
        if self.route in CONTROLLER_PATHS:
            origin = self.headers.get("Origin")
            if origin in self.server.origins:
                self.send_header("Access-Control-Allow-Origin", origin)
            self.send_header("Vary", "Origin")
        super().end_headers()

    def serve_get_or_head(self):
        if self.route == "/api/status":
            self.send_json(200, {"driveReady": self.authorized() and self.drive_ready()})
        elif self.route in ("/api/stream.mjpg", "/api/camera.jpg"):
            self.serve_camera()
        elif self.route == "/api/drive":
            self.send_json(405, {"error": "Use POST for drive commands"})
        else:
            self.send_ok()

    def serve_camera(self):
        snapshot = self.route == "/api/camera.jpg"
        try:
            camera = urlopen(self.server.camera_url, timeout=1 if snapshot else 5)
        except (OSError, HTTPException, ValueError) as exc:
            if isinstance(exc, HTTPError):
                exc.close()
            self.log_error("Could not open camera stream: %s", exc)
            self.send_error(503, "Camera stream unavailable")
            return

        with camera:
            content_type = camera.headers.get("Content-Type")
            boundary = camera.headers.get_param("boundary")
            if camera.headers.get_content_type() != "multipart/x-mixed-replace" or not boundary:
                self.send_error(502, "Camera source did not return an MJPEG stream")
                return

            try:
                if snapshot:
                    try:
                        jpeg = first_jpeg(camera, boundary)
                    except (OSError, HTTPException, ValueError) as exc:
                        self.log_error("Could not read camera frame: %s", exc)
                        self.send_error(502, "Camera frame unavailable")
                        return
                    self.send_body(200, jpeg, "image/jpeg")
                    return

                self.send_response(200)
                self.send_header("Content-Type", content_type)
                self.send_header("Cache-Control", "no-store")
                self.end_headers()

                if self.command == "GET":
                    while chunk := camera.read1(64 * 1024):
                        self.wfile.write(chunk)
            except (BrokenPipeError, ConnectionResetError):
                pass  # The viewer disconnected.
            except (OSError, HTTPException) as exc:
                self.log_error("Camera stream interrupted: %s", exc)

    def authorized(self):
        credential = self.headers.get("X-RoboDrive-Key", "").encode()
        return bool(self.server.drive_key) and compare_digest(credential, self.server.drive_key)

    def drive_ready(self):
        drive = self.server.drive
        return drive is not None and drive.ready

    def do_POST(self):
        if self.route != "/api/drive":
            self.send_ok()
            return

        origin = self.headers.get("Origin")
        if (origin is not None and origin not in self.server.origins) or not self.authorized():
            self.send_json(403, {"error": "Drive access denied"})
            return
        if not self.drive_ready():
            self.send_json(503, {"error": "Drive unavailable"})
            return

        try:
            size = int(self.headers.get("Content-Length", "0"))
            if not 0 < size <= 256 or self.headers.get_content_type() != "application/json":
                raise ValueError
            self.connection.settimeout(1)
            command = json.loads(self.rfile.read(size))
            throttle, steering = command["throttle"], command["steering"]
            if any(type(value) is not int or value not in (-1, 0, 1) for value in (throttle, steering)):
                raise ValueError
        except (KeyError, OSError, TypeError, ValueError):
            self.send_json(400, {"error": "Expected throttle and steering values of -1, 0 or 1"})
            return

        if not self.server.drive.command(throttle, steering):
            self.send_json(503, {"error": "Drive unavailable"})
            return
        self.send_response(204)
        self.end_headers()

    def do_OPTIONS(self):
        if self.route not in CONTROLLER_PATHS:
            self.send_ok()
            return
        if self.headers.get("Origin") not in self.server.origins:
            self.send_json(403, {"error": "Origin is not allowed"})
            return
        self.send_response(204)
        self.send_header("Access-Control-Allow-Methods", "GET, HEAD, POST, OPTIONS")
        self.send_header("Access-Control-Allow-Headers", "Content-Type, X-RoboDrive-Key")
        self.end_headers()

    def send_body(self, status, body, content_type, *, cache_control="no-store"):
        self.send_response(status)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(body)))
        if cache_control:
            self.send_header("Cache-Control", cache_control)
        self.end_headers()
        if self.command != "HEAD":
            self.wfile.write(body)

    def send_json(self, status, value):
        self.send_body(status, json.dumps(value).encode(), "application/json")

    def send_ok(self):
        self.send_body(200, b"OK", "text/plain; charset=utf-8", cache_control=None)

    do_GET = serve_get_or_head
    do_HEAD = serve_get_or_head
    do_PUT = send_ok
    do_PATCH = send_ok
    do_DELETE = send_ok


if __name__ == "__main__":
    address = (os.environ.get("ROBODRIVE_HOST", "127.0.0.1"), 8000)
    camera_url = os.environ.get("ROBODRIVE_CAMERA_URL", "http://127.0.0.1:8080?action=stream")
    drive_key = os.environ.get("ROBODRIVE_DRIVE_KEY", "")
    origins = tuple(
        origin.strip()
        for origin in os.environ.get("ROBODRIVE_WEB_ORIGINS", ",".join(DEFAULT_ORIGINS)).split(",")
    )
    with RoboDriveServer(address, camera_url, drive_key=drive_key, origins=origins) as server:
        if drive_key:
            server.drive = masterpi_drive()
        print(f"Listening on http://{address[0]}:{address[1]}", flush=True)
        try:
            server.serve_forever()
        except KeyboardInterrupt:
            pass
