# -*- coding: utf-8 -*-
"""A tiny local web server for download tests: serves bytes with Range support and optional x-linked-etag, plus JSON."""
import hashlib
import json
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer


class Site:
    def __init__(self):
        self.files = {}            # path -> bytes
        self.json = {}             # path -> object
        self.etag = {}             # path -> sha256 to send as x-linked-etag
        self.hits = []
        self.fail_first = {}       # path -> number of times to cut the connection after some bytes
        self.slow = 0.0
        site = self

        class H(BaseHTTPRequestHandler):
            def log_message(self, *a):
                pass

            def do_GET(self):
                site.hits.append((self.path, self.headers.get("Range")))
                if self.path in site.json:
                    body = json.dumps(site.json[self.path]).encode()
                    self.send_response(200); self.send_header("Content-Type", "application/json"); self.send_header("Content-Length", str(len(body))); self.end_headers()
                    self.wfile.write(body); return
                data = site.files.get(self.path)
                if data is None:
                    self.send_response(404); self.end_headers(); return
                start, code = 0, 200
                rng = self.headers.get("Range")
                if rng and rng.startswith("bytes="):
                    start = int(rng[6:].split("-")[0]); code = 206
                    if start >= len(data):
                        self.send_response(416); self.end_headers(); return
                chunk = data[start:]
                self.send_response(code)
                self.send_header("Content-Length", str(len(chunk)))
                if self.path in site.etag:
                    self.send_header("x-linked-etag", '"%s"' % site.etag[self.path])
                self.end_headers()
                cut = site.fail_first.get(self.path, 0)
                if cut and start == 0:
                    site.fail_first[self.path] = cut - 1
                    self.wfile.write(chunk[: len(chunk) // 2]); self.wfile.flush()
                    self.connection.close(); return
                self.wfile.write(chunk)

        self.server = ThreadingHTTPServer(("127.0.0.1", 0), H)
        self.port = self.server.server_address[1]
        self.thread = threading.Thread(target=self.server.serve_forever, daemon=True)
        self.thread.start()

    @property
    def base(self):
        return f"http://127.0.0.1:{self.port}"

    def add(self, path, data: bytes, etag=True):
        self.files[path] = data
        if etag:
            self.etag[path] = hashlib.sha256(data).hexdigest()

    def close(self):
        self.server.shutdown()
        self.server.server_close()
