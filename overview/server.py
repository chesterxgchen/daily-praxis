"""Loopback-only front end. Worker-specific requests travel over private Unix sockets."""

import argparse
from concurrent.futures import ThreadPoolExecutor
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
from pathlib import Path
import socket

from worker import MAX_SIZE, QUEUE

WEB = Path(__file__).resolve().parent
FILES = {
    "/": ("index.html", "text/html"),
    "/app.js": ("app.js", "text/javascript"),
    "/style.css": ("style.css", "text/css"),
}


def request(q, msg):
    try:
        with socket.socket(socket.AF_UNIX, socket.SOCK_STREAM) as conn:
            conn.settimeout(185 if msg.get("op") == "ask" else 12)
            conn.connect(f"/channels/{q}/worker.sock")
            conn.sendall(json.dumps(msg, ensure_ascii=False).encode() + b"\n")
            with conn.makefile("rb") as stream:
                return json.loads(stream.readline(MAX_SIZE + 1024 * 1024))
    except (OSError, ValueError):
        return {"error": "Worker unavailable."}


class Server(BaseHTTPRequestHandler):
    def log_message(self, *args):
        pass

    def send(self, status, content, content_type="application/json"):
        if not isinstance(content, bytes):
            content = json.dumps(content, ensure_ascii=False).encode()
        self.send_response(status)
        self.send_header("Content-Type", content_type + "; charset=utf-8")
        self.send_header("Content-Length", str(len(content)))
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("Referrer-Policy", "no-referrer")
        self.send_header(
            "Content-Security-Policy",
            "default-src 'none'; script-src 'self'; style-src 'self'; img-src 'self' data:; connect-src 'self'; frame-ancestors 'none'; base-uri 'none'; form-action 'none'",
        )
        self.end_headers()
        self.wfile.write(content)

    def allowed(self):
        host = self.headers.get("Host", "")
        return (
            host in self.server.hosts
            and self.headers.get("Origin") in (None, "http://" + host)
            and self.headers.get("Sec-Fetch-Site", "none") in ("none", "same-origin")
        )

    def do_GET(self):
        path = self.path.partition("?")[0]
        # A link can open the public page shell. Data still requires a local origin.
        nav = (
            path == "/"
            and self.headers.get("Host") in self.server.hosts
            and self.headers.get("Sec-Fetch-Mode") == "navigate"
        )
        if not self.allowed() and not nav:
            return self.send(403, {})
        if path in FILES:
            name, mime = FILES[path]
            return self.send(200, (WEB / name).read_bytes(), mime)
        if path == "/api/work":
            queues = self.server.queues
            data = {"op": "summary"}
            with ThreadPoolExecutor(3) as pool:
                rows = dict(zip(queues, pool.map(lambda q: request(q, data), queues)))
            return self.send(200, rows)
        self.send(404, {})

    def do_POST(self):
        if (
            not self.allowed()
            or self.headers.get("Origin") != "http://" + self.headers.get("Host", "")
            or self.headers.get("Content-Type") != "application/json"
            or self.headers.get("X-Praxis") != "local"
        ):
            return self.send(403, {})
        try:
            length = int(self.headers.get("Content-Length", "0"))
            if not 1 <= length <= 32768 or self.path != "/api/action":
                raise ValueError
            data = json.loads(self.rfile.read(length))
            if not isinstance(data, dict) or data.get("op") not in (
                "ask",
                "detail",
                "decision",
            ):
                raise ValueError
            queue = data.pop("queue")
            if queue not in self.server.queues:
                raise ValueError
            result = request(queue, data)
        except (KeyError, ValueError, TypeError):
            return self.send(400, {"error": "Invalid request."})
        self.send(409 if "error" in result else 200, result)


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--queues", nargs="+", required=True)
    parser.add_argument("--port", type=int, default=8765, help="Published loopback port")
    args = parser.parse_args()
    if not all(QUEUE.fullmatch(q) for q in args.queues) or not 1 <= args.port <= 65535:
        parser.error("Invalid queue or port.")
    with ThreadingHTTPServer(("0.0.0.0", 8080), Server) as server:
        server.queues = args.queues
        server.hosts = {f"{host}:{args.port}" for host in ("localhost", "127.0.0.1")}
        server.serve_forever()
