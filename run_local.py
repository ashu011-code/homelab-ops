#!/usr/bin/env python3
"""
Local development server launcher for NetPulse Home Lab Ops.
Uses persistent SQLite at data/homelab.db and a background 4s telemetry loop.
(Named run_local.py so Vercel cleanly uses api/index.py without entrypoint conflict.)
"""
import os
from http.server import ThreadingHTTPServer

from backend.db import DB_PATH
from backend.monitor import start_monitor, stop_monitor
from backend.seed import seed_if_empty
from backend.server import LabOpsHandler


def main() -> None:
    host = os.environ.get("HOMELAB_HOST", "127.0.0.1")
    port = int(os.environ.get("HOMELAB_PORT", "8080"))

    seed_if_empty()
    start_monitor()

    server = ThreadingHTTPServer((host, port), LabOpsHandler)
    print("=" * 60)
    print("  NetPulse Home Lab Ops Portal running!")
    print(f"  URL : http://{host}:{port}")
    print(f"  DB  : {DB_PATH}")
    print("  Stop: Ctrl+C")
    print("=" * 60)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("\nShutting down NetPulse Home Lab Ops...")
    finally:
        stop_monitor()
        server.server_close()


if __name__ == "__main__":
    main()
