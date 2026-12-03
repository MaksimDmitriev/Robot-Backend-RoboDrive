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
