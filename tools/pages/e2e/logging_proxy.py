"""Logging proxy for the end-to-end tests (spec 10.4): refuses every request and logs its host.

  python tools/pages/e2e/logging_proxy.py --port 8766 --log FILE

Every request (CONNECT, or an absolute URI) is answered 403 with an empty body and logged as
one JSON line ``{"method", "host"}``. Nothing is ever forwarded.
"""

from __future__ import annotations

import argparse
import importlib.util
import json
import sys
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import urlsplit

HERE = Path(__file__).resolve().parent


def _load_guard():
    spec = importlib.util.spec_from_file_location(
        "logging_proxy_guard", HERE.parent / "check_data_guard.py"
    )
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def make_proxy(port: int, log: Path) -> ThreadingHTTPServer:
    lock = threading.Lock()
    log_file = open(log, "a", encoding="utf-8")

    class Handler(BaseHTTPRequestHandler):
        protocol_version = "HTTP/1.1"

        def log_message(self, *args):
            pass

        def _refuse(self) -> None:
            if self.command == "CONNECT":
                host = self.path.rpartition(":")[0] or self.path
            else:
                host = urlsplit(self.path).hostname or ""
            line = json.dumps({"method": self.command, "host": host})
            with lock:
                log_file.write(line + "\n")
                log_file.flush()
            self.send_response(403)
            self.send_header("Content-Length", "0")
            self.send_header("Connection", "close")
            self.end_headers()
            self.close_connection = True

        do_CONNECT = do_GET = do_HEAD = do_POST = do_PUT = do_DELETE = do_OPTIONS = _refuse

    server = ThreadingHTTPServer(("127.0.0.1", port), Handler)
    server.daemon_threads = True
    original_close = server.server_close

    def server_close():
        original_close()
        log_file.close()

    server.server_close = server_close
    return server


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="logging_proxy.py", description=__doc__.splitlines()[0])
    parser.add_argument("--port", type=int, required=True)
    parser.add_argument("--log", type=Path, required=True)
    args = parser.parse_args(argv)
    _load_guard().output_dir(str(args.log.resolve().parent))
    server = make_proxy(args.port, args.log.resolve())
    print(f"Refusing every request on 127.0.0.1:{server.server_address[1]}", flush=True)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        server.server_close()
    return 0


if __name__ == "__main__":
    sys.exit(main())
