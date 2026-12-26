App.views.monitoring = {
  tab: "live",

  async render(container, opts = {}) {
    if (opts.tab) this.tab = opts.tab;
    const [devices, agg, alerts, probes] = await Promise.all([
      App.api("/api/devices"),
      App.api("/api/metrics/aggregate"),
      App.api("/api/alerts"),
      App.api("/api/probes"),
    ]);
    App.devices = devices;

    let body = "";
    if (this.tab === "live") {
      const labels = agg.map(p => (p.ts || "").slice(11, 16));
      const activeAlerts = alerts.filter(a => a.status !== "resolved");
      body = `
        <div class="grid-even">
          <div class="card" style="margin:0;">
            <div class="card-header">
              <div><h3 class="card-title">Fleet Bandwidth (RX / TX Mbps)</h3><div class="card-sub">Sum across all home lab nodes</div></div>
              <span class="badge badge-online">LIVE</span>
            </div>
            ${App.lineChart([
              { color: "#38bdf8", data: agg.map(p => p.total_rx) },
              { color: "#818cf8", data: agg.map(p => p.total_tx) },
            ], labels, 175)}
          </div>
          <div class="card" style="margin:0;">
            <div class="card-header">
              <div><h3 class="card-title">Average Latency (ms) & CPU (%)</h3><div class="card-sub">Amber = RTT ms · Emerald = Avg CPU %</div></div>
              <span class="mono muted" style="font-size:11.5px;">${agg.length ? agg[agg.length - 1].avg_latency : 0} ms avg</span>
            </div>
            ${App.lineChart([
              { color: "#f59e0b", data: agg.map(p => p.avg_latency) },
              { color: "#34d399", data: agg.map(p => p.avg_cpu) },
            ], labels, 175)}
          </div>
        </div>

        <div class="card">
          <div class="card-header">
            <div><h3 class="card-title">Device Telemetry Matrix</h3><div class="card-sub">Click any device to inspect config or inject a simulated fault</div></div>
            <span class="badge badge-info">${devices.length} monitored nodes</span>
          </div>
          <div class="table-wrap">
            <table>
              <thead><tr><th>Device</th><th>Status</th><th>RTT / Loss</th><th>CPU</th><th>RAM</th><th>Disk</th><th>RX / TX</th><th>Uptime</th><th>Fault Sim</th></tr></thead>
              <tbody>
                ${devices.map(d => {
                  const barColor = (v) => v >= 85 ? "#f43f5e" : (v >= 70 ? "#f59e0b" : "#34d399");
                  return `
                    <tr>
                      <td class="clickable" onclick="App.views.devices.openDeviceDrawer('${App.esc(d.id)}')">
                        <div style="font-weight:700;">${App.esc(d.display_name)}</div>
                        <div class="mono dim" style="font-size:11px;">${App.esc(d.ip_address)} · VLAN ${d.vlan_id}</div>
                      </td>
                      <td><span class="badge badge-${App.esc(d.status)}">${App.esc(d.status)}</span></td>
                      <td class="mono">
                        <span class="${d.latency_ms > 50 ? 'text-warn' : ''}">${d.status === 'offline' ? 'TIMEOUT' : `${d.latency_ms.toFixed(1)} ms`}</span>
                        <div class="dim" style="font-size:11px;">${d.packet_loss.toFixed(0)}% loss</div>
                      </td>
                      <td><div class="mono" style="font-size:11px;">${d.cpu_pct.toFixed(0)}%</div><div class="bar"><div class="bar-fill" style="width:${d.cpu_pct}%;background:${barColor(d.cpu_pct)};"></div></div></td>
                      <td><div class="mono" style="font-size:11px;">${d.ram_pct.toFixed(0)}%</div><div class="bar"><div class="bar-fill" style="width:${d.ram_pct}%;background:${barColor(d.ram_pct)};"></div></div></td>
                      <td><div class="mono" style="font-size:11px;">${d.disk_pct.toFixed(0)}%</div><div class="bar"><div class="bar-fill" style="width:${d.disk_pct}%;background:${barColor(d.disk_pct)};"></div></div></td>
                      <td class="mono" style="font-size:11.5px;">↓${d.rx_mbps.toFixed(1)}<div class="dim">↑${d.tx_mbps.toFixed(1)}</div></td>
                      <td class="mono" style="font-size:11.5px;">${d.uptime_pct.toFixed(2)}%<div class="dim">${App.fmtUptime(d.uptime_seconds)}</div></td>
                      <td>
                        <select style="font-size:11.5px;padding:4px 6px;width:128px;" onchange="App.views.monitoring.setFault('${App.esc(d.id)}', this.value)">
                          <option value="none" ${d.fault_mode === 'none' ? 'selected' : ''}>Healthy</option>
                          <option value="down" ${d.fault_mode === 'down' ? 'selected' : ''}>Link Down</option>
                          <option value="high_latency" ${d.fault_mode === 'high_latency' ? 'selected' : ''}>High Latency</option>
                          <option value="packet_loss" ${d.fault_mode === 'packet_loss' ? 'selected' : ''}>Packet Loss</option>
                          <option value="high_cpu" ${d.fault_mode === 'high_cpu' ? 'selected' : ''}>High CPU</option>
                          <option value="disk_full" ${d.fault_mode === 'disk_full' ? 'selected' : ''}>Disk Full</option>
                        </select>
                      </td>
                    </tr>`;
                }).join("")}
              </tbody>
            </table>
          </div>
        </div>
        ${activeAlerts.length ? `<div class="muted" style="font-size:12px;">${activeAlerts.length} active/acknowledged alert(s). Open the <strong>Alerts & Incidents</strong> tab to acknowledge or escalate.</div>` : ""}
      `;
    } else if (this.tab === "alerts") {
      body = `
        <div class="card">
          <div class="card-header">
            <div><h3 class="card-title">Alerts & Incident Feed</h3><div class="card-sub">Threshold alerts fire automatically when latency, packet loss, CPU, disk, or link-down events occur</div></div>
          </div>
          ${alerts.length ? alerts.map(a => `
            <div class="alert-row" style="opacity:${a.status === 'resolved' ? 0.58 : 1}">
              <div style="flex:1;min-width:0;">
                <div style="display:flex;align-items:center;gap:6px;margin-bottom:4px;flex-wrap:wrap;">
                  <span class="badge badge-${App.esc(a.severity)}">${App.esc(a.severity)}</span>
                  <span class="badge badge-${App.esc(a.status)}">${App.esc(a.status)}</span>
                  <strong>${App.esc(a.title)}</strong>
                  <span class="mono dim" style="font-size:11.5px;">${App.esc(a.metric)}</span>
                </div>
                <div style="font-size:12.5px;" class="muted">${App.esc(a.message)}</div>
                <div class="dim" style="font-size:11px;margin-top:4px;">${App.esc(a.device_name || a.device_id || 'Lab')} · ${App.fmtTime(a.created_at)}</div>
              </div>
              <div class="section-actions">
                ${a.ticket_id
                  ? `<button class="btn btn-secondary btn-xs mono" onclick="App.views.helpdesk.openTicketDrawer('${App.esc(a.ticket_id)}')">${App.esc(a.ticket_id)}</button>`
                  : `<button class="btn btn-primary btn-xs" onclick="App.views.monitoring.createTicketFromAlert(${a.id})">+ Ticket</button>`
                }
                ${a.status === 'active' ? `<button class="btn btn-secondary btn-xs" onclick="App.views.monitoring.alertAction(${a.id}, 'ack')">Ack</button>` : ""}
                ${a.status !== 'resolved' ? `<button class="btn btn-success btn-xs" onclick="App.views.monitoring.alertAction(${a.id}, 'resolve')">Resolve</button>` : ""}
              </div>
            </div>
          `).join("") : `<div class="empty-state">No alerts recorded.</div>`}
        </div>
      `;
    } else if (this.tab === "probe") {
      body = `
        <div class="card">
          <div class="card-header">
            <div><h3 class="card-title">Live Host Connectivity Probe (Real OS Socket / ICMP / HTTP)</h3><div class="card-sub">Executes a real network check directly from your Python server — test localhost, LAN devices, or ports</div></div>
          </div>
          <form id="adhoc-probe-form" class="toolbar" style="margin-bottom:10px;">
            <input name="host" placeholder="Host or IP (e.g. 127.0.0.1)" value="127.0.0.1" style="max-width:220px;" required />
            <input name="port" type="number" placeholder="Port" value="8080" style="max-width:100px;" />
            <select name="protocol" style="max-width:130px;">
              <option value="tcp">TCP Port</option>
              <option value="http">HTTP GET</option>
              <option value="https">HTTPS GET</option>
              <option value="icmp">ICMP Ping</option>
            </select>
            <button type="submit" class="btn btn-primary btn-sm">Run Live Probe</button>
          </form>
          <div id="adhoc-probe-result" class="hidden"></div>
        </div>

        <div class="card">
          <div class="card-header">
            <div><h3 class="card-title">Saved Probe Targets</h3><div class="card-sub">Store real IPs/ports you want to monitor continuously</div></div>
            <button class="btn btn-secondary btn-sm" onclick="App.views.monitoring.openProbeModal()">+ Save Target</button>
          </div>
          <div class="table-wrap">
            <table>
              <thead><tr><th>Name</th><th>Target</th><th>Protocol</th><th>Status</th><th>Latency</th><th>Last Result</th><th>Actions</th></tr></thead>
              <tbody>
                ${probes.map(p => `
                  <tr>
                    <td><strong>${App.esc(p.name)}</strong></td>
                    <td class="mono">${App.esc(p.host)}${p.protocol === 'icmp' ? '' : ':' + p.port}</td>
                    <td><span class="badge badge-vlan">${App.esc(p.protocol.toUpperCase())}</span></td>
                    <td><span class="badge badge-${p.last_status === 'up' ? 'up' : (p.last_status === 'down' ? 'down' : 'info')}">${App.esc(p.last_status)}</span></td>
                    <td class="mono">${p.last_latency_ms != null ? p.last_latency_ms + ' ms' : '—'}</td>
                    <td class="muted" style="font-size:12px;">${App.esc(p.last_message)}</td>
                    <td>
                      <div class="section-actions">
                        <button class="btn btn-secondary btn-xs" onclick="App.views.monitoring.runSavedProbe(${p.id})">Run</button>
                        <button class="btn btn-danger btn-xs" onclick="App.views.monitoring.deleteProbe(${p.id})">Del</button>
                      </div>
                    </td>
                  </tr>
                `).join("")}
              </tbody>
            </table>
          </div>
        </div>
      `;
    }

    container.innerHTML = `
      <div class="tabs">
        <button class="tab ${this.tab === 'live' ? 'active' : ''}" data-mt="live">Live Telemetry & Fault Lab</button>
        <button class="tab ${this.tab === 'alerts' ? 'active' : ''}" data-mt="alerts">Alerts & Incidents (${alerts.filter(a => a.status !== 'resolved').length})</button>
        <button class="tab ${this.tab === 'probe' ? 'active' : ''}" data-mt="probe">Real Host Probe Tool</button>
      </div>
      ${body}
    `;

    container.querySelectorAll("[data-mt]").forEach(b => {
      b.onclick = () => { this.tab = b.dataset.mt; this.render(container); };
    });

    const pf = container.querySelector("#adhoc-probe-form");
    if (pf) {
      pf.onsubmit = async (e) => {
        e.preventDefault();
        const data = Object.fromEntries(new FormData(e.target).entries());
        const out = container.querySelector("#adhoc-probe-result");
        out.classList.remove("hidden");
        out.innerHTML = `<div class="alert-row"><span class="muted">Running live probe...</span></div>`;
        try {
          const res = await App.api("/api/probes/run", { method: "POST", body: data });
          out.innerHTML = `<div class="alert-row"><div style="display:flex;gap:8px;align-items:center;"><span class="badge badge-${res.status === 'up' ? 'up' : 'down'}">${App.esc(res.status)}</span><span class="mono" style="font-size:12.5px;">${App.esc(res.message)}</span></div></div>`;
        } catch (err) {
          out.innerHTML = `<div class="alert-row text-danger">${App.esc(err.message)}</div>`;
        }
      };
    }
  },

  async onTick() {
    if (this.tab === "live") {
      const c = document.getElementById("view-container");
      if (c && App.view === "monitoring") await this.render(c);
    }
  },

  async setFault(deviceId, faultMode) {
    try {
      await App.api(`/api/devices/${encodeURIComponent(deviceId)}/fault`, { method: "POST", body: { fault_mode: faultMode } });
      App.toast(faultMode === "none" ? `${deviceId} restored to healthy` : `Injected '${faultMode}' on ${deviceId}`, faultMode === "none" ? "success" : "warning");
      await App.refreshBadges();
      this.render(document.getElementById("view-container"));
    } catch (e) { App.toast(e.message, "error"); }
  },

  async alertAction(id, action) {
    await App.api(`/api/alerts/${id}/${action}`, { method: "POST" });
    App.toast(`Alert ${action === 'ack' ? 'acknowledged' : 'resolved'}`, "success");
    await App.refreshBadges();
    this.render(document.getElementById("view-container"));
  },

  async createTicketFromAlert(id) {
    try {
      const res = await App.api(`/api/alerts/${id}/ticket`, { method: "POST" });
      App.toast(`Created helpdesk ticket ${res.ticket_id}`, "success");
      await App.refreshBadges();
      App.navigate(App.view);
    } catch (e) { App.toast(e.message, "error"); }
  },

  openProbeModal() {
    App.openModal("Save Real Probe Target", `
      <form id="probe-save-form" class="form-grid">
        <label class="field full">Name<input name="name" required placeholder="e.g. Home Router Web UI"/></label>
        <label class="field">Host / IP<input name="host" required placeholder="127.0.0.1"/></label>
        <label class="field">Port<input name="port" type="number" value="8080"/></label>
        <label class="field">Protocol<select name="protocol"><option value="tcp">TCP</option><option value="http">HTTP</option><option value="https">HTTPS</option><option value="icmp">ICMP</option></select></label>
        <div class="full" style="display:flex;justify-content:flex-end;gap:8px;">
          <button type="button" class="btn btn-secondary" onclick="App.closeModal()">Cancel</button>
          <button type="submit" class="btn btn-primary">Save Target</button>
        </div>
      </form>
    `);
    document.getElementById("probe-save-form").onsubmit = async (e) => {
      e.preventDefault();
      await App.api("/api/probes", { method: "POST", body: Object.fromEntries(new FormData(e.target).entries()) });
      App.closeModal(); App.toast("Probe target saved", "success"); this.render(document.getElementById("view-container"));
    };
  },

  async runSavedProbe(id) {
    const res = await App.api(`/api/probes/${id}/run`, { method: "POST" });
    App.toast(`${res.name}: ${res.last_status.toUpperCase()}`, res.last_status === "up" ? "success" : "error");
    this.render(document.getElementById("view-container"));
  },

  async deleteProbe(id) {
    await App.api(`/api/probes/${id}`, { method: "DELETE" });
    App.toast("Probe target removed", "success");
    this.render(document.getElementById("view-container"));
  },
};
