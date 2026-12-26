import shlex
from .db import query_all


def _find_device(target: str, devices: list[dict]) -> dict | None:
    t = target.lower().strip()
    for d in devices:
        if t in (d["id"].lower(), d["hostname"].lower(), d["ip_address"].lower(), d["display_name"].lower()):
            return d
        if d["hostname"].lower().split(".")[0] == t:
            return d
    return None


def execute_cli(raw_command: str, context_device_id: str | None = None) -> dict:
    cmd_line = (raw_command or "").strip()
    if not cmd_line:
        return {"command": "", "output": "", "prompt": "admin@ws-admin-win11:~$"}

    try:
        parts = shlex.split(cmd_line)
    except ValueError:
        parts = cmd_line.split()

    cmd = parts[0].lower()
    args = parts[1:]

    devices = query_all("SELECT * FROM devices ORDER BY vlan_id, ip_address")
    vlans = query_all("SELECT * FROM vlans ORDER BY id")
    fw_rules = query_all("SELECT * FROM firewall_rules ORDER BY rule_order")
    dns_recs = query_all("SELECT * FROM dns_records ORDER BY hostname")
    dhcp = query_all("SELECT * FROM dhcp_leases ORDER BY vlan_id, ip_address")

    ctx = _find_device(context_device_id, devices) if context_device_id else _find_device("pc-main", devices)
    prompt = f"admin@{ctx['hostname'].split('.')[0] if ctx else 'homelab'}:~$"

    if cmd in ("help", "?"):
        out = """NetPulse Home Lab Diagnostic CLI (live-linked to SQLite inventory)
=================================================================
  help                         Show this command reference
  clear                        Clear terminal output
  devices                      List all configured home lab devices & IPs
  ping <host|ip>               Simulate ICMP ping using live device telemetry
  traceroute <host|ip>         Trace L3 path across VLAN gateway & firewall
  nslookup <hostname>          Query internal Pi-hole DNS records
  ipconfig / ifconfig          Show interface configuration for active device
  arp -a                       Show ARP neighbor cache across lab subnets
  show vlan                    Display 802.1Q VLAN table & subnets
  show interfaces [device]     Show physical/virtual interfaces
  show run [device]            Dump full running configuration for a device
  show firewall                Print active pfSense firewall ruleset
  show dhcp                    Display DHCP static reservations & leases
  nmap <host|ip>               List active listening services & ports
  df -h                        Show storage utilization across servers/NAS
  systemctl status             Display status of core lab services
"""
        return {"command": cmd_line, "output": out, "prompt": prompt}

    if cmd == "devices":
        lines = [f"{'ID':<13} {'HOSTNAME':<20} {'IP':<16} {'VLAN':<6} {'STATUS':<9} {'LATENCY':<9} {'ROLE'}"]
        lines.append("-" * 102)
        for d in devices:
            lines.append(
                f"{d['id']:<13} {d['hostname']:<20} {d['ip_address']:<16} {str(d['vlan_id']):<6} "
                f"{d['status'].upper():<9} {d['latency_ms']:.1f}ms   {d['role'][:32]}"
            )
        return {"command": cmd_line, "output": "\n".join(lines), "prompt": prompt}

    if cmd == "ping":
        if not args:
            return {"command": cmd_line, "output": "Usage: ping <hostname | device-id | ip>", "prompt": prompt}
        target = args[-1]
        if target in ("1.1.1.1", "8.8.8.8", "cloudflare.com", "google.com"):
            modem = _find_device("isp-modem", devices)
            if modem and modem["status"] == "offline":
                out = f"Pinging {target} with 32 bytes of data:\nRequest timed out.\nRequest timed out.\nRequest timed out.\nRequest timed out.\n\nPing statistics: Sent = 4, Received = 0, Lost = 4 (100% loss)\nHint: isp-modem (WAN uplink) is currently OFFLINE!"
            else:
                base = modem["latency_ms"] if modem else 8.2
                replies = [f"Reply from {target}: bytes=32 time={base + i*0.4:.1f}ms TTL=56" for i in range(4)]
                out = f"Pinging {target} with 32 bytes of data:\n" + "\n".join(replies) + f"\n\nPing statistics: Sent = 4, Received = 4, Lost = 0 (0% loss)"
            return {"command": cmd_line, "output": out, "prompt": prompt}

        dev = _find_device(target, devices)
        if not dev:
            return {"command": cmd_line, "output": f"Ping request could not find host {target}. Try 'devices' or 'nslookup {target}'.", "prompt": prompt}
        if dev["status"] == "offline" or dev["packet_loss"] >= 99:
            out = (
                f"Pinging {dev['hostname']} [{dev['ip_address']}] with 32 bytes of data:\n"
                f"Request timed out.\nRequest timed out.\nRequest timed out.\nRequest timed out.\n\n"
                f"Ping statistics for {dev['ip_address']}:\n"
                f"    Packets: Sent = 4, Received = 0, Lost = 4 (100% loss)\n"
                f"ALERT: Device is OFFLINE (fault_mode={dev['fault_mode']}). Check uplink {dev['uplink_port']}!"
            )
            return {"command": cmd_line, "output": out, "prompt": prompt}

        lost = round(4 * dev["packet_loss"] / 100.0)
        lines = [f"Pinging {dev['hostname']} [{dev['ip_address']}] with 32 bytes of data:"]
        for i in range(4):
            if i < lost:
                lines.append("Request timed out.")
            else:
                rtt = round(max(0.2, dev["latency_ms"] + (i - 1.5) * 0.4), 1)
                lines.append(f"Reply from {dev['ip_address']}: bytes=32 time={rtt}ms TTL=64")
        lines.append("")
        lines.append(f"Ping statistics for {dev['ip_address']}:")
        lines.append(f"    Packets: Sent = 4, Received = {4 - lost}, Lost = {lost} ({dev['packet_loss']:.0f}% loss)")
        return {"command": cmd_line, "output": "\n".join(lines), "prompt": prompt}

    if cmd in ("traceroute", "tracert"):
        if not args:
            return {"command": cmd_line, "output": "Usage: traceroute <hostname | ip>", "prompt": prompt}
        target = args[-1]
        if target in ("1.1.1.1", "8.8.8.8"):
            out = (
                f"Tracing route to {target} over a maximum of 30 hops:\n"
                f"  1    0.4 ms    0.4 ms    0.5 ms  fw-core.lab [10.10.30.1]\n"
                f"  2    6.2 ms    6.5 ms    6.1 ms  isp-gw.wan.lab [203.0.113.1]\n"
                f"  3   11.4 ms   10.8 ms   11.2 ms  core1.isp.example.net [198.51.100.1]\n"
                f"  4   14.1 ms   13.9 ms   14.4 ms  {target}\n\nTrace complete."
            )
            return {"command": cmd_line, "output": out, "prompt": prompt}
        dev = _find_device(target, devices)
        if not dev:
            return {"command": cmd_line, "output": f"Unable to resolve target system name {target}.", "prompt": prompt}
        hops = [f"  1    0.4 ms    0.5 ms    0.4 ms  fw-core.lab [{ctx['gateway'] if ctx else '10.10.30.1'}]"]
        if dev["id"] != "fw-core":
            if dev["status"] == "offline":
                hops.append(f"  2      *         *         *     Request timed out ({dev['hostname']})")
            else:
                hops.append(f"  2    0.6 ms    0.7 ms    0.6 ms  sw-core.lab [10.10.10.2]")
                hops.append(f"  3    {dev['latency_ms']:.1f} ms    {dev['latency_ms']+0.2:.1f} ms    {dev['latency_ms']:.1f} ms  {dev['hostname']} [{dev['ip_address']}]")
        out = f"Tracing route to {dev['hostname']} [{dev['ip_address']}]:\n" + "\n".join(hops) + "\n\nTrace complete."
        return {"command": cmd_line, "output": out, "prompt": prompt}

    if cmd == "nslookup":
        if not args:
            return {"command": cmd_line, "output": "Usage: nslookup <hostname>", "prompt": prompt}
        q = args[0].lower()
        matches = [r for r in dns_recs if r["hostname"].lower() == q or r["hostname"].lower().split(".")[0] == q]
        if matches:
            r = matches[0]
            out = f"Server:  pihole-01.lab\nAddress:  10.10.20.10\n\nName:    {r['hostname']}\nType:    {r['record_type']}\nAddress: {r['value']}\nTTL:     {r['ttl']}s ({r['notes']})"
            return {"command": cmd_line, "output": out, "prompt": prompt}
        dev = _find_device(q, devices)
        if dev:
            out = f"Server:  pihole-01.lab\nAddress:  10.10.20.10\n\nName:    {dev['hostname']}\nAddress: {dev['ip_address']}"
            return {"command": cmd_line, "output": out, "prompt": prompt}
        return {"command": cmd_line, "output": f"Server:  pihole-01.lab\nAddress:  10.10.20.10\n\n*** pihole-01.lab can't find {q}: Non-existent domain (NXDOMAIN)", "prompt": prompt}

    if cmd in ("ipconfig", "ifconfig"):
        d = ctx or devices[0]
        lines = [
            f"Host Name . . . . . . . . . : {d['hostname']} ({d['display_name']})",
            f"OS / Firmware . . . . . . . : {d['os_firmware']}",
            f"Physical Address (MAC). . . : {d['mac_address']}",
            f"VLAN ID . . . . . . . . . . : {d['vlan_id']}",
            f"IPv4 Address. . . . . . . . : {d['ip_address']}",
            f"Subnet Mask . . . . . . . . : {d['subnet_mask']}",
            f"Default Gateway . . . . . . : {d['gateway']}",
            f"DNS Servers . . . . . . . . : {d['dns_servers']}",
            f"Uplink Port . . . . . . . . : {d['uplink_port']}",
            "",
            "Interfaces:",
        ]
        for iface in d.get("interfaces", []):
            lines.append(f"  {iface.get('name',''):<18} {iface.get('ip',''):<22} VLAN={iface.get('vlan','')}  {iface.get('speed','')}  [{iface.get('status','up').upper()}]")
        return {"command": cmd_line, "output": "\n".join(lines), "prompt": prompt}

    if cmd == "arp":
        lines = ["Interface: 10.10.0.0/16 --- Home Lab Dynamic/Static ARP Cache", f"{'Internet Address':<18} {'Physical Address':<20} {'VLAN':<6} {'Type'}"]
        for d in devices:
            lines.append(f"{d['ip_address']:<18} {d['mac_address']:<20} {str(d['vlan_id']):<6} static ({d['hostname']})")
        return {"command": cmd_line, "output": "\n".join(lines), "prompt": prompt}

    if cmd == "show" and args:
        sub = args[0].lower()
        if sub == "vlan":
            lines = [f"{'VLAN':<6} {'NAME':<10} {'SUBNET':<17} {'GATEWAY':<14} {'DHCP RANGE':<28} {'ISOLATION'}"]
            lines.append("-" * 105)
            for v in vlans:
                lines.append(f"{v['id']:<6} {v['name']:<10} {v['subnet']:<17} {v['gateway']:<14} {v['dhcp_range']:<28} {v['isolation']}")
            return {"command": cmd_line, "output": "\n".join(lines), "prompt": prompt}
        if sub in ("interfaces", "int", "ip"):
            target_dev = _find_device(args[1], devices) if len(args) > 1 else (ctx or devices[0])
            if not target_dev:
                return {"command": cmd_line, "output": f"Device '{args[1]}' not found.", "prompt": prompt}
            lines = [f"Interfaces for {target_dev['hostname']} ({target_dev['ip_address']}):"]
            for i in target_dev.get("interfaces", []):
                lines.append(f"  {i.get('name',''):<18} {i.get('ip',''):<24} VLAN {i.get('vlan',''):<16} {i.get('speed',''):<12} {i.get('status','').upper()}")
            return {"command": cmd_line, "output": "\n".join(lines), "prompt": prompt}
        if sub in ("run", "running-config", "config"):
            target_dev = _find_device(args[1], devices) if len(args) > 1 else (ctx or devices[0])
            if not target_dev:
                return {"command": cmd_line, "output": f"Device '{args[1]}' not found.", "prompt": prompt}
            return {"command": cmd_line, "output": target_dev["config_text"] or "(No config stored)", "prompt": prompt}
        if sub in ("firewall", "fw", "acl"):
            lines = [f"{'#':<5} {'IFACE':<8} {'ACTION':<7} {'PROTO':<9} {'SOURCE':<16} {'DEST':<16} {'PORT':<16} {'DESCRIPTION'}"]
            lines.append("-" * 112)
            for r in fw_rules:
                en = "" if r["enabled"] else "[OFF] "
                lines.append(
                    f"{r['rule_order']:<5} {r['interface_name']:<8} {r['action']:<7} {r['protocol']:<9} "
                    f"{r['source']:<16} {r['destination']:<16} {r['dest_port']:<16} {en}{r['description']}"
                )
            return {"command": cmd_line, "output": "\n".join(lines), "prompt": prompt}
        if sub == "dhcp":
            lines = [f"{'VLAN':<6} {'HOSTNAME':<22} {'IP ADDRESS':<16} {'MAC':<20} {'TYPE':<9} {'EXPIRES'}"]
            lines.append("-" * 92)
            for l in dhcp:
                lines.append(f"{str(l['vlan_id']):<6} {l['hostname']:<22} {l['ip_address']:<16} {l['mac_address']:<20} {l['lease_type']:<9} {l['expires_at']}")
            return {"command": cmd_line, "output": "\n".join(lines), "prompt": prompt}

    if cmd == "nmap":
        target = args[-1] if args else (ctx["id"] if ctx else "fw-core")
        dev = _find_device(target, devices)
        if not dev:
            return {"command": cmd_line, "output": f"Failed to resolve '{target}'.", "prompt": prompt}
        if dev["status"] == "offline":
            return {"command": cmd_line, "output": f"Note: Host {dev['ip_address']} seems down (100% packet loss).", "prompt": prompt}
        lines = [f"Nmap scan report for {dev['hostname']} ({dev['ip_address']})", f"Host is up ({dev['latency_ms']/1000:.4f}s latency).", "", f"{'PORT':<12} {'PROTO':<10} {'STATE':<10} {'SERVICE'}"]
        for s in dev.get("services", []):
            lines.append(f"{str(s.get('port','')):<12} {s.get('proto',''):<10} {s.get('state','open'):<10} {s.get('name','')}")
        return {"command": cmd_line, "output": "\n".join(lines), "prompt": prompt}

    if cmd == "df":
        lines = [f"{'DEVICE':<18} {'ROLE':<24} {'USED %':<9} {'TEMP':<8} {'STATUS'}"]
        lines.append("-" * 74)
        for d in devices:
            flag = " [WARN]" if d["disk_pct"] >= 78 else ""
            lines.append(f"{d['hostname']:<18} {d['device_type'].upper():<24} {d['disk_pct']:.1f}%     {d['temp_c']:.0f}°C     {d['status'].upper()}{flag}")
        return {"command": cmd_line, "output": "\n".join(lines), "prompt": prompt}

    if cmd in ("systemctl", "netstat"):
        lines = [f"{'DEVICE':<16} {'SERVICE':<24} {'PORT':<12} {'PROTO':<10} {'STATE'}"]
        lines.append("-" * 76)
        for d in devices:
            if d["status"] == "offline":
                lines.append(f"{d['id']:<16} {'(HOST OFFLINE)':<24} {'-':<12} {'-':<10} DOWN")
                continue
            for s in d.get("services", [])[:3]:
                lines.append(f"{d['id']:<16} {s.get('name','')[:23]:<24} {str(s.get('port','')):<12} {s.get('proto',''):<10} {s.get('state','active').upper()}")
        return {"command": cmd_line, "output": "\n".join(lines), "prompt": prompt}

    return {
        "command": cmd_line,
        "output": f"Command not recognized: '{cmd_line}'. Type 'help' for available lab commands.",
        "prompt": prompt,
    }
