import csv
import io
import json
import mimetypes
import os
import re
import urllib.parse
from http.server import BaseHTTPRequestHandler

from .cli import execute_cli
from .db import (
    execute,
    next_ticket_id,
    now_iso,
    query_all,
    query_one,
)
from .monitor import run_real_probe, sample_all_devices

BASE_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
STATIC_DIR = os.path.join(BASE_DIR, "public")

mimetypes.add_type("application/javascript", ".js")
mimetypes.add_type("text/css", ".css")
mimetypes.add_type("image/svg+xml", ".svg")


def slugify(text: str) -> str:
    s = re.sub(r"[^a-z0-9]+", "-", (text or "").lower()).strip("-")
    return s[:32] or "item"


def generate_device_config(d: dict) -> str:
    return f"""# Auto-generated configuration for {d.get('hostname', 'device.lab')}
display_name   : {d.get('display_name', '')}
role           : {d.get('role', '')}
device_type    : {d.get('device_type', '')}
vendor_model   : {d.get('vendor_model', '')}
os_firmware    : {d.get('os_firmware', '')}

[network]
ip_address     : {d.get('ip_address', '')}
subnet_mask    : {d.get('subnet_mask', '255.255.255.0')}
gateway        : {d.get('gateway', '')}
dns_servers    : {d.get('dns_servers', '10.10.20.10')}
vlan_id        : {d.get('vlan_id', 30)}
mac_address    : {d.get('mac_address', '')}
uplink         : {d.get('uplink_device_id', '')} ({d.get('uplink_port', '')})
location       : {d.get('location', 'Main Rack')}
"""


