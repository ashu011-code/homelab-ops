import random
import re
import socket
import subprocess
import sys
import threading
import time
import urllib.request
from .db import execute, execute_many, now_iso, query_all, query_one


_stop_event = threading.Event()
_monitor_thread = None


def _clamp(val: float, lo: float, hi: float) -> float:
    return max(lo, min(hi, round(val, 2)))


def _ensure_alert(device_id: str, severity: str, title: str, message: str, metric: str) -> None:
    existing = query_one(
        "SELECT id FROM alerts WHERE device_id = ? AND title = ? AND status IN ('active', 'acknowledged')",
        (device_id, title),
    )
    ts = now_iso()
    if existing:
        execute("UPDATE alerts SET message = ?, metric = ?, updated_at = ? WHERE id = ?", (message, metric, ts, existing["id"]))
    else:
        execute(
            """INSERT INTO alerts (device_id, severity, title, message, metric, status, created_at, updated_at)
               VALUES (?, ?, ?, ?, ?, 'active', ?, ?)""",
            (device_id, severity, title, message, metric, ts, ts),
        )


def _auto_resolve_fault_alerts(device_id: str) -> None:
    ts = now_iso()
    execute(
        """UPDATE alerts SET status = 'resolved', updated_at = ?
           WHERE device_id = ? AND status = 'active'
           AND title IN ('Device Unreachable (Link Down)', 'High Packet Loss Detected', 'High Latency Warning', 'Critical CPU Utilization', 'Disk Nearly Full')""",
        (ts, device_id),
    )


def sample_all_devices() -> None:
    devices = query_all("SELECT * FROM devices")
    ts = now_iso()
    updates = []
    hist_rows = []

    for d in devices:
        fault = d.get("fault_mode") or "none"
        cpu = float(d["cpu_pct"])
        ram = float(d["ram_pct"])
        disk = float(d["disk_pct"])
        temp = float(d["temp_c"])
        lat = float(d["latency_ms"])
        loss = float(d["packet_loss"])
        rx = float(d["rx_mbps"])
        tx = float(d["tx_mbps"])
        uptime_sec = int(d["uptime_seconds"])
        uptime_pct = float(d["uptime_pct"])
        status = "online"

        if fault == "down":
            status = "offline"
            lat = 0.0
            loss = 100.0
            rx = 0.0
            tx = 0.0
            uptime_pct = _clamp(uptime_pct - 0.04, 80.0, 100.0)
            _ensure_alert(d["id"], "critical", "Device Unreachable (Link Down)",
                          f"{d['display_name']} ({d['ip_address']}) failed 3 consecutive health checks (100% packet loss).",
                          "packet_loss=100%")
        elif fault == "high_latency":
            status = "warning"
            lat = _clamp(random.uniform(145.0, 310.0), 120.0, 500.0)
            loss = _clamp(random.uniform(2.0, 12.0), 0.0, 100.0)
            rx = _clamp(max(0.4, rx + random.uniform(-3.0, 3.0)), 0.1, 980.0)
            tx = _clamp(max(0.4, tx + random.uniform(-2.0, 2.0)), 0.1, 980.0)
            uptime_sec += 4
            _ensure_alert(d["id"], "warning", "High Latency Warning",
                          f"{d['display_name']} ({d['ip_address']}) RTT spiked to {lat} ms (loss {loss}%).",
                          f"latency_ms={lat}ms")
        elif fault == "packet_loss":
            status = "warning"
            lat = _clamp(random.uniform(25.0, 95.0), 10.0, 150.0)
            loss = _clamp(random.uniform(18.0, 48.0), 10.0, 90.0)
            rx = _clamp(max(0.2, rx * random.uniform(0.7, 1.1)), 0.1, 980.0)
            tx = _clamp(max(0.2, tx * random.uniform(0.7, 1.1)), 0.1, 980.0)
            uptime_sec += 4
            _ensure_alert(d["id"], "warning", "High Packet Loss Detected",
                          f"{d['display_name']} ({d['ip_address']}) is dropping {loss}% of ICMP frames.",
                          f"packet_loss={loss}%")
        elif fault == "high_cpu":
            status = "warning"
            cpu = _clamp(random.uniform(91.0, 99.2), 88.0, 99.9)
            ram = _clamp(ram + random.uniform(-1.0, 2.2), 15.0, 97.0)
            temp = _clamp(random.uniform(76.0, 89.0), 70.0, 96.0)
            lat = _clamp(max(0.4, lat + random.uniform(-0.2, 2.5)), 0.3, 45.0)
            loss = 0.0
            uptime_sec += 4
            _ensure_alert(d["id"], "critical", "Critical CPU Utilization",
                          f"{d['display_name']} CPU pegged at {cpu}% (temp {temp}°C). Investigate runaway process.",
                          f"cpu_pct={cpu}%")
        elif fault == "disk_full":
            status = "warning"
            disk = _clamp(random.uniform(93.5, 98.5), 92.0, 99.5)
            cpu = _clamp(cpu + random.uniform(-2.0, 3.0), 2.0, 90.0)
            uptime_sec += 4
            _ensure_alert(d["id"], "critical", "Disk Nearly Full",
                          f"{d['display_name']} root/pool storage reached {disk}%. Immediate cleanup recommended.",
                          f"disk_pct={disk}%")
        else:
            # Healthy organic baseline drift
            base_lat = 6.4 if d["device_type"] == "modem" else (2.2 if d["device_type"] in ("laptop", "ap") else 0.7)
            cpu = _clamp(cpu + random.uniform(-2.6, 2.6), 2.0, 72.0)
            ram = _clamp(ram + random.uniform(-0.9, 0.9), 10.0, 84.0)
            temp = _clamp(temp + random.uniform(-0.8, 0.8), 28.0, 66.0)
            lat = _clamp(base_lat + random.uniform(-0.2, 1.4), 0.2, 20.0)
            loss = 0.0
            # Keep baseline throughput lively based on device role
            base_bw = 160.0 if d["device_type"] in ("modem", "firewall") else (
                320.0 if d["device_type"] == "switch" else (
                    90.0 if d["device_type"] in ("server", "nas") else 18.0
                )
            )
            rx = _clamp(rx + random.uniform(-base_bw * 0.12, base_bw * 0.12), 0.2, base_bw * 1.9)
            tx = _clamp(tx + random.uniform(-base_bw * 0.08, base_bw * 0.08), 0.2, base_bw * 1.6)
            uptime_sec += 4
            # Preserve TrueNAS seeded warning state while disk >= 78%
            if d["id"] == "truenas-01" and disk >= 78.0:
                status = "warning"
            else:
                status = "online"
            _auto_resolve_fault_alerts(d["id"])

        updates.append((status, cpu, ram, disk, temp, lat, loss, rx, tx, uptime_pct, uptime_sec, ts, d["id"]))
        hist_rows.append((d["id"], ts, lat, loss, rx, tx, cpu, ram, status))

    execute_many(
        """UPDATE devices SET status=?, cpu_pct=?, ram_pct=?, disk_pct=?, temp_c=?,
           latency_ms=?, packet_loss=?, rx_mbps=?, tx_mbps=?, uptime_pct=?, uptime_seconds=?, last_seen=?
           WHERE id=?""",
        updates,
    )
    execute_many(
        """INSERT INTO metrics_history (device_id, ts, latency_ms, packet_loss, rx_mbps, tx_mbps, cpu_pct, ram_pct, status)
           VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)""",
        hist_rows,
    )

    # Keep metrics_history bounded (last 40 samples per device)
    execute(
        """DELETE FROM metrics_history WHERE id NOT IN (
            SELECT id FROM (
                SELECT id, ROW_NUMBER() OVER (PARTITION BY device_id ORDER BY id DESC) AS rn
                FROM metrics_history
            ) WHERE rn <= 40
        )"""
    )


