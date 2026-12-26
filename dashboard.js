App.views.dashboard = {
  async render(container) {
    const [ov, agg] = await Promise.all([
      App.api("/api/overview"),
      App.api("/api/metrics/aggregate"),
    ]);
    App.overview = ov;
    App.devices = ov.devices || [];

    const labels = agg.map(p => (p.ts || "").slice(11, 16));
    const c = ov.counts;
    const m = ov.metrics;

    container.innerHTML = `
      <div class="kpi-grid">
        <div class="kpi-card">
          <div class="kpi-label">Configured Devices</div>
          <div class="kpi-value">${c.devices_online}<span class="muted" style="font-size:16px"> / ${c.devices_total}</span></div>
          <div class="kpi-meta">
            <span class="badge badge-online">${c.devices_online} up</span>
            ${c.devices_warning ? `<span class="badge badge-warning">${c.devices_warning} warn</span>` : ""}
            ${c.devices_offline ? `<span class="badge badge-offline">${c.devices_offline} down</span>` : ""}
          </div>
        </div>
        <div class="kpi-card">
          <div class="kpi-label">WAN Throughput</div>
          <div class="kpi-value text-primary">${m.wan_rx_mbps} <span style="font-size:14px" class="muted">Mbps ↓</span></div>
          <div class="kpi-meta">Upload: <strong>${m.wan_tx_mbps} Mbps ↑</strong> &nbsp;·&nbsp; ${c.vlans_total} VLANs</div>
        </div>
        <div class="kpi-card">
          <div class="kpi-label">Avg Lab Latency</div>
          <div class="kpi-value text-success">${m.avg_latency_ms} <span style="font-size:14px" class="muted">ms</span></div>
          <div class="kpi-meta">Fleet Uptime SLA: <strong>${m.avg_uptime_pct}%</strong></div>
        </div>
        <div class="kpi-card">
          <div class="kpi-label">Open Helpdesk Tickets</div>
          <div class="kpi-value ${c.tickets_critical ? 'text-danger' : 'text-warn'}">${c.tickets_open}</div>
          <div class="kpi-meta">${c.tickets_critical} critical &nbsp;·&nbsp; ${c.tickets_resolved} resolved</div>
        </div>
        <div class="kpi-card">
          <div class="kpi-label">Active Alerts</div>
          <div class="kpi-value ${c.alerts_active ? 'text-danger' : 'text-success'}">${c.alerts_active}</div>
          <div class="kpi-meta">${c.runbooks_total} troubleshooting runbooks ready</div>
        </div>
      </div>

      <div class="grid-2">
        <div class="card" style="margin:0;">
          <div class="card-header">
            <div>
              <h3 class="card-title">Aggregate Lab Bandwidth (Mbps)</h3>
              <div class="card-sub">RX (cyan) vs TX (indigo) — sampled live every 4 seconds</div>
            </div>
            <button class="btn btn-secondary btn-xs" onclick="App.navigate('monitoring')">Open Monitor →</button>
          </div>
          ${App.lineChart([
            { color: "#38bdf8", data: agg.map(p => p.total_rx) },
            { color: "#818cf8", data: agg.map(p => p.total_tx) },
          ], labels, 195)}
        </div>

        <div class="card" style="margin:0;">
          <div class="card-header">
            <div>
              <h3 class="card-title">Active Monitoring Alerts</h3>
              <div class="card-sub">Escalate directly to Helpdesk with one click</div>
            </div>
            <button class="btn btn-secondary btn-xs" onclick="App.navigate('monitoring')">View All →</button>
          </div>
          ${ov.alerts.length ? ov.alerts.slice(0, 4).map(a => `
            <div class="alert-row">
              <div style="min-width:0;">
                <div style="display:flex;align-items:center;gap:6px;margin-bottom:3px;flex-wrap:wrap;">
                  <span class="badge badge-${App.esc(a.severity)}">${App.esc(a.severity)}</span>
                  <strong style="font-size:12.8px;">${App.esc(a.title)}</strong>
                </div>
                <div class="muted" style="font-size:12px;">${App.esc(a.device_name || "")} ${a.ip_address ? `(${App.esc(a.ip_address)})` : ""} · ${App.esc(a.metric)}</div>
              </div>
              ${a.ticket_id
                ? `<span class="badge badge-info mono">${App.esc(a.ticket_id)}</span>`
                : `<button class="btn btn-secondary btn-xs" onclick="App.views.monitoring.createTicketFromAlert(${a.id})">+ Ticket</button>`
              }
            </div>
          `).join("") : `<div class="empty-state">All systems nominal. No active alerts.</div>`}
        </div>
      </div>

      <div class="grid-even">
        <div class="card" style="margin:0;">
          <div class="card-header">
            <div>
              <h3 class="card-title">Recent Helpdesk Tickets</h3>
              <div class="card-sub">Click any ticket to inspect timeline & update status</div>
            </div>
            <button class="btn btn-secondary btn-xs" onclick="App.navigate('helpdesk')">Open Queue →</button>
          </div>
          <div class="table-wrap">
            <table>
              <thead><tr><th>ID</th><th>Title</th><th>Priority</th><th>Status</th></tr></thead>
              <tbody>
                ${ov.recent_tickets.map(t => `
                  <tr class="clickable" onclick="App.views.helpdesk.openTicketDrawer('${App.esc(t.id)}')">
                    <td class="mono text-primary">${App.esc(t.id)}</td>
                    <td>${App.esc(t.title)}</td>
                    <td><span class="badge badge-${App.esc(t.priority)}">${App.esc(t.priority)}</span></td>
                    <td><span class="badge badge-${App.esc(t.status)}">${App.esc(t.status.replace('_',' '))}</span></td>
                  </tr>
                `).join("")}
              </tbody>
            </table>
          </div>
        </div>

        <div class="card" style="margin:0;">
          <div class="card-header">
            <div>
              <h3 class="card-title">Quick Actions & Lab Health</h3>
              <div class="card-sub">Jump straight into diagnostics or topology</div>
            </div>
          </div>
          <div class="section-actions" style="margin-bottom:14px;">
            <button class="btn btn-secondary btn-sm" onclick="App.navigate('topology')">◈ Topology Map</button>
            <button class="btn btn-secondary btn-sm" onclick="App.navigate('devices')">▤ Device Configs</button>
            <button class="btn btn-secondary btn-sm" onclick="App.navigate('troubleshoot', {tab:'wizard'})">✚ Run PC Wizard</button>
            <button class="btn btn-secondary btn-sm" onclick="App.navigate('terminal')">&gt;_ Open Lab CLI</button>
          </div>
          <div class="table-wrap">
            <table>
              <thead><tr><th>VLAN</th><th>Subnet</th><th>Devices</th><th>Status</th></tr></thead>
              <tbody>
                ${App.vlans.map(v => {
                  const ds = App.devices.filter(d => Number(d.vlan_id) === Number(v.id));
                  const bad = ds.filter(d => d.status !== "online").length;
                  return `
                    <tr class="clickable" onclick="App.navigate('topology', {vlan:${v.id}})">
                      <td><span class="badge badge-vlan" style="border-color:${App.esc(v.color)}">VLAN ${v.id} · ${App.esc(v.name)}</span></td>
                      <td class="mono muted">${App.esc(v.subnet)}</td>
                      <td>${ds.length}</td>
                      <td>${bad ? `<span class="badge badge-warning">${bad} issue</span>` : `<span class="badge badge-online">Healthy</span>`}</td>
                    </tr>`;
                }).join("")}
              </tbody>
            </table>
          </div>
        </div>
      </div>
    `;
  },

  async onTick() {
    const c = document.getElementById("view-container");
    if (c && App.view === "dashboard") {
      await this.render(c);
    }
  },
};
