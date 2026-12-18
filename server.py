import os
from http.client import HTTPException
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.error import HTTPError
from urllib.request import urlopen


class RoboDriveServer(ThreadingHTTPServer):
    def __init__(self, address, camera_url):
        self.camera_url = camera_url
        super().__init__(address, RoboDriveHandler)


class RoboDriveHandler(BaseHTTPRequestHandler):
    def serve_get_or_head(self):
        if self.path.partition("?")[0] != "/api/stream.mjpg":
            self.send_ok()
            return

        try:
            camera = urlopen(self.server.camera_url, timeout=5)
        except (OSError, HTTPException, ValueError) as exc:
            if isinstance(exc, HTTPError):
                exc.close()
            self.log_error("Could not open camera stream: %s", exc)
            self.send_error(503, "Camera stream unavailable")
            return

        with camera:
            content_type = camera.headers.get("Content-Type")
            if (
                camera.headers.get_content_type() != "multipart/x-mixed-replace"
                or not camera.headers.get_param("boundary")
            ):
                self.send_error(502, "Camera source did not return an MJPEG stream")
                return

            try:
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

    def send_ok(self):
        body = b"OK"
        self.send_response(200)
        self.send_header("Content-Type", "text/plain; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        if self.command != "HEAD":
            self.wfile.write(body)

    do_GET = serve_get_or_head
    do_HEAD = serve_get_or_head
    do_POST = send_ok
    do_PUT = send_ok
    do_PATCH = send_ok
    do_DELETE = send_ok
    do_OPTIONS = send_ok


if __name__ == "__main__":
    address = (os.environ.get("ROBODRIVE_HOST", "127.0.0.1"), 8000)
    camera_url = os.environ.get("ROBODRIVE_CAMERA_URL", "http://127.0.0.1:8080?action=stream")
    with RoboDriveServer(address, camera_url) as server:
        print(f"Listening on http://{address[0]}:{address[1]}", flush=True)
        try:
            server.serve_forever()
        except KeyboardInterrupt:
            pass
