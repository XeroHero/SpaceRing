import json
import os
import secrets
import shutil
import subprocess
import sys
import webbrowser
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, urlsplit

from .scan import Scan

STATIC = Path(__file__).parent / "static"
CONTENT_TYPES = {".html": "text/html", ".js": "text/javascript", ".css": "text/css"}


class ApiError(Exception):
    def __init__(self, status: int, message: str):
        super().__init__(message)
        self.status = status


class App:
    def __init__(self):
        # Required on every API call, so other websites can't drive the app via localhost.
        self.token = secrets.token_urlsafe(16)
        self.scan: Scan | None = None

    def places(self, _):
        drives = os.listdrives() if hasattr(os, "listdrives") else ["/"]
        return {"places": [_disk_info(d) for d in drives] + [{"path": str(Path.home())}]}

    def start_scan(self, body):
        path = body.get("path", "")
        if not os.path.isdir(path):
            raise ApiError(400, f"Folder not found: {path}")
        if self.scan:
            self.scan.cancel()
        self.scan = Scan(path).start()
        return {"ok": True}

    def cancel(self, _):
        if self.scan:
            self.scan.cancel()
        self.scan = None
        return {"ok": True}

    def status(self, _):
        scan = self.scan
        if scan is None:
            return {"state": "idle"}
        return {
            "state": "done" if scan.done else "scanning",
            "root": scan.root_path,
            "files": scan.files,
            "bytes": scan.bytes,
            "unreadable": scan.unreadable,
        }

    def view(self, query):
        path = query.get("path", [""])[0]
        view = self._done_scan().view(path)
        if view is None:
            raise ApiError(404, f"Not in this scan: {path}")
        return view

    def reveal(self, body):
        path = body.get("path", "")
        if not self._done_scan().find(path):
            raise ApiError(404, f"Not in this scan: {path}")
        if sys.platform == "win32":
            subprocess.Popen(["explorer", "/select,", path])
        elif sys.platform == "darwin":
            subprocess.Popen(["open", "-R", path])
        else:
            subprocess.Popen(["xdg-open", os.path.dirname(path)])
        return {"ok": True}

    def trash(self, body):
        from send2trash import send2trash

        scan = self._done_scan()
        removed, failed = [], []
        for path in body.get("paths", []):
            try:
                chain = scan.find(path)
                if not chain or len(chain) < 2:
                    raise ValueError("not part of this scan")
                send2trash(path)
                scan.remove(path)
                removed.append(path)
            except Exception as e:
                failed.append({"path": path, "error": str(e)})
        return {"removed": removed, "failed": failed}

    def _done_scan(self) -> Scan:
        if not (self.scan and self.scan.done):
            raise ApiError(409, "No finished scan")
        return self.scan

    def routes(self):
        return {
            ("GET", "/api/places"): self.places,
            ("GET", "/api/status"): self.status,
            ("GET", "/api/view"): self.view,
            ("POST", "/api/scan"): self.start_scan,
            ("POST", "/api/cancel"): self.cancel,
            ("POST", "/api/reveal"): self.reveal,
            ("POST", "/api/trash"): self.trash,
        }


def _disk_info(path: str) -> dict:
    try:
        usage = shutil.disk_usage(path)
        return {"path": path, "total": usage.total, "free": usage.free}
    except OSError:  # e.g. an empty card reader
        return {"path": path}


def make_handler(app: App):
    routes = app.routes()

    class Handler(BaseHTTPRequestHandler):
        def log_message(self, *args):
            pass

        def do_GET(self):
            self._handle("GET")

        def do_POST(self):
            self._handle("POST")

        def _handle(self, method):
            url = urlsplit(self.path)
            if not url.path.startswith("/api/"):
                return self._static(url.path)
            route = routes.get((method, url.path))
            try:
                if route is None:
                    raise ApiError(404, "Unknown endpoint")
                if not secrets.compare_digest(self.headers.get("X-Token", ""), app.token):
                    raise ApiError(403, "Bad token")
                arg = self._json_body() if method == "POST" else parse_qs(url.query)
                self._send(200, json.dumps(route(arg)).encode(), "application/json")
            except ApiError as e:
                self._send(e.status, json.dumps({"error": str(e)}).encode(), "application/json")

        def _json_body(self):
            length = int(self.headers.get("Content-Length") or 0)
            return json.loads(self.rfile.read(length) or b"{}")

        def _static(self, path):
            file = STATIC / (path.lstrip("/") or "index.html")
            if file.parent != STATIC or not file.is_file():
                return self._send(404, b"Not found", "text/plain")
            self._send(200, file.read_bytes(), CONTENT_TYPES.get(file.suffix, "text/plain"))

        def _send(self, status, body, content_type):
            self.send_response(status)
            self.send_header("Content-Type", f"{content_type}; charset=utf-8")
            self.send_header("Content-Length", str(len(body)))
            self.send_header("Cache-Control", "no-store")
            self.end_headers()
            self.wfile.write(body)

    return Handler


def main():
    app = App()
    if len(sys.argv) > 1:
        app.start_scan({"path": sys.argv[1]})
    server = ThreadingHTTPServer(("127.0.0.1", 0), make_handler(app))
    url = f"http://127.0.0.1:{server.server_port}/#{app.token}"
    print(f"SpaceRing is running at {url}\nClose this window to quit.")
    webbrowser.open(url)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
