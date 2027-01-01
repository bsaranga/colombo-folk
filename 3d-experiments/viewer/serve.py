#!/usr/bin/env python3
"""Serves the viewer at http://localhost:8770. With --lan, also to phones on the same network.

The stock `python3 -m http.server` drops connections when a page asks for many files at once.
"""
import sys
from functools import partial
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path


class Server(ThreadingHTTPServer):
    request_queue_size = 256


class Files(SimpleHTTPRequestHandler):
    extensions_map = {**SimpleHTTPRequestHandler.extensions_map, ".js": "text/javascript", ".glb": "model/gltf-binary", ".webp": "image/webp", ".avif": "image/avif"}

    def end_headers(self):
        self.send_header("Cache-Control", "no-cache")
        super().end_headers()

    def log_message(self, *args):
        pass


host = "0.0.0.0" if "--lan" in sys.argv else "127.0.0.1"
print("http://localhost:8770")
Server((host, 8770), partial(Files, directory=str(Path(__file__).resolve().parent))).serve_forever()