def _loop() -> None:
    while not _stop_event.wait(4.0):
        try:
            sample_all_devices()
        except Exception:
            pass


def start_monitor() -> None:
    global _monitor_thread
    if _monitor_thread and _monitor_thread.is_alive():
        return
    _stop_event.clear()
    _monitor_thread = threading.Thread(target=_loop, daemon=True, name="homelab-monitor")
    _monitor_thread.start()


def stop_monitor() -> None:
    _stop_event.set()


def run_real_probe(host: str, port: int = 80, protocol: str = "tcp", timeout: float = 2.5) -> dict:
    """Execute a genuine TCP/HTTP/ICMP connectivity probe from the local machine."""
    host = (host or "").strip()
    protocol = (protocol or "tcp").lower()
    if not host or not re.match(r"^[a-zA-Z0-9.\-:_]+$", host):
        return {"status": "error", "latency_ms": None, "message": "Invalid host format."}

    t0 = time.perf_counter()
    if protocol == "tcp":
        try:
            p = int(port)
            if not (1 <= p <= 65535):
                return {"status": "error", "latency_ms": None, "message": "Port must be 1..65535."}
            with socket.create_connection((host, p), timeout=timeout):
                ms = round((time.perf_counter() - t0) * 1000, 2)
                return {"status": "up", "latency_ms": ms, "message": f"TCP {host}:{p} accepted connection in {ms} ms."}
        except Exception as e:
            ms = round((time.perf_counter() - t0) * 1000, 2)
            return {"status": "down", "latency_ms": ms, "message": f"TCP {host}:{port} unreachable: {e}"}

    elif protocol in ("http", "https"):
        url = f"{protocol}://{host}" + (f":{port}" if port and int(port) not in (80, 443) else "")
        try:
            req = urllib.request.Request(url, method="GET", headers={"User-Agent": "NetPulse-HomeLab/1.0"})
            with urllib.request.urlopen(req, timeout=timeout) as resp:
                ms = round((time.perf_counter() - t0) * 1000, 2)
                return {"status": "up", "latency_ms": ms, "message": f"HTTP {resp.status} {resp.reason} from {url} in {ms} ms."}
        except Exception as e:
            ms = round((time.perf_counter() - t0) * 1000, 2)
            return {"status": "down", "latency_ms": ms, "message": f"HTTP probe failed for {url}: {e}"}

    elif protocol == "icmp":
        cmd = ["ping", "-n", "1", "-w", str(int(timeout * 1000)), host] if sys.platform.startswith("win") else ["ping", "-c", "1", "-W", str(max(1, int(timeout))), host]
        try:
            res = subprocess.run(cmd, capture_output=True, text=True, timeout=timeout + 2)
            ms = round((time.perf_counter() - t0) * 1000, 2)
            out = (res.stdout or "") + (res.stderr or "")
            m = re.search(r"time[=<]\s*([\d.]+)\s*ms", out, re.I)
            rtt = float(m.group(1)) if m else ms
            if res.returncode == 0:
                return {"status": "up", "latency_ms": rtt, "message": f"ICMP reply from {host} in {rtt} ms."}
            return {"status": "down", "latency_ms": None, "message": f"ICMP timeout / unreachable for {host}."}
        except Exception as e:
            return {"status": "down", "latency_ms": None, "message": f"ICMP probe error: {e}"}

    return {"status": "error", "latency_ms": None, "message": f"Unsupported protocol: {protocol}"}
