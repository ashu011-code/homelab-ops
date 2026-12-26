App.views.topology = {
  vlanFilter: "all",
  dragNode: null,

  async render(container, opts = {}) {
    if (opts.vlan) this.vlanFilter = String(opts.vlan);
    const [devices, vlans] = await Promise.all([App.api("/api/devices"), App.api("/api/vlans")]);
    App.devices = devices;
    App.vlans = vlans;

    const vlanMap = Object.fromEntries(vlans.map(v => [String(v.id), v]));
    const visible = this.vlanFilter === "all"
      ? devices
      : devices.filter(d => String(d.vlan_id) === this.vlanFilter || ["isp-modem", "fw-core", "sw-core"].includes(d.id));

    const devMap = Object.fromEntries(devices.map(d => [d.id, d]));

    const links = visible
      .filter(d => d.uplink_device_id && devMap[d.uplink_device_id])
      .map(d => {
        const up = devMap[d.uplink_device_id];
        const broken = d.status === "offline" || up.status === "offline";
        const warn = d.status === "warning" || up.status === "warning";
        const vColor = broken ? "#f43f5e" : (warn ? "#f59e0b" : ((vlanMap[String(d.vlan_id)] || {}).color || "#38bdf8"));
        const flow = broken ? "" : `<line x1="${up.x_pos}" y1="${up.y_pos}" x2="${d.x_pos}" y2="${d.y_pos}" stroke="${vColor}" stroke-width="2" class="topo-link-flow" opacity="0.85"/>`;
        return `
          <line x1="${up.x_pos}" y1="${up.y_pos}" x2="${d.x_pos}" y2="${d.y_pos}" stroke="${vColor}" stroke-width="${broken ? 2.5 : 2}" stroke-opacity="${broken ? 0.85 : 0.32}" ${broken ? 'stroke-dasharray="5 5"' : ""}/>
          ${flow}
          <text x="${(up.x_pos + d.x_pos)/2}" y="${(up.y_pos + d.y_pos)/2 - 4}" text-anchor="middle" fill="var(--text-dim)" font-size="9.5" class="mono">${App.esc((d.uplink_port || "").split(" ")[0])}</text>
        `;
      }).join("");

    const nodes = visible.map(d => {
      const sColor = d.status === "offline" ? "#f43f5e" : (d.status === "warning" ? "#f59e0b" : "#34d399");
      const vColor = (vlanMap[String(d.vlan_id)] || {}).color || "#38bdf8";
      return `
        <g class="topo-node" data-id="${App.esc(d.id)}" transform="translate(${d.x_pos}, ${d.y_pos})">
          <rect x="-66" y="-26" width="132" height="52" rx="10" fill="var(--surface)" stroke="${d.status === 'offline' ? '#f43f5e' : (d.status === 'warning' ? '#f59e0b' : 'var(--border)')}" stroke-width="${d.status === 'online' ? 1.5 : 2.3}"/>
          <rect x="-66" y="-26" width="4" height="52" rx="2" fill="${vColor}"/>
          <circle cx="52" cy="-14" r="4.5" fill="${sColor}"/>
          <text x="-52" y="-6" font-size="13">${App.deviceTypeEmoji(d.device_type)}</text>
          <text x="-31" y="-5" fill="var(--text)" font-size="11.2" font-weight="700">${App.esc(d.hostname.replace('.lab',''))}</text>
          <text x="-52" y="12" fill="var(--text-muted)" font-size="9.8" class="mono">${App.esc(d.ip_address)}</text>
          <text x="58" y="12" text-anchor="end" fill="${sColor}" font-size="9.2" font-weight="700">${d.status === 'offline' ? 'DOWN' : `${d.latency_ms.toFixed(1)}ms`}</text>
        </g>
      `;
    }).join("");

    container.innerHTML = `
      <div class="toolbar" style="justify-content:space-between;">
        <div class="pill-row">
          <button class="chip ${this.vlanFilter === 'all' ? 'active' : ''}" data-vf="all">All VLANs (${devices.length})</button>
          ${vlans.map(v => `<button class="chip ${this.vlanFilter === String(v.id) ? 'active' : ''}" data-vf="${v.id}" style="border-left:3px solid ${App.esc(v.color)}">VLAN ${v.id} ${App.esc(v.name)}</button>`).join("")}
        </div>
        <div class="section-actions">
          <button class="btn btn-secondary btn-sm" onclick="App.views.devices.openDeviceModal()">+ Add Device</button>
          <button class="btn btn-secondary btn-sm" onclick="App.navigate('terminal')">&gt;_ Test in CLI</button>
        </div>
      </div>

      <div class="topology-wrap">
        <svg id="topo-svg" class="topology-svg" viewBox="0 0 1040 520">
          ${links}
          ${nodes}
        </svg>
        <div class="topo-legend">
          <span><strong style="color:#34d399;">●</strong> Online</span>
          <span><strong style="color:#f59e0b;">●</strong> Warning</span>
          <span><strong style="color:#f43f5e;">●</strong> Offline</span>
          <span class="dim">| Drag any node to rearrange (saves position) · Click to inspect full config</span>
        </div>
      </div>
    `;

    container.querySelectorAll("[data-vf]").forEach(btn => {
      btn.onclick = () => {
        this.vlanFilter = btn.dataset.vf;
        this.render(container);
      };
    });

    this.bindDrag(container);
  },

  bindDrag(container) {
    const svg = container.querySelector("#topo-svg");
    if (!svg) return;
    let dragged = null;
    let moved = false;
    let startPt = null;

    const getSvgPt = (evt) => {
      const rect = svg.getBoundingClientRect();
      return {
        x: ((evt.clientX - rect.left) / rect.width) * 1040,
        y: ((evt.clientY - rect.top) / rect.height) * 520,
      };
    };

    svg.querySelectorAll(".topo-node").forEach(el => {
      el.addEventListener("pointerdown", (e) => {
        const id = el.dataset.id;
        const dev = App.devices.find(d => d.id === id);
        if (!dev) return;
        dragged = { el, dev };
        moved = false;
        startPt = getSvgPt(e);
        el.setPointerCapture(e.pointerId);
      });

      el.addEventListener("pointermove", (e) => {
        if (!dragged || dragged.el !== el) return;
        const pt = getSvgPt(e);
        if (Math.abs(pt.x - startPt.x) > 4 || Math.abs(pt.y - startPt.y) > 4) moved = true;
        const nx = Math.max(70, Math.min(970, Math.round(pt.x)));
        const ny = Math.max(36, Math.min(484, Math.round(pt.y)));
        el.setAttribute("transform", `translate(${nx}, ${ny})`);
        dragged.dev.x_pos = nx;
        dragged.dev.y_pos = ny;
      });

      el.addEventListener("pointerup", async (e) => {
        if (!dragged || dragged.el !== el) return;
        const { dev } = dragged;
        dragged = null;
        el.releasePointerCapture(e.pointerId);
        if (moved) {
          try {
            await App.api(`/api/devices/${encodeURIComponent(dev.id)}`, {
              method: "PUT",
              body: { x_pos: dev.x_pos, y_pos: dev.y_pos },
            });
            this.render(container);
          } catch (_) {}
        } else {
          App.views.devices.openDeviceDrawer(dev.id);
        }
      });
    });
  },
};
