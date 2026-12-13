"""Serves the drawing pad to the tablet and saves every picture it sends into this folder.

Run on the Mac:   python3 receiver.py        (or: python3 receiver.py 8080 for another port)
On the tablet:    open the address it prints, on the same Wi-Fi or hotspot.
"""
import json
import re
import socket
import sys
from datetime import datetime
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

HERE = Path(__file__).resolve().parent
PAD = HERE / "drawing-pad.html"
PORT = int(sys.argv[1]) if len(sys.argv) > 1 else 8000
MAX_BYTES = 2_000_000
ROW = re.compile(r"^\d+(\.\d+)?,\d+(\.\d+)?,[01]$")


def lan_ip():
    s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    try:
        s.connect(("10.255.255.255", 1))
        return s.getsockname()[0]
    except OSError:
        return "127.0.0.1"
    finally:
        s.close()


def is_drawing(text):
    lines = [line.strip() for line in text.strip().splitlines()]
    return len(lines) > 1 and lines[0] == "x,y,pen" and all(ROW.match(line) for line in lines[1:])


def free_name():
    stem = "robot-drawing-" + datetime.now().strftime("%Y-%m-%d-%H%M%S")
    path, n = HERE / f"{stem}.csv", 2
    while path.exists():
        path, n = HERE / f"{stem}-{n}.csv", n + 1
    return path


class Handler(BaseHTTPRequestHandler):
    def reply(self, code, body, kind="application/json"):
        data = body if isinstance(body, bytes) else body.encode()
        self.send_response(code)
        self.send_header("Content-Type", kind)
        self.send_header("Content-Length", str(len(data)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(data)

    def do_GET(self):
        if self.path in ("/", "/drawing-pad.html"):
            self.reply(200, PAD.read_bytes(), "text/html; charset=utf-8")
        elif self.path == "/hello":
            self.reply(200, json.dumps({"receiver": True}))
        else:
            self.reply(404, json.dumps({"error": "not found"}))

    def do_POST(self):
        if self.path != "/save":
            return self.reply(404, json.dumps({"error": "not found"}))
        size = int(self.headers.get("Content-Length") or 0)
        if not 0 < size <= MAX_BYTES:
            return self.reply(413, json.dumps({"error": "too big"}))
        text = self.rfile.read(size).decode("utf-8", "replace")
        if not is_drawing(text):
            return self.reply(400, json.dumps({"error": "not a drawing"}))
        path = free_name()
        path.write_text(text.strip() + "\n")
        dots = len(text.strip().splitlines()) - 1
        print(f"Got a drawing: {path.name} ({dots} dots)   ->   plot {path.name}", flush=True)
        self.reply(200, json.dumps({"name": path.name}))

    def log_message(self, *args):
        pass


def main():
    if not PAD.exists():
        sys.exit(f"Can't find {PAD.name} next to receiver.py")
    try:
        server = ThreadingHTTPServer(("0.0.0.0", PORT), Handler)
    except OSError:
        sys.exit(f"Port {PORT} is busy. Try: python3 receiver.py 8080")
    print(f"On the tablet, open:  http://{lan_ip()}:{PORT}")
    print(f"Drawings will be saved in {HERE}")
    print("Ctrl+C to stop.", flush=True)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print()


if __name__ == "__main__":
    main()
