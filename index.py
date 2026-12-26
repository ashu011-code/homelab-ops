"""
Vercel Serverless Entrypoint for NetPulse Home Lab Ops.
Handles all /api/* requests with zero external dependencies.
Uses /tmp/homelab.db (auto-seeded on cold start) and on-demand telemetry sampling.
"""
import os
import sys
import time

ROOT_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if ROOT_DIR not in sys.path:
    sys.path.insert(0, ROOT_DIR)

os.environ.setdefault("VERCEL", "1")

from backend.db import DB_PATH  # noqa: E402
from backend.monitor import sample_all_devices  # noqa: E402
from backend.seed import seed_if_empty  # noqa: E402
from backend.server import LabOpsHandler  # noqa: E402

_last_sample_ts = 0.0
_SAMPLE_INTERVAL_SEC = 4.0


def _ensure_ready(tick_telemetry: bool = False) -> None:
    global _last_sample_ts
    seed_if_empty()
    if tick_telemetry and (time.time() - _last_sample_ts) >= _SAMPLE_INTERVAL_SEC:
        try:
            sample_all_devices()
            _last_sample_ts = time.time()
        except Exception:
            pass


_ensure_ready(tick_telemetry=False)


class handler(LabOpsHandler):
    def _should_tick(self) -> bool:
        p = self.path.split("?", 1)[0]
        return p in ("/api/overview", "/api/devices", "/api/metrics/aggregate")

    def do_GET(self) -> None:
        _ensure_ready(tick_telemetry=self._should_tick())
        super().do_GET()

    def do_POST(self) -> None:
        _ensure_ready(tick_telemetry=False)
        super().do_POST()

    def do_PUT(self) -> None:
        _ensure_ready(tick_telemetry=False)
        super().do_PUT()

    def do_DELETE(self) -> None:
        _ensure_ready(tick_telemetry=False)
        super().do_DELETE()
