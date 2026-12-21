import json
import threading
import unittest
from http.client import HTTPConnection
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

from drive import Drive
from server import RoboDriveServer


CONTENT_TYPE = "multipart/x-mixed-replace; boundary=camera-frame"
JPEG = b"\xff\xd8example-frame\xff\xd9"
PART = b"--camera-frame\r\nContent-Type: image/jpeg\r\n"
FRAME = PART + b"\r\n" + JPEG + b"\r\n"
SIZED_FRAME = PART + f"Content-Length: {len(JPEG)}\r\n\r\n".encode() + JPEG


class CameraHandler(BaseHTTPRequestHandler):
    def do_GET(self):
        if self.path == "/offline":
            self.send_error(503)
            return

        self.send_response(200)
        if self.path == "/masterpi":
            content_type = "multipart/x-mixed-replace; boundary=--camera-frame"
        elif self.path in ("/stream", "/sized", "/unsized", "/truncated"):
            content_type = CONTENT_TYPE
        else:
            content_type = "image/jpeg"
        self.send_header("Content-Type", content_type)
        self.end_headers()
        if self.path == "/stream":
            self.wfile.write(FRAME)
            self.server.finish_stream.wait(timeout=5)
        elif self.path == "/sized":
            self.wfile.write(SIZED_FRAME)
            self.server.finish_stream.wait(timeout=5)
        elif self.path == "/masterpi":
            self.wfile.write(SIZED_FRAME + SIZED_FRAME)
        elif self.path == "/unsized":
            self.wfile.write(FRAME + FRAME)
        elif self.path == "/truncated":
            self.wfile.write(SIZED_FRAME[:-2])


class ServerTest(unittest.TestCase):
    def start_server(self, server):
        thread = threading.Thread(target=server.serve_forever, daemon=True)
        thread.start()
        self.addCleanup(server.server_close)
        self.addCleanup(thread.join)
        self.addCleanup(server.shutdown)
        return server

    def connect(self, source, **options):
        camera = self.start_server(ThreadingHTTPServer(("127.0.0.1", 0), CameraHandler))
        camera.finish_stream = threading.Event()
        self.addCleanup(camera.finish_stream.set)
        backend = self.start_server(RoboDriveServer(
            ("127.0.0.1", 0), f"http://127.0.0.1:{camera.server_port}{source}", **options,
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

    def test_reads_a_complete_jpeg_with_or_without_part_length(self):
        for source in ("/sized", "/unsized", "/masterpi"):
            with self.subTest(source=source):
                _, viewer = self.connect(source)
                viewer.request("GET", "/api/camera.jpg")
                with viewer.getresponse() as response:
                    self.assertEqual(response.status, 200)
                    self.assertEqual(response.getheader("Content-Type"), "image/jpeg")
                    self.assertEqual(response.getheader("Cache-Control"), "no-store")
                    self.assertEqual(response.read(), JPEG)

    def test_rejects_incomplete_jpeg(self):
        _, viewer = self.connect("/truncated")
        viewer.request("GET", "/api/camera.jpg")
        with viewer.getresponse() as response:
            self.assertEqual(response.status, 502)

    def test_drive_requires_key_and_allowed_origin_then_stops_when_input_expires(self):
        calls = []
        stopped = threading.Event()

        def apply_motion(throttle, steering):
            calls.append((throttle, steering))
            if (throttle, steering) == (0, 0):
                stopped.set()

        drive = Drive(apply_motion)
        self.addCleanup(drive.close)
        _, client = self.connect("/offline", drive=drive, drive_key="test-key")
        headers = {"X-RoboDrive-Key": "test-key", "Origin": "http://localhost:8081",
                   "Content-Type": "application/json"}
        valid = '{"throttle":1,"steering":-1}'

        def check(method, path, status, body=None, request_headers=None):
            client.request(method, path, body=body, headers=request_headers or {})
            with client.getresponse() as response:
                self.assertEqual(response.status, status)
                return response.getheaders(), response.read()

        self.assertEqual(json.loads(check("GET", "/api/status", 200)[1]), {"driveReady": False})
        self.assertEqual(json.loads(check("GET", "/api/status", 200, request_headers=headers)[1]),
                         {"driveReady": True})
        options, _ = check("OPTIONS", "/api/drive", 204, request_headers=headers)
        self.assertEqual(dict(options)["Access-Control-Allow-Origin"], headers["Origin"])
        check("POST", "/api/drive", 403, valid)
        check("POST", "/api/drive", 403, valid, {**headers, "Origin": "http://example.com"})
        check("POST", "/api/drive", 400, '{"throttle":true,"steering":0}', headers)
        self.assertEqual(calls, [(0, 0)])

        stopped.clear()
        check("POST", "/api/drive", 204, valid, headers)
        self.assertTrue(stopped.wait(1))
        self.assertEqual(calls, [(0, 0), (1, -1), (0, 0)])

        check("POST", "/api/drive", 204, valid, headers)
        check("POST", "/api/drive", 204, '{"throttle":0,"steering":0}', headers)
        self.assertEqual(calls[-2:], [(1, -1), (0, 0)])


if __name__ == "__main__":
    unittest.main()
