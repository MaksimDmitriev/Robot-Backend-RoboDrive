from http.server import BaseHTTPRequestHandler, HTTPServer


class OkHandler(BaseHTTPRequestHandler):
    def send_ok(self):
        body = b"OK"
        self.send_response(200)
        self.send_header("Content-Type", "text/plain; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        if self.command != "HEAD":
            self.wfile.write(body)

    do_GET = send_ok
    do_HEAD = send_ok
    do_POST = send_ok
    do_PUT = send_ok
    do_PATCH = send_ok
    do_DELETE = send_ok
    do_OPTIONS = send_ok


if __name__ == "__main__":
    address = ("127.0.0.1", 8000)
    with HTTPServer(address, OkHandler) as server:
        print(f"Listening on http://{address[0]}:{address[1]}", flush=True)
        try:
            server.serve_forever()
        except KeyboardInterrupt:
            pass
