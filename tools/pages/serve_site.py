"""Local static server for the Pages site, used by the end-to-end tests (spec 10.4).

  python tools/pages/serve_site.py --root DIR --base /FMEA-Genco/try/ --port 8765 --log FILE [--faults FILE]

Serves GET and HEAD under --base only. The faults file is read on every request: a line
``<name>`` makes any path ending in ``/<name>`` answer 404 (no-store); a line
``corrupt <name>`` serves that file with the byte at CORRUPT_OFFSET changed (status 200,
no-store). One JSON line per request goes to --log; bodies and headers are never logged.
"""

from __future__ import annotations

import argparse
import importlib.util
import json
import sys
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import unquote, urlsplit

HERE = Path(__file__).resolve().parent

MIME = {
    ".html": "text/html; charset=utf-8",
    ".js": "text/javascript; charset=utf-8",
    ".mjs": "text/javascript; charset=utf-8",
    ".css": "text/css; charset=utf-8",
    ".json": "application/json",
    ".wasm": "application/wasm",
    ".zip": "application/zip",
    ".whl": "application/octet-stream",
    ".png": "image/png",
    ".svg": "image/svg+xml",
    ".woff2": "font/woff2",
    ".txt": "text/plain; charset=utf-8",
}

# The byte a ``corrupt <name>`` line XORs with 0xff. In a zip or wheel, offset 10 is the low
# byte of the first local file header's last-modified time, which unpacking never reads, so
# only a fingerprint check of the whole file can notice the change. A file of 10 bytes or
# fewer has no such byte and is served unchanged.
CORRUPT_OFFSET = 10


def _load_guard():
    spec = importlib.util.spec_from_file_location("serve_site_guard", HERE / "check_data_guard.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def read_faults(faults: Path | None) -> tuple[set[str], set[str]]:
    """(names answering 404, names served corrupted)."""
    missing: set[str] = set()
    corrupt: set[str] = set()
    if faults is None:
        return missing, corrupt
    try:
        text = faults.read_text(encoding="utf-8")
    except OSError:
        return missing, corrupt
    for raw in text.splitlines():
        line = raw.strip()
        if not line:
            continue
        if line.startswith("corrupt "):
            name = line[len("corrupt "):].strip()
            if name:
                corrupt.add(name)
        else:
            missing.add(line)
    return missing, corrupt


def make_server(root: Path, base: str, port: int, log: Path, faults: Path | None) -> ThreadingHTTPServer:
    root = Path(root).resolve()
    lock = threading.Lock()
    log_file = open(log, "a", encoding="utf-8")

    class Handler(BaseHTTPRequestHandler):
        protocol_version = "HTTP/1.1"
        server_version = "FmeaPagesTest"

        def log_message(self, *args):  # no console noise
            pass

        def _record(self, status: int) -> None:
            line = json.dumps({
                "method": getattr(self, "command", None) or "",
                "path": getattr(self, "path", "") or "",
                "status": status,
            })
            with lock:
                log_file.write(line + "\n")
                log_file.flush()

        def _send(self, status: int, body: bytes = b"", headers: dict[str, str] | None = None) -> None:
            self._record(status)
            self.send_response(status)
            for key, value in (headers or {}).items():
                self.send_header(key, value)
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            if self.command != "HEAD":
                self.wfile.write(body)

        def send_error(self, code, message=None, explain=None):
            # Errors raised by the base class (400, 414, 431, ...) are logged as well.
            self._record(code)
            self.close_connection = True
            super().send_error(code, message, explain)

        def __getattr__(self, name):
            # Every method name (fetch() allows any token) goes through _serve.
            if name.startswith("do_"):
                return self._serve
            raise AttributeError(name)

        def _not_found(self) -> None:
            self._send(404, b"", {"Cache-Control": "no-store"})

        def _serve(self) -> None:
            if self.command not in ("GET", "HEAD"):
                # The body, if any, is not read: close so it is never parsed as a request.
                self.close_connection = True
                self._send(405, b"", {"Allow": "GET, HEAD", "Connection": "close"})
                return
            path = unquote(urlsplit(self.path).path)
            if not path.startswith(base):
                self._not_found()
                return
            rel = path[len(base):]
            target = (root / rel).resolve()
            if target != root and root not in target.parents:
                self._not_found()
                return
            if target.is_dir():
                target = target / "index.html"
            if not target.is_file():
                self._not_found()
                return
            missing, corrupt = read_faults(faults)
            if any(path.endswith("/" + name) for name in missing):
                self._not_found()
                return
            data = target.read_bytes()
            headers = {
                "Content-Type": MIME.get(target.suffix.lower(), "application/octet-stream"),
                "Cache-Control": "max-age=600",
            }
            if any(path.endswith("/" + name) for name in corrupt):
                headers["Cache-Control"] = "no-store"
                if len(data) > CORRUPT_OFFSET:
                    at = CORRUPT_OFFSET
                    data = data[:at] + bytes([data[at] ^ 0xFF]) + data[at + 1:]
            self._send(200, data, headers)

    server = ThreadingHTTPServer(("127.0.0.1", port), Handler)
    server.daemon_threads = True
    original_close = server.server_close

    def server_close():
        original_close()
        log_file.close()

    server.server_close = server_close
    return server


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="serve_site.py", description=__doc__.splitlines()[0])
    parser.add_argument("--root", type=Path, required=True)
    parser.add_argument("--base", required=True)
    parser.add_argument("--port", type=int, required=True)
    parser.add_argument("--log", type=Path, required=True)
    parser.add_argument("--faults", type=Path, default=None)
    args = parser.parse_args(argv)
    guard = _load_guard()
    guard.output_dir(str(args.log.resolve().parent))
    log = args.log.resolve()
    root = args.root.resolve()
    if log == root or root in log.parents:
        print(f"Refusing to write the log inside the served folder: {log}", file=sys.stderr)
        return 2
    server = make_server(root, args.base, args.port, log, args.faults)
    print(f"Serving {root} at http://127.0.0.1:{server.server_address[1]}{args.base}", flush=True)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        server.server_close()
    return 0


if __name__ == "__main__":
    sys.exit(main())