class LabOpsHandler(BaseHTTPRequestHandler):
    def log_message(self, format: str, *args) -> None:
        pass

    def _send_json(self, data, status: int = 200) -> None:
        payload = json.dumps(data, indent=None).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(payload)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(payload)

    def _send_bytes(self, content: bytes, content_type: str, status: int = 200, filename: str | None = None) -> None:
        self.send_response(status)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(content)))
        if filename:
            self.send_header("Content-Disposition", f'attachment; filename="{filename}"')
        self.end_headers()
        self.wfile.write(content)

    def _read_json(self) -> dict:
        length = int(self.headers.get("Content-Length", 0))
        if length <= 0:
            return {}
        raw = self.rfile.read(length)
        return json.loads(raw.decode("utf-8"))

    def _serve_static(self, path: str) -> None:
        if path == "/" or path == "":
            path = "/index.html"
        rel = os.path.normpath(path.lstrip("/"))
        full_path = os.path.join(STATIC_DIR, rel)
        if not full_path.startswith(STATIC_DIR) or not os.path.isfile(full_path):
            full_path = os.path.join(STATIC_DIR, "index.html")
        ctype, _ = mimetypes.guess_type(full_path)
        ctype = ctype or "application/octet-stream"
        with open(full_path, "rb") as f:
            self._send_bytes(f.read(), ctype)

    def do_GET(self) -> None:
        parsed = urllib.parse.urlparse(self.path)
        path = parsed.path
        qs = urllib.parse.parse_qs(parsed.query)

        if not path.startswith("/api/"):
            return self._serve_static(path)

        try:
            if path == "/api/overview":
                devices = query_all("SELECT * FROM devices ORDER BY vlan_id, ip_address")
                vlans = query_all("SELECT * FROM vlans ORDER BY id")
                tickets = query_all("SELECT * FROM tickets ORDER BY updated_at DESC")
                alerts = query_all(
                    "SELECT a.*, d.display_name AS device_name, d.ip_address "
                    "FROM alerts a LEFT JOIN devices d ON d.id=a.device_id "
                    "WHERE a.status IN ('active','acknowledged') "
                    "ORDER BY CASE a.severity WHEN 'critical' THEN 1 WHEN 'warning' THEN 2 ELSE 3 END, a.created_at DESC"
                )
                runbooks = query_all("SELECT id, title, category FROM runbooks")

                online = sum(1 for d in devices if d["status"] == "online")
                warning = sum(1 for d in devices if d["status"] == "warning")
                offline = sum(1 for d in devices if d["status"] == "offline")
                open_tickets = [t for t in tickets if t["status"] in ("open", "in_progress", "waiting")]
                crit_tickets = sum(1 for t in open_tickets if t["priority"] == "critical")
                total_rx = round(sum(d["rx_mbps"] for d in devices if d["device_type"] in ("modem", "firewall")), 1)
                total_tx = round(sum(d["tx_mbps"] for d in devices if d["device_type"] in ("modem", "firewall")), 1)
                avg_lat = round(sum(d["latency_ms"] for d in devices if d["status"] != "offline") / max(1, online + warning), 2)
                avg_uptime = round(sum(d["uptime_pct"] for d in devices) / max(1, len(devices)), 2)

                return self._send_json({
                    "counts": {
                        "devices_total": len(devices),
                        "devices_online": online,
                        "devices_warning": warning,
                        "devices_offline": offline,
                        "vlans_total": len(vlans),
                        "tickets_open": len(open_tickets),
                        "tickets_critical": crit_tickets,
                        "tickets_resolved": sum(1 for t in tickets if t["status"] in ("resolved", "closed")),
                        "alerts_active": sum(1 for a in alerts if a["status"] == "active"),
                        "runbooks_total": len(runbooks),
                    },
                    "metrics": {
                        "wan_rx_mbps": total_rx,
                        "wan_tx_mbps": total_tx,
                        "avg_latency_ms": avg_lat,
                        "avg_uptime_pct": avg_uptime,
                    },
                    "alerts": alerts[:8],
                    "recent_tickets": tickets[:6],
                    "devices": devices,
                })

            if path == "/api/vlans":
                return self._send_json(query_all("SELECT * FROM vlans ORDER BY id"))

            if path == "/api/devices":
                return self._send_json(query_all("SELECT * FROM devices ORDER BY vlan_id, ip_address"))

            m = re.match(r"^/api/devices/([^/]+)/history$", path)
            if m:
                did = urllib.parse.unquote(m.group(1))
                rows = query_all(
                    "SELECT * FROM (SELECT * FROM metrics_history WHERE device_id=? ORDER BY id DESC LIMIT 30) ORDER BY id ASC",
                    (did,),
                )
                return self._send_json(rows)

            m = re.match(r"^/api/devices/([^/]+)$", path)
            if m:
                did = urllib.parse.unquote(m.group(1))
                dev = query_one("SELECT * FROM devices WHERE id=?", (did,))
                if not dev:
                    return self._send_json({"error": "Device not found"}, 404)
                return self._send_json(dev)

            if path == "/api/firewall":
                return self._send_json(query_all("SELECT * FROM firewall_rules ORDER BY rule_order ASC, id ASC"))

            if path == "/api/dns":
                return self._send_json(query_all("SELECT * FROM dns_records ORDER BY hostname ASC"))

            if path == "/api/dhcp":
                return self._send_json(query_all("SELECT * FROM dhcp_leases ORDER BY vlan_id ASC, ip_address ASC"))

            if path == "/api/export/network":
                bundle = {
                    "exported_at": now_iso(),
                    "lab_name": "NetPulse Home Lab",
                    "vlans": query_all("SELECT * FROM vlans ORDER BY id"),
                    "devices": query_all("SELECT * FROM devices ORDER BY vlan_id, ip_address"),
                    "firewall_rules": query_all("SELECT * FROM firewall_rules ORDER BY rule_order"),
                    "dns_records": query_all("SELECT * FROM dns_records ORDER BY hostname"),
                    "dhcp_leases": query_all("SELECT * FROM dhcp_leases ORDER BY vlan_id, ip_address"),
                }
                return self._send_bytes(
                    json.dumps(bundle, indent=2).encode("utf-8"),
                    "application/json",
                    filename="homelab-network-config.json",
                )

            if path == "/api/metrics/aggregate":
                rows = query_all(
                    """SELECT ts,
                              ROUND(AVG(CASE WHEN status != 'offline' THEN latency_ms END), 2) AS avg_latency,
                              ROUND(AVG(packet_loss), 2) AS avg_loss,
                              ROUND(SUM(rx_mbps), 1) AS total_rx,
                              ROUND(SUM(tx_mbps), 1) AS total_tx,
                              ROUND(AVG(cpu_pct), 1) AS avg_cpu,
                              ROUND(AVG(ram_pct), 1) AS avg_ram
                       FROM metrics_history
                       GROUP BY ts
                       ORDER BY ts DESC
                       LIMIT 28"""
                )
                rows.reverse()
                return self._send_json(rows)

            if path == "/api/alerts":
                status_filter = qs.get("status", [None])[0]
                if status_filter and status_filter != "all":
                    rows = query_all(
                        """SELECT a.*, d.display_name AS device_name, d.ip_address
                           FROM alerts a LEFT JOIN devices d ON d.id=a.device_id
                           WHERE a.status=? ORDER BY a.created_at DESC""",
                        (status_filter,),
                    )
                else:
                    rows = query_all(
                        """SELECT a.*, d.display_name AS device_name, d.ip_address
                           FROM alerts a LEFT JOIN devices d ON d.id=a.device_id
                           ORDER BY CASE a.status WHEN 'active' THEN 1 WHEN 'acknowledged' THEN 2 ELSE 3 END, a.created_at DESC"""
                    )
                return self._send_json(rows)

            if path == "/api/probes":
                return self._send_json(query_all("SELECT * FROM probe_targets ORDER BY id ASC"))

            if path == "/api/tickets/export/csv":
                tickets = query_all(
                    """SELECT t.*, d.hostname AS device_hostname
                       FROM tickets t LEFT JOIN devices d ON d.id=t.device_id
                       ORDER BY t.created_at DESC"""
                )
                buf = io.StringIO()
                w = csv.writer(buf)
                w.writerow(["ID", "Title", "Category", "Priority", "Status", "Requester", "Assignee", "Device", "SLA Hours", "Created", "Updated", "Resolution Notes"])
                for t in tickets:
                    w.writerow([
                        t["id"], t["title"], t["category"], t["priority"], t["status"],
                        t["requester"], t["assignee"], t.get("device_hostname") or "",
                        t["sla_hours"], t["created_at"], t["updated_at"], t["resolution_notes"],
                    ])
                return self._send_bytes(buf.getvalue().encode("utf-8"), "text/csv; charset=utf-8", filename="homelab-helpdesk-tickets.csv")

            if path == "/api/tickets":
                tickets = query_all(
                    """SELECT t.*, d.display_name AS device_name, d.ip_address AS device_ip,
                              (SELECT COUNT(*) FROM ticket_comments c WHERE c.ticket_id=t.id) AS comment_count
                       FROM tickets t LEFT JOIN devices d ON d.id=t.device_id
                       ORDER BY CASE t.priority WHEN 'critical' THEN 1 WHEN 'high' THEN 2 WHEN 'medium' THEN 3 ELSE 4 END, t.updated_at DESC"""
                )
                return self._send_json(tickets)

            m = re.match(r"^/api/tickets/([^/]+)$", path)
            if m:
                tid = urllib.parse.unquote(m.group(1))
                ticket = query_one(
                    """SELECT t.*, d.display_name AS device_name, d.ip_address AS device_ip, d.hostname AS device_hostname
                       FROM tickets t LEFT JOIN devices d ON d.id=t.device_id WHERE t.id=?""",
                    (tid,),
                )
                if not ticket:
                    return self._send_json({"error": "Ticket not found"}, 404)
                ticket["comments"] = query_all(
                    "SELECT * FROM ticket_comments WHERE ticket_id=? ORDER BY id ASC",
                    (tid,),
                )
                return self._send_json(ticket)

            if path == "/api/runbooks":
                return self._send_json(query_all("SELECT * FROM runbooks ORDER BY category ASC, title ASC"))

            return self._send_json({"error": "Endpoint not found"}, 404)
        except Exception as e:
            return self._send_json({"error": str(e)}, 500)

    def do_POST(self) -> None:
        parsed = urllib.parse.urlparse(self.path)
        path = parsed.path

        try:
            body = self._read_json()

            if path == "/api/cli":
                return self._send_json(execute_cli(body.get("command", ""), body.get("device_id")))

            if path == "/api/vlans":
                vid = int(body["id"])
                execute(
                    """INSERT INTO vlans (id, name, subnet, gateway, dhcp_range, dns_server, purpose, isolation, color)
                       VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)""",
                    (
                        vid, body["name"].upper(), body["subnet"], body["gateway"],
                        body.get("dhcp_range", "Static only"), body.get("dns_server", "10.10.20.10"),
                        body.get("purpose", ""), body.get("isolation", "Standard"), body.get("color", "#38bdf8"),
                    ),
                )
                return self._send_json(query_one("SELECT * FROM vlans WHERE id=?", (vid,)), 201)

            if path == "/api/devices":
                did = body.get("id") or slugify(body.get("hostname", body.get("display_name", "node")))
                existing = query_one("SELECT id FROM devices WHERE id=?", (did,))
                if existing:
                    did = f"{did}-{now_iso()[-5:].replace(':', '')}"
                ts = now_iso()
                cfg = body.get("config_text") or generate_device_config(body)
                ifaces = body.get("interfaces") or [
                    {"name": "eth0", "ip": f"{body.get('ip_address','')}/24", "vlan": str(body.get("vlan_id", 30)), "speed": "1G Full", "status": "up"}
                ]
                services = body.get("services") or []
                specs = body.get("specs") or {}
                execute(
                    """INSERT INTO devices (
                        id, hostname, display_name, device_type, role, vendor_model, os_firmware,
                        ip_address, subnet_mask, gateway, dns_servers, vlan_id, mac_address,
                        uplink_device_id, uplink_port, location, status, fault_mode,
                        cpu_pct, ram_pct, disk_pct, temp_c, latency_ms, packet_loss,
                        rx_mbps, tx_mbps, uptime_pct, uptime_seconds,
                        specs_json, services_json, interfaces_json, config_text, notes,
                        x_pos, y_pos, last_seen, created_at
                    ) VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)""",
                    (
                        did, body["hostname"], body["display_name"], body.get("device_type", "server"),
                        body.get("role", "Lab Node"), body.get("vendor_model", "Custom"),
                        body.get("os_firmware", "Linux"), body["ip_address"],
                        body.get("subnet_mask", "255.255.255.0"), body.get("gateway", "10.10.30.1"),
                        body.get("dns_servers", "10.10.20.10"), int(body["vlan_id"]) if body.get("vlan_id") else 30,
                        body.get("mac_address", "BC:24:11:00:00:99"),
                        body.get("uplink_device_id") or "sw-core", body.get("uplink_port", "Gi1/0/20"),
                        body.get("location", "Main Rack"), "online", "none",
                        12.0, 28.0, 25.0, 39.0, 1.0, 0.0, 3.2, 1.4, 100.0, 60,
                        json.dumps(specs), json.dumps(services), json.dumps(ifaces),
                        cfg, body.get("notes", ""),
                        int(body.get("x_pos", 520)), int(body.get("y_pos", 520)), ts, ts,
                    ),
                )
                return self._send_json(query_one("SELECT * FROM devices WHERE id=?", (did,)), 201)

            m = re.match(r"^/api/devices/([^/]+)/fault$", path)
            if m:
                did = urllib.parse.unquote(m.group(1))
                fault = body.get("fault_mode", "none")
                if fault not in ("none", "down", "high_latency", "packet_loss", "high_cpu", "disk_full"):
                    return self._send_json({"error": "Invalid fault_mode"}, 400)
                execute("UPDATE devices SET fault_mode=? WHERE id=?", (fault, did))
                sample_all_devices()
                return self._send_json(query_one("SELECT * FROM devices WHERE id=?", (did,)))

            if path == "/api/firewall":
                rid = execute(
                    """INSERT INTO firewall_rules
                       (rule_order, interface_name, action, protocol, source, destination, dest_port, description, enabled, hit_count)
                       VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, 0)""",
                    (
                        int(body.get("rule_order", 200)), body.get("interface_name", "LAN"),
                        body.get("action", "ALLOW"), body.get("protocol", "TCP"),
                        body.get("source", "ANY"), body.get("destination", "ANY"),
                        body.get("dest_port", "ANY"), body.get("description", ""),
                        1 if body.get("enabled", True) else 0,
                    ),
                )
                return self._send_json(query_one("SELECT * FROM firewall_rules WHERE id=?", (rid,)), 201)

            if path == "/api/dns":
                rid = execute(
                    "INSERT INTO dns_records (record_type, hostname, value, ttl, notes) VALUES (?, ?, ?, ?, ?)",
                    (body.get("record_type", "A"), body["hostname"], body["value"], int(body.get("ttl", 300)), body.get("notes", "")),
                )
                return self._send_json(query_one("SELECT * FROM dns_records WHERE id=?", (rid,)), 201)

            if path == "/api/dhcp":
                rid = execute(
                    "INSERT INTO dhcp_leases (vlan_id, hostname, ip_address, mac_address, lease_type, expires_at) VALUES (?, ?, ?, ?, ?, ?)",
                    (int(body.get("vlan_id", 30)), body["hostname"], body["ip_address"], body["mac_address"], body.get("lease_type", "static"), body.get("expires_at", "Static Reservation")),
                )
                return self._send_json(query_one("SELECT * FROM dhcp_leases WHERE id=?", (rid,)), 201)

            m = re.match(r"^/api/alerts/(\d+)/(ack|resolve|ticket)$", path)
            if m:
                aid = int(m.group(1))
                action = m.group(2)
                alert = query_one("SELECT * FROM alerts WHERE id=?", (aid,))
                if not alert:
                    return self._send_json({"error": "Alert not found"}, 404)
                ts = now_iso()
                if action == "ack":
                    execute("UPDATE alerts SET status='acknowledged', updated_at=? WHERE id=?", (ts, aid))
                    return self._send_json(query_one("SELECT * FROM alerts WHERE id=?", (aid,)))
                if action == "resolve":
                    execute("UPDATE alerts SET status='resolved', updated_at=? WHERE id=?", (ts, aid))
                    return self._send_json(query_one("SELECT * FROM alerts WHERE id=?", (aid,)))
                if action == "ticket":
                    tid = next_ticket_id()
                    prio = "critical" if alert["severity"] == "critical" else ("high" if alert["severity"] == "warning" else "medium")
                    execute(
                        """INSERT INTO tickets (
                            id, title, description, category, priority, status, requester, assignee,
                            device_id, runbook_id, tags_json, sla_hours, resolution_notes, created_at, updated_at
                        ) VALUES (?, ?, ?, ?, ?, 'open', 'Monitoring Alert', 'Alex (NetAdmin)', ?, NULL, ?, ?, '', ?, ?)""",
                        (
                            tid, alert["title"], f"{alert['message']}\n\nTelemetry metric: {alert['metric']}",
                            "Monitoring", prio, alert["device_id"], json.dumps(["alert", alert["severity"]]),
                            8 if prio == "critical" else 24, ts, ts,
                        ),
                    )
                    execute("UPDATE alerts SET ticket_id=?, status='acknowledged', updated_at=? WHERE id=?", (tid, ts, aid))
                    return self._send_json({"ticket_id": tid, "alert": query_one("SELECT * FROM alerts WHERE id=?", (aid,))}, 201)

            if path == "/api/probes/run":
                res = run_real_probe(body.get("host", "127.0.0.1"), body.get("port", 80), body.get("protocol", "tcp"))
                res["checked_at"] = now_iso()
                return self._send_json(res)

            if path == "/api/probes":
                pid = execute(
                    "INSERT INTO probe_targets (name, host, port, protocol, interval_sec, last_status, last_message) VALUES (?, ?, ?, ?, ?, 'pending', 'Ready to run')",
                    (body["name"], body["host"], int(body.get("port", 80)), body.get("protocol", "tcp"), int(body.get("interval_sec", 30))),
                )
                return self._send_json(query_one("SELECT * FROM probe_targets WHERE id=?", (pid,)), 201)

            m = re.match(r"^/api/probes/(\d+)/run$", path)
            if m:
                pid = int(m.group(1))
                tgt = query_one("SELECT * FROM probe_targets WHERE id=?", (pid,))
                if not tgt:
                    return self._send_json({"error": "Probe target not found"}, 404)
                res = run_real_probe(tgt["host"], tgt["port"], tgt["protocol"])
                ts = now_iso()
                execute(
                    "UPDATE probe_targets SET last_status=?, last_latency_ms=?, last_message=?, last_checked=? WHERE id=?",
                    (res["status"], res["latency_ms"], res["message"], ts, pid),
                )
                return self._send_json(query_one("SELECT * FROM probe_targets WHERE id=?", (pid,)))

            if path == "/api/tickets":
                tid = next_ticket_id()
                ts = now_iso()
                tags = body.get("tags")
                if isinstance(tags, str):
                    tags = [t.strip() for t in tags.split(",") if t.strip()]
                tags = tags or []
                execute(
                    """INSERT INTO tickets (
                        id, title, description, category, priority, status, requester, assignee,
                        device_id, runbook_id, tags_json, sla_hours, resolution_notes, created_at, updated_at
                    ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, '', ?, ?)""",
                    (
                        tid, body["title"], body.get("description", ""), body.get("category", "Networking"),
                        body.get("priority", "medium"), body.get("status", "open"),
                        body.get("requester", "Lab Admin"), body.get("assignee", "Unassigned"),
                        body.get("device_id") or None, body.get("runbook_id") or None,
                        json.dumps(tags), int(body.get("sla_hours", 24)), ts, ts,
                    ),
                )
                return self._send_json(query_one("SELECT * FROM tickets WHERE id=?", (tid,)), 201)

            m = re.match(r"^/api/tickets/([^/]+)/comments$", path)
            if m:
                tid = urllib.parse.unquote(m.group(1))
                ts = now_iso()
                execute(
                    "INSERT INTO ticket_comments (ticket_id, author, body, is_internal, created_at) VALUES (?, ?, ?, ?, ?)",
                    (tid, body.get("author", "Alex (NetAdmin)"), body["body"], 1 if body.get("is_internal") else 0, ts),
                )
                execute("UPDATE tickets SET updated_at=? WHERE id=?", (ts, tid))
                return self._send_json(query_all("SELECT * FROM ticket_comments WHERE ticket_id=? ORDER BY id ASC", (tid,)), 201)

            if path == "/api/runbooks":
                rid = "rb-" + slugify(body["title"])
                if query_one("SELECT id FROM runbooks WHERE id=?", (rid,)):
                    rid = f"{rid}-{now_iso()[-5:].replace(':', '')}"
                ts = now_iso()
                execute(
                    """INSERT INTO runbooks (
                        id, title, category, difficulty, est_minutes, summary,
                        symptoms_json, steps_json, commands_json, stop_codes_json, is_custom, updated_at
                    ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, '[]', 1, ?)""",
                    (
                        rid, body["title"], body.get("category", "General"),
                        body.get("difficulty", "Beginner"), int(body.get("est_minutes", 15)),
                        body.get("summary", ""), json.dumps(body.get("symptoms", [])),
                        json.dumps(body.get("steps", [])), json.dumps(body.get("commands", [])), ts,
                    ),
                )
                return self._send_json(query_one("SELECT * FROM runbooks WHERE id=?", (rid,)), 201)

            return self._send_json({"error": "Endpoint not found"}, 404)
        except Exception as e:
            return self._send_json({"error": str(e)}, 400)

    def do_PUT(self) -> None:
        parsed = urllib.parse.urlparse(self.path)
        path = parsed.path

        try:
            body = self._read_json()

            m = re.match(r"^/api/devices/([^/]+)$", path)
            if m:
                did = urllib.parse.unquote(m.group(1))
                existing = query_one("SELECT * FROM devices WHERE id=?", (did,))
                if not existing:
                    return self._send_json({"error": "Device not found"}, 404)
                execute(
                    """UPDATE devices SET
                        hostname=?, display_name=?, device_type=?, role=?, vendor_model=?, os_firmware=?,
                        ip_address=?, subnet_mask=?, gateway=?, dns_servers=?, vlan_id=?, mac_address=?,
                        uplink_device_id=?, uplink_port=?, location=?, config_text=?, notes=?,
                        x_pos=?, y_pos=?, services_json=?, interfaces_json=?, specs_json=?
                       WHERE id=?""",
                    (
                        body.get("hostname", existing["hostname"]),
                        body.get("display_name", existing["display_name"]),
                        body.get("device_type", existing["device_type"]),
                        body.get("role", existing["role"]),
                        body.get("vendor_model", existing["vendor_model"]),
                        body.get("os_firmware", existing["os_firmware"]),
                        body.get("ip_address", existing["ip_address"]),
                        body.get("subnet_mask", existing["subnet_mask"]),
                        body.get("gateway", existing["gateway"]),
                        body.get("dns_servers", existing["dns_servers"]),
                        int(body["vlan_id"]) if body.get("vlan_id") is not None else existing["vlan_id"],
                        body.get("mac_address", existing["mac_address"]),
                        body.get("uplink_device_id", existing["uplink_device_id"]),
                        body.get("uplink_port", existing["uplink_port"]),
                        body.get("location", existing["location"]),
                        body.get("config_text", existing["config_text"]),
                        body.get("notes", existing["notes"]),
                        int(body.get("x_pos", existing["x_pos"])),
                        int(body.get("y_pos", existing["y_pos"])),
                        json.dumps(body.get("services", existing.get("services", []))),
                        json.dumps(body.get("interfaces", existing.get("interfaces", []))),
                        json.dumps(body.get("specs", existing.get("specs", {}))),
                        did,
                    ),
                )
                return self._send_json(query_one("SELECT * FROM devices WHERE id=?", (did,)))

            m = re.match(r"^/api/firewall/(\d+)$", path)
            if m:
                rid = int(m.group(1))
                existing = query_one("SELECT * FROM firewall_rules WHERE id=?", (rid,))
                if not existing:
                    return self._send_json({"error": "Rule not found"}, 404)
                execute(
                    """UPDATE firewall_rules SET rule_order=?, interface_name=?, action=?, protocol=?,
                       source=?, destination=?, dest_port=?, description=?, enabled=? WHERE id=?""",
                    (
                        int(body.get("rule_order", existing["rule_order"])),
                        body.get("interface_name", existing["interface_name"]),
                        body.get("action", existing["action"]),
                        body.get("protocol", existing["protocol"]),
                        body.get("source", existing["source"]),
                        body.get("destination", existing["destination"]),
                        body.get("dest_port", existing["dest_port"]),
                        body.get("description", existing["description"]),
                        1 if body.get("enabled", bool(existing["enabled"])) else 0,
                        rid,
                    ),
                )
                return self._send_json(query_one("SELECT * FROM firewall_rules WHERE id=?", (rid,)))

            m = re.match(r"^/api/tickets/([^/]+)$", path)
            if m:
                tid = urllib.parse.unquote(m.group(1))
                existing = query_one("SELECT * FROM tickets WHERE id=?", (tid,))
                if not existing:
                    return self._send_json({"error": "Ticket not found"}, 404)
                tags = body.get("tags", existing.get("tags", []))
                if isinstance(tags, str):
                    tags = [t.strip() for t in tags.split(",") if t.strip()]
                execute(
                    """UPDATE tickets SET title=?, description=?, category=?, priority=?, status=?,
                       requester=?, assignee=?, device_id=?, runbook_id=?, tags_json=?,
                       sla_hours=?, resolution_notes=?, updated_at=? WHERE id=?""",
                    (
                        body.get("title", existing["title"]),
                        body.get("description", existing["description"]),
                        body.get("category", existing["category"]),
                        body.get("priority", existing["priority"]),
                        body.get("status", existing["status"]),
                        body.get("requester", existing["requester"]),
                        body.get("assignee", existing["assignee"]),
                        body.get("device_id", existing["device_id"]) or None,
                        body.get("runbook_id", existing["runbook_id"]) or None,
                        json.dumps(tags),
                        int(body.get("sla_hours", existing["sla_hours"])),
                        body.get("resolution_notes", existing["resolution_notes"]),
                        now_iso(),
                        tid,
                    ),
                )
                return self._send_json(query_one("SELECT * FROM tickets WHERE id=?", (tid,)))

            return self._send_json({"error": "Endpoint not found"}, 404)
        except Exception as e:
            return self._send_json({"error": str(e)}, 400)

    def do_DELETE(self) -> None:
        parsed = urllib.parse.urlparse(self.path)
        path = parsed.path
        try:
            for pattern, table in [
                (r"^/api/devices/([^/]+)$", "devices"),
                (r"^/api/vlans/(\d+)$", "vlans"),
                (r"^/api/firewall/(\d+)$", "firewall_rules"),
                (r"^/api/dns/(\d+)$", "dns_records"),
                (r"^/api/dhcp/(\d+)$", "dhcp_leases"),
                (r"^/api/probes/(\d+)$", "probe_targets"),
                (r"^/api/tickets/([^/]+)$", "tickets"),
                (r"^/api/runbooks/([^/]+)$", "runbooks"),
            ]:
                m = re.match(pattern, path)
                if m:
                    key = urllib.parse.unquote(m.group(1))
                    execute(f"DELETE FROM {table} WHERE id=?", (key,))
                    return self._send_json({"deleted": True, "id": key})
            return self._send_json({"error": "Endpoint not found"}, 404)
        except Exception as e:
            return self._send_json({"error": str(e)}, 400)
