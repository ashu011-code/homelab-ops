/* Core state, API helper, router, drawer, modal, toast, and SVG chart helpers */
window.App = {
  view: "dashboard",
  devices: [],
  vlans: [],
  tickets: [],
  runbooks: [],
  overview: null,
  pollTimer: null,
  views: {},

  async api(path, opts = {}) {
    const config = {
      headers: { "Content-Type": "application/json" },
      ...opts,
    };
    if (config.body && typeof config.body === "object") {
      config.body = JSON.stringify(config.body);
    }
    const res = await fetch(path, config);
    if (!res.ok) {
      let msg = `HTTP ${res.status}`;
      try {
        const err = await res.json();
        msg = err.error || msg;
      } catch (_) {}
      throw new Error(msg);
    }
    const ct = res.headers.get("content-type") || "";
    return ct.includes("application/json") ? res.json() : res.text();
  },

  esc(str) {
    return String(str ?? "")
      .replace(/&/g, "&amp;")
      .replace(/</g, "&lt;")
      .replace(/>/g, "&gt;")
      .replace(/"/g, "&quot;")
      .replace(/'/g, "&#39;");
  },

  fmtUptime(sec) {
    sec = Number(sec || 0);
    const d = Math.floor(sec / 86400);
    const h = Math.floor((sec % 86400) / 3600);
    const m = Math.floor((sec % 3600) / 60);
    if (d > 0) return `${d}d ${h}h`;
    if (h > 0) return `${h}h ${m}m`;
    return `${m}m`;
  },

  fmtTime(iso) {
    if (!iso) return "—";
    try {
      const dt = new Date(iso);
      return dt.toLocaleString(undefined, { month: "short", day: "numeric", hour: "2-digit", minute: "2-digit" });
    } catch (_) {
      return iso;
    }
  },

  toast(msg, type = "info") {
    const c = document.getElementById("toast-container");
    const el = document.createElement("div");
    el.className = `toast ${type}`;
    el.textContent = msg;
    c.appendChild(el);
    setTimeout(() => { el.style.opacity = "0"; el.style.transition = "opacity 0.25s"; setTimeout(() => el.remove(), 260); }, 3200);
  },

  openDrawer(title, subtitle, html) {
    document.getElementById("drawer-title").textContent = title;
    document.getElementById("drawer-sub").textContent = subtitle || "";
    document.getElementById("drawer-body").innerHTML = html;
    document.getElementById("drawer").classList.remove("hidden");
    document.getElementById("drawer-backdrop").classList.remove("hidden");
  },

  closeDrawer() {
    document.getElementById("drawer").classList.add("hidden");
    document.getElementById("drawer-backdrop").classList.add("hidden");
  },

  openModal(title, html) {
    document.getElementById("modal-title").textContent = title;
    document.getElementById("modal-body").innerHTML = html;
    document.getElementById("modal-backdrop").classList.remove("hidden");
  },

  closeModal() {
    document.getElementById("modal-backdrop").classList.add("hidden");
  },

  async refreshBadges() {
    try {
      const ov = await this.api("/api/overview");
      this.overview = ov;
      this.devices = ov.devices || [];
      document.getElementById("badge-devices").textContent = ov.counts.devices_total;
      const ab = document.getElementById("badge-alerts");
      ab.textContent = ov.counts.alerts_active;
      ab.classList.toggle("hidden", ov.counts.alerts_active === 0);
      document.getElementById("badge-tickets").textContent = ov.counts.tickets_open;
    } catch (_) {}
  },

  async loadCoreData() {
    const [vlans, devices, tickets, runbooks, ov] = await Promise.all([
      this.api("/api/vlans"),
      this.api("/api/devices"),
      this.api("/api/tickets"),
      this.api("/api/runbooks"),
      this.api("/api/overview"),
    ]);
    this.vlans = vlans;
    this.devices = devices;
    this.tickets = tickets;
    this.runbooks = runbooks;
    this.overview = ov;
    this.refreshBadges();
  },

  meta: {
    dashboard: ["Overview", "Real-time health of your configured home lab network, helpdesk queue, and diagnostics."],
    topology: ["Network Topology", "Interactive L2/L3 home lab map. Drag nodes, filter by VLAN, and click any device to inspect its full config."],
    devices: ["Devices & Configuration", "Every device fully configured — IPs, interfaces, VLANs, firewall rules, DNS records, and DHCP reservations."],
    monitoring: ["Network Monitor", "Live telemetry, sparklines, alert management, fault simulation lab, and real TCP/HTTP/ICMP host probes."],
    helpdesk: ["Helpdesk Tickets", "Track IT incidents, service requests, SLA timers, internal notes, and device/runbook links."],
    troubleshoot: ["PC Troubleshooting Guide", "Interactive runbooks, persistent checklists, guided decision-tree wizard, and BSOD stop code lookup."],
    terminal: ["Lab CLI Console", "Run network diagnostic commands directly against the live home lab SQLite inventory."],
  },

  async navigate(view, opts = {}) {
    if (!this.views[view]) return;
    this.view = view;
    document.querySelectorAll(".nav-item").forEach(btn => btn.classList.toggle("active", btn.dataset.view === view));
    const [title, sub] = this.meta[view] || [view, ""];
    document.getElementById("page-title").textContent = title;
    document.getElementById("page-subtitle").textContent = sub;
    const container = document.getElementById("view-container");
    try {
      await this.views[view].render(container, opts);
    } catch (e) {
      container.innerHTML = `<div class="card"><div class="text-danger">Failed to load view: ${this.esc(e.message)}</div></div>`;
    }
  },

  sparkline(values, color = "#38bdf8", w = 110, h = 28) {
    if (!values || values.length < 2) return `<svg width="${w}" height="${h}"></svg>`;
    const min = Math.min(...values);
    const max = Math.max(...values);
    const span = max - min || 1;
    const pts = values.map((v, i) => {
      const x = (i / (values.length - 1)) * (w - 4) + 2;
      const y = h - 3 - ((v - min) / span) * (h - 6);
      return `${x.toFixed(1)},${y.toFixed(1)}`;
    }).join(" ");
    return `<svg width="${w}" height="${h}" viewBox="0 0 ${w} ${h}"><polyline fill="none" stroke="${color}" stroke-width="1.8" points="${pts}" stroke-linecap="round" stroke-linejoin="round"/></svg>`;
  },

  lineChart(series, labels, height = 190) {
    const w = 640;
    const pad = { l: 42, r: 16, t: 14, b: 24 };
    const allVals = series.flatMap(s => s.data.map(Number).filter(n => !isNaN(n)));
    const maxVal = Math.max(10, ...allVals) * 1.15;
    const pw = w - pad.l - pad.r;
    const ph = height - pad.t - pad.b;

    const grids = [0, 0.25, 0.5, 0.75, 1].map(t => {
      const y = pad.t + ph * (1 - t);
      const val = (maxVal * t).toFixed(maxVal < 20 ? 1 : 0);
      return `<line x1="${pad.l}" y1="${y}" x2="${w - pad.r}" y2="${y}" stroke="var(--border-soft)" stroke-width="1"/>
              <text x="${pad.l - 6}" y="${y + 4}" text-anchor="end" fill="var(--text-dim)" font-size="10">${val}</text>`;
    }).join("");

    const paths = series.map(s => {
      if (!s.data.length) return "";
      const pts = s.data.map((v, i) => {
        const x = pad.l + (s.data.length === 1 ? pw / 2 : (i / (s.data.length - 1)) * pw);
        const y = pad.t + ph * (1 - Math.max(0, Number(v || 0)) / maxVal);
        return `${x.toFixed(1)},${y.toFixed(1)}`;
      });
      const area = `${pad.l},${pad.t + ph} ${pts.join(" ")} ${pad.l + pw},${pad.t + ph}`;
      return `
        <polygon points="${area}" fill="${s.color}" opacity="0.10"/>
        <polyline fill="none" stroke="${s.color}" stroke-width="2.2" points="${pts.join(" ")}" stroke-linejoin="round" stroke-linecap="round"/>
      `;
    }).join("");

    const step = Math.max(1, Math.floor((labels.length || 1) / 5));
    const xlabels = labels.map((lb, i) => {
      if (i % step !== 0 && i !== labels.length - 1) return "";
      const x = pad.l + (labels.length === 1 ? pw / 2 : (i / (labels.length - 1)) * pw);
      return `<text x="${x}" y="${height - 6}" text-anchor="middle" fill="var(--text-dim)" font-size="10">${this.esc(lb)}</text>`;
    }).join("");

    return `<svg viewBox="0 0 ${w} ${height}" style="width:100%;height:${height}px;display:block;">${grids}${paths}${xlabels}</svg>`;
  },

  copyText(txt, label = "Copied to clipboard") {
    if (navigator.clipboard) {
      navigator.clipboard.writeText(txt).then(() => this.toast(label, "success")).catch(() => this._fallbackCopy(txt, label));
    } else {
      this._fallbackCopy(txt, label);
    }
  },

  _fallbackCopy(txt, label) {
    const ta = document.createElement("textarea");
    ta.value = txt;
    document.body.appendChild(ta);
    ta.select();
    document.execCommand("copy");
    ta.remove();
    this.toast(label, "success");
  },

  downloadFile(name, content, type = "text/plain") {
    const blob = new Blob([content], { type });
    const a = document.createElement("a");
    a.href = URL.createObjectURL(blob);
    a.download = name;
    a.click();
    URL.revokeObjectURL(a.href);
  },

  deviceTypeEmoji(type) {
    const map = { modem: "🌐", firewall: "🛡", switch: "🔀", ap: "📶", server: "🖥", nas: "💾", dns: "🧭", monitor: "📊", dmz: "🧱", workstation: "💻", laptop: "⌨", printer: "🖨", iot: "🏠" };
    return map[type] || "⬡";
  },

  async init() {
    // Theme restore
    const savedTheme = localStorage.getItem("netpulse_theme") || "dark";
    document.documentElement.setAttribute("data-theme", savedTheme);
    document.getElementById("theme-toggle").textContent = savedTheme === "dark" ? "☾" : "☀";

    document.getElementById("theme-toggle").onclick = () => {
      const next = document.documentElement.getAttribute("data-theme") === "dark" ? "light" : "dark";
      document.documentElement.setAttribute("data-theme", next);
      localStorage.setItem("netpulse_theme", next);
      document.getElementById("theme-toggle").textContent = next === "dark" ? "☾" : "☀";
    };

    document.querySelectorAll(".nav-item").forEach(btn => {
      btn.addEventListener("click", () => this.navigate(btn.dataset.view));
    });

    document.getElementById("drawer-close").onclick = () => this.closeDrawer();
    document.getElementById("drawer-backdrop").onclick = () => this.closeDrawer();
    document.getElementById("modal-close").onclick = () => this.closeModal();
    document.getElementById("modal-backdrop").onclick = (e) => { if (e.target.id === "modal-backdrop") this.closeModal(); };

    document.getElementById("btn-export-net").onclick = () => {
      window.location.href = "/api/export/network";
      this.toast("Exported homelab-network-config.json", "success");
    };

    document.getElementById("btn-refresh").onclick = async () => {
      await this.loadCoreData();
      this.navigate(this.view);
      this.toast("Data refreshed", "success");
    };

    document.getElementById("btn-quick-ticket").onclick = () => {
      if (window.App.views.helpdesk) window.App.views.helpdesk.openNewTicketModal();
    };

    await this.loadCoreData();
    this.navigate("dashboard");

    // Live polling every 4 seconds
    this.pollTimer = setInterval(async () => {
      await this.refreshBadges();
      const v = this.views[this.view];
      if (v && typeof v.onTick === "function") {
        try { await v.onTick(); } catch (_) {}
      }
    }, 4000);
  },
};

document.addEventListener("DOMContentLoaded", () => App.init());
