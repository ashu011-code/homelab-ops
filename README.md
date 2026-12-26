# NetPulse Home Lab Ops

A complete, zero-dependency IT Operations web application combining four integrated modules:

1. **Home Lab Network Manager** — 14 fully configured devices across 6 VLANs, interactive SVG topology map, firewall rules, DNS records, DHCP leases, config export, and built-in Lab CLI console.
2. **IT Helpdesk Ticket System** — Table & Kanban views, CRUD, SLA badges, linked devices/runbooks, public & internal comments, CSV export.
3. **PC Troubleshooting Guide** — 10 interactive runbooks with checklists, Guided Decision-Tree Wizard, BSOD Stop Code lookup, command cheat-sheet, custom runbooks.
4. **Network Monitoring Tool** — Live telemetry charts, active alerts with 1-click ticket escalation, fault simulation lab, and real TCP/HTTP/ICMP host probes.

## Run Locally

Requires **Python 3.10+** (no `pip` packages needed):

```powershell
cd C:\Users\Lenovo\.gemini\antigravity\scratch\homelab-ops
python run_local.py
```
Or double-click `start.bat`, then open `http://127.0.0.1:8080`.

## Deploy on Vercel

This repo is pre-configured for **Vercel** (`public/` static CDN + `api/index.py` Python serverless function + `vercel.json`).

### Steps (No CLI needed)
1. Create a new GitHub repository (e.g. `homelab-ops`).
2. Upload all files from this folder (excluding `data/*.db*` and `__pycache__`).
3. Go to [vercel.com/new](https://vercel.com/new), import your GitHub repo.
4. Leave all build settings at defaults (**Framework Preset: Other**), and click **Deploy**.

### Important Serverless Notes
- On Vercel, SQLite automatically runs in `/tmp/homelab.db` and seeds itself on cold start. Changes (new tickets, edited devices, alerts) persist while the serverless instance stays warm, **not permanently across cold starts**. For permanent cloud persistence, attach a hosted DB like Neon/Postgres or Turso.
- Private home LAN IPs (`10.10.x.x` / `192.168.x.x`) cannot be probed from Vercel's cloud; use the real probe tool against public endpoints or run `run_local.py` on your own network.
