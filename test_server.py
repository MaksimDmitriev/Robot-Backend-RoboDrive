import threading
import unittest
from http.client import HTTPConnection
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

from server import RoboDriveServer


CONTENT_TYPE = "multipart/x-mixed-replace; boundary=camera-frame"
FRAME = b"--camera-frame\r\nContent-Type: image/jpeg\r\n\r\nexample-frame\r\n"


class CameraHandler(BaseHTTPRequestHandler):
    def do_GET(self):
        if self.path == "/offline":
            self.send_error(503)
            return

        self.send_response(200)
        content_type = CONTENT_TYPE if self.path == "/stream" else "image/jpeg"
        self.send_header("Content-Type", content_type)
        self.end_headers()
        if self.path == "/stream":
            self.wfile.write(FRAME)
            self.server.finish_stream.wait(timeout=5)


class StreamTest(unittest.TestCase):
    def start_server(self, server):
        thread = threading.Thread(target=server.serve_forever, daemon=True)
        thread.start()
        self.addCleanup(server.server_close)
        self.addCleanup(thread.join)
        self.addCleanup(server.shutdown)
        return server

    def connect(self, source):
        camera = self.start_server(ThreadingHTTPServer(("127.0.0.1", 0), CameraHandler))
        camera.finish_stream = threading.Event()
        self.addCleanup(camera.finish_stream.set)
        backend = self.start_server(RoboDriveServer(
            ("127.0.0.1", 0), f"http://127.0.0.1:{camera.server_port}{source}",
        ))
        return backend, self.client(backend)

    def client(self, server):
        connection = HTTPConnection("127.0.0.1", server.server_port, timeout=2)
        self.addCleanup(connection.close)
        return connection

    def test_stream_preserves_boundary_and_serves_health_concurrently(self):
        backend, viewer = self.connect("/stream")
        viewer.request("GET", "/api/stream.mjpg?attempt=1")
        with viewer.getresponse() as stream:
            self.assertEqual(stream.status, 200)
            self.assertEqual(stream.getheader("Content-Type"), CONTENT_TYPE)
            self.assertEqual(stream.getheader("Cache-Control"), "no-store")
            self.assertEqual(stream.read(len(FRAME)), FRAME)

            health_client = self.client(backend)
            health_client.request("GET", "/")
            with health_client.getresponse() as health:
                self.assertEqual(health.status, 200)
                self.assertEqual(health.read(), b"OK")

    def test_reports_camera_service_unavailable(self):
        _, viewer = self.connect("/offline")
        viewer.request("GET", "/api/stream.mjpg")
        with viewer.getresponse() as response:
            self.assertEqual(response.status, 503)

    def test_rejects_single_image_as_stream(self):
        _, viewer = self.connect("/snapshot")
        viewer.request("GET", "/api/stream.mjpg")
        with viewer.getresponse() as response:
            self.assertEqual(response.status, 502)


if __name__ == "__main__":
    unittest.main()
