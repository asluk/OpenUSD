# Copyright 2026 NVIDIA Corporation
# Licensed under the terms in LICENSE.txt at https://openusd.org/license.

"""Run with Python 3 to view the overlay. Close with Ctrl+C."""

from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
import sys
import webbrowser

ROOT = Path(__file__).resolve().parent
FILES = {
    "/": ("index.html", "text/html; charset=utf-8"),
    "/original.bin": ("original.bin", "application/octet-stream"),
    "/shifted.bin": ("shifted.bin", "application/octet-stream"),
}


class MapHandler(BaseHTTPRequestHandler):
    def do_GET(self):
        if self.path not in FILES:
            return self.send_error(404)
        name, mime = FILES[self.path]
        folder = ROOT if name == "index.html" else Path(sys.argv[1])
        payload = (folder / name).read_bytes()
        self.send_response(200)
        self.send_header("Content-Type", mime)
        self.send_header("Content-Length", str(len(payload)))
        self.end_headers()
        self.wfile.write(payload)


if __name__ == "__main__":
    with ThreadingHTTPServer(
        ("127.0.0.1", 8079 if "--headless" in sys.argv else 0), MapHandler
    ) as server:
        url = f"http://127.0.0.1:{server.server_port}/"
        print("Utrecht Centraal", url, "  Press Ctrl+C to stop.")
        if "--headless" not in sys.argv:
            webbrowser.open(url)
        try:
            server.serve_forever()
        except KeyboardInterrupt:
            pass
