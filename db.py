import json
import os
import sqlite3
import tempfile
import threading
from datetime import datetime, timezone

BASE_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
IS_SERVERLESS = bool(os.environ.get("VERCEL") or os.environ.get("AWS_LAMBDA_FUNCTION_NAME"))
DATA_DIR = tempfile.gettempdir() if IS_SERVERLESS else os.path.join(BASE_DIR, "data")
DB_PATH = os.path.join(DATA_DIR, "homelab.db")

_db_lock = threading.RLock()


def now_iso() -> str:
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat()


def get_conn() -> sqlite3.Connection:
    os.makedirs(DATA_DIR, exist_ok=True)
    conn = sqlite3.connect(DB_PATH, check_same_thread=False, timeout=15)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA journal_mode=WAL;")
    conn.execute("PRAGMA foreign_keys=ON;")
    return conn


def init_schema() -> None:
    with _db_lock:
        conn = get_conn()
        try:
            conn.executescript(
                """
                CREATE TABLE IF NOT EXISTS vlans (
                    id INTEGER PRIMARY KEY,
                    name TEXT NOT NULL,
                    subnet TEXT NOT NULL,
                    gateway TEXT NOT NULL,
                    dhcp_range TEXT NOT NULL,
                    dns_server TEXT NOT NULL,
                    purpose TEXT NOT NULL,
                    isolation TEXT NOT NULL,
                    color TEXT NOT NULL DEFAULT '#38bdf8'
                );

                CREATE TABLE IF NOT EXISTS devices (
                    id TEXT PRIMARY KEY,
                    hostname TEXT NOT NULL UNIQUE,
                    display_name TEXT NOT NULL,
                    device_type TEXT NOT NULL,
                    role TEXT NOT NULL,
                    vendor_model TEXT NOT NULL,
                    os_firmware TEXT NOT NULL,
                    ip_address TEXT NOT NULL,
                    subnet_mask TEXT NOT NULL,
                    gateway TEXT NOT NULL,
                    dns_servers TEXT NOT NULL,
                    vlan_id INTEGER REFERENCES vlans(id) ON DELETE SET NULL,
                    mac_address TEXT NOT NULL,
                    uplink_device_id TEXT,
                    uplink_port TEXT NOT NULL DEFAULT '',
                    location TEXT NOT NULL DEFAULT 'Main Rack',
                    status TEXT NOT NULL DEFAULT 'online',
                    fault_mode TEXT NOT NULL DEFAULT 'none',
                    cpu_pct REAL NOT NULL DEFAULT 10.0,
                    ram_pct REAL NOT NULL DEFAULT 25.0,
                    disk_pct REAL NOT NULL DEFAULT 30.0,
                    temp_c REAL NOT NULL DEFAULT 38.0,
                    latency_ms REAL NOT NULL DEFAULT 1.2,
                    packet_loss REAL NOT NULL DEFAULT 0.0,
                    rx_mbps REAL NOT NULL DEFAULT 4.5,
                    tx_mbps REAL NOT NULL DEFAULT 2.1,
                    uptime_pct REAL NOT NULL DEFAULT 99.98,
                    uptime_seconds INTEGER NOT NULL DEFAULT 864000,
                    specs_json TEXT NOT NULL DEFAULT '{}',
                    services_json TEXT NOT NULL DEFAULT '[]',
                    interfaces_json TEXT NOT NULL DEFAULT '[]',
                    config_text TEXT NOT NULL DEFAULT '',
                    notes TEXT NOT NULL DEFAULT '',
                    x_pos INTEGER NOT NULL DEFAULT 400,
                    y_pos INTEGER NOT NULL DEFAULT 250,
                    last_seen TEXT NOT NULL,
                    created_at TEXT NOT NULL
                );

                CREATE TABLE IF NOT EXISTS firewall_rules (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    rule_order INTEGER NOT NULL,
                    interface_name TEXT NOT NULL,
                    action TEXT NOT NULL,
                    protocol TEXT NOT NULL,
                    source TEXT NOT NULL,
                    destination TEXT NOT NULL,
                    dest_port TEXT NOT NULL,
                    description TEXT NOT NULL,
                    enabled INTEGER NOT NULL DEFAULT 1,
                    hit_count INTEGER NOT NULL DEFAULT 0
                );

                CREATE TABLE IF NOT EXISTS dns_records (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    record_type TEXT NOT NULL,
                    hostname TEXT NOT NULL,
                    value TEXT NOT NULL,
                    ttl INTEGER NOT NULL DEFAULT 300,
                    notes TEXT NOT NULL DEFAULT ''
                );

                CREATE TABLE IF NOT EXISTS dhcp_leases (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    vlan_id INTEGER,
                    hostname TEXT NOT NULL,
                    ip_address TEXT NOT NULL,
                    mac_address TEXT NOT NULL,
                    lease_type TEXT NOT NULL DEFAULT 'static',
                    expires_at TEXT NOT NULL DEFAULT 'Static Reservation'
                );

                CREATE TABLE IF NOT EXISTS metrics_history (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    device_id TEXT NOT NULL REFERENCES devices(id) ON DELETE CASCADE,
                    ts TEXT NOT NULL,
                    latency_ms REAL NOT NULL,
                    packet_loss REAL NOT NULL,
                    rx_mbps REAL NOT NULL,
                    tx_mbps REAL NOT NULL,
                    cpu_pct REAL NOT NULL,
                    ram_pct REAL NOT NULL,
                    status TEXT NOT NULL
                );
                CREATE INDEX IF NOT EXISTS idx_metrics_device_ts ON metrics_history(device_id, ts);

                CREATE TABLE IF NOT EXISTS alerts (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    device_id TEXT REFERENCES devices(id) ON DELETE CASCADE,
                    severity TEXT NOT NULL,
                    title TEXT NOT NULL,
                    message TEXT NOT NULL,
                    metric TEXT NOT NULL DEFAULT '',
                    status TEXT NOT NULL DEFAULT 'active',
                    ticket_id TEXT,
                    created_at TEXT NOT NULL,
                    updated_at TEXT NOT NULL
                );

                CREATE TABLE IF NOT EXISTS tickets (
                    id TEXT PRIMARY KEY,
                    title TEXT NOT NULL,
                    description TEXT NOT NULL,
                    category TEXT NOT NULL,
                    priority TEXT NOT NULL,
                    status TEXT NOT NULL DEFAULT 'open',
                    requester TEXT NOT NULL,
                    assignee TEXT NOT NULL DEFAULT 'Unassigned',
                    device_id TEXT REFERENCES devices(id) ON DELETE SET NULL,
                    runbook_id TEXT,
                    tags_json TEXT NOT NULL DEFAULT '[]',
                    sla_hours INTEGER NOT NULL DEFAULT 24,
                    resolution_notes TEXT NOT NULL DEFAULT '',
                    created_at TEXT NOT NULL,
                    updated_at TEXT NOT NULL
                );

                CREATE TABLE IF NOT EXISTS ticket_comments (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    ticket_id TEXT NOT NULL REFERENCES tickets(id) ON DELETE CASCADE,
                    author TEXT NOT NULL,
                    body TEXT NOT NULL,
                    is_internal INTEGER NOT NULL DEFAULT 0,
                    created_at TEXT NOT NULL
                );

                CREATE TABLE IF NOT EXISTS runbooks (
                    id TEXT PRIMARY KEY,
                    title TEXT NOT NULL,
                    category TEXT NOT NULL,
                    difficulty TEXT NOT NULL,
                    est_minutes INTEGER NOT NULL,
                    summary TEXT NOT NULL,
                    symptoms_json TEXT NOT NULL DEFAULT '[]',
                    steps_json TEXT NOT NULL DEFAULT '[]',
                    commands_json TEXT NOT NULL DEFAULT '[]',
                    stop_codes_json TEXT NOT NULL DEFAULT '[]',
                    is_custom INTEGER NOT NULL DEFAULT 0,
                    updated_at TEXT NOT NULL
                );

                CREATE TABLE IF NOT EXISTS probe_targets (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    name TEXT NOT NULL,
                    host TEXT NOT NULL,
                    port INTEGER NOT NULL DEFAULT 80,
                    protocol TEXT NOT NULL DEFAULT 'tcp',
                    interval_sec INTEGER NOT NULL DEFAULT 30,
                    last_status TEXT NOT NULL DEFAULT 'pending',
                    last_latency_ms REAL,
                    last_message TEXT NOT NULL DEFAULT '',
                    last_checked TEXT
                );
                """
            )
            conn.commit()
        finally:
            conn.close()


def row_to_dict(row: sqlite3.Row | None) -> dict | None:
    if row is None:
        return None
    d = dict(row)
    for k in list(d.keys()):
        if k.endswith("_json") and isinstance(d[k], str):
            base = k[:-5]
            try:
                d[base] = json.loads(d[k])
            except Exception:
                d[base] = [] if k in ("services_json", "interfaces_json", "tags_json", "symptoms_json", "steps_json", "commands_json", "stop_codes_json") else {}
            del d[k]
    return d


def query_all(sql: str, params: tuple = ()) -> list[dict]:
    with _db_lock:
        conn = get_conn()
        try:
            rows = conn.execute(sql, params).fetchall()
            return [row_to_dict(r) for r in rows]
        finally:
            conn.close()


def query_one(sql: str, params: tuple = ()) -> dict | None:
    with _db_lock:
        conn = get_conn()
        try:
            row = conn.execute(sql, params).fetchone()
            return row_to_dict(row)
        finally:
            conn.close()


def execute(sql: str, params: tuple = ()) -> int:
    with _db_lock:
        conn = get_conn()
        try:
            cur = conn.execute(sql, params)
            conn.commit()
            return cur.lastrowid
        finally:
            conn.close()


def execute_many(sql: str, seq: list[tuple]) -> None:
    with _db_lock:
        conn = get_conn()
        try:
            conn.executemany(sql, seq)
            conn.commit()
        finally:
            conn.close()


def next_ticket_id() -> str:
    rows = query_all("SELECT id FROM tickets")
    max_num = 100
    for r in rows:
        tid = r["id"]
        if tid.startswith("TKT-"):
            try:
                n = int(tid.split("-", 1)[1])
                if n > max_num:
                    max_num = n
            except ValueError:
                pass
    return f"TKT-{max_num + 1}"
