App.views.devices = {
  tab: "inventory",
  search: "",
  vlanFilter: "all",

  async render(container, opts = {}) {
    if (opts.tab) this.tab = opts.tab;
    const [devices, vlans, fw, dns, dhcp] = await Promise.all([
      App.api("/api/devices"),
      App.api("/api/vlans"),
      App.api("/api/firewall"),
      App.api("/api/dns"),
      App.api("/api/dhcp"),
    ]);
    App.devices = devices;
    App.vlans = vlans;

    let body = "";
    if (this.tab === "inventory") body = this.renderInventory(devices, vlans);
    else if (this.tab === "vlans") body = this.renderVlans(vlans, devices);
    else if (this.tab === "firewall") body = this.renderFirewall(fw);
    else if (this.tab === "dns") body = this.renderDns(dns);
    else if (this.tab === "dhcp") body = this.renderDhcp(dhcp);

    container.innerHTML = `
      <div class="tabs">
        <button class="tab ${this.tab === 'inventory' ? 'active' : ''}" data-t="inventory">Devices (${devices.length})</button>
        <button class="tab ${this.tab === 'vlans' ? 'active' : ''}" data-t="vlans">VLANs (${vlans.length})</button>
        <button class="tab ${this.tab === 'firewall' ? 'active' : ''}" data-t="firewall">Firewall Rules (${fw.length})</button>
        <button class="tab ${this.tab === 'dns' ? 'active' : ''}" data-t="dns">DNS Records (${dns.length})</button>
        <button class="tab ${this.tab === 'dhcp' ? 'active' : ''}" data-t="dhcp">DHCP Leases (${dhcp.length})</button>
      </div>
      ${body}
    `;

    container.querySelectorAll("[data-t]").forEach(btn => {
      btn.onclick = () => { this.tab = btn.dataset.t; this.render(container); };
    });

    const si = container.querySelector("#dev-search");
    if (si) si.oninput = (e) => { this.search = e.target.value; this.render(container); };
    const vf = container.querySelector("#dev-vlan");
    if (vf) vf.onchange = (e) => { this.vlanFilter = e.target.value; this.render(container); };
  },

  renderInventory(devices, vlans) {
    const q = this.search.toLowerCase().trim();
    const filtered = devices.filter(d => {
      if (this.vlanFilter !== "all" && String(d.vlan_id) !== this.vlanFilter) return false;
      if (!q) return true;
      return [d.hostname, d.display_name, d.ip_address, d.role, d.vendor_model, d.mac_address].join(" ").toLowerCase().includes(q);
    });
    const vmap = Object.fromEntries(vlans.map(v => [v.id, v]));

    return `
      <div class="toolbar" style="justify-content:space-between;">
        <div class="section-actions">
          <input id="dev-search" class="search" placeholder="Search hostname, IP, MAC, role..." value="${App.esc(this.search)}" />
          <select id="dev-vlan">
            <option value="all">All VLANs</option>
            ${vlans.map(v => `<option value="${v.id}" ${this.vlanFilter === String(v.id) ? 'selected' : ''}>VLAN ${v.id} · ${App.esc(v.name)}</option>`).join("")}
          </select>
        </div>
        <button class="btn btn-primary btn-sm" onclick="App.views.devices.openDeviceModal()">+ Add Configured Device</button>
      </div>

      <div class="table-wrap">
        <table>
          <thead><tr><th>Device</th><th>IP / Gateway</th><th>VLAN</th><th>MAC / Uplink</th><th>OS / Model</th><th>Status</th><th>Actions</th></tr></thead>
          <tbody>
            ${filtered.map(d => {
              const v = vmap[d.vlan_id];
              return `
                <tr class="clickable" onclick="App.views.devices.openDeviceDrawer('${App.esc(d.id)}')">
                  <td>
                    <div style="font-weight:700;">${App.deviceTypeEmoji(d.device_type)} ${App.esc(d.display_name)}</div>
                    <div class="mono muted" style="font-size:11.5px;">${App.esc(d.hostname)} · ${App.esc(d.role)}</div>
                  </td>
                  <td class="mono">${App.esc(d.ip_address)}<div class="dim" style="font-size:11px;">gw ${App.esc(d.gateway)}</div></td>
                  <td><span class="badge badge-vlan" style="border-color:${v ? App.esc(v.color) : 'var(--border)'}">VLAN ${d.vlan_id} ${v ? App.esc(v.name) : ''}</span></td>
                  <td class="mono" style="font-size:11.5px;">${App.esc(d.mac_address)}<div class="dim">${App.esc(d.uplink_port)}</div></td>
                  <td><div>${App.esc(d.os_firmware)}</div><div class="dim" style="font-size:11.5px;">${App.esc(d.vendor_model)}</div></td>
                  <td><span class="badge badge-${App.esc(d.status)}">${App.esc(d.status)}</span></td>
                  <td onclick="event.stopPropagation()">
                    <div class="section-actions">
                      <button class="btn btn-secondary btn-xs" onclick="App.views.devices.openDeviceDrawer('${App.esc(d.id)}')">Config</button>
                      <button class="btn btn-secondary btn-xs" onclick="App.views.devices.openDeviceModal('${App.esc(d.id)}')">Edit</button>
                    </div>
                  </td>
                </tr>
              `;
            }).join("")}
          </tbody>
        </table>
      </div>
    `;
  },

  renderVlans(vlans, devices) {
    return `
      <div class="toolbar" style="justify-content:space-between;">
        <div class="muted">Segmented 802.1Q VLAN architecture enforced by <span class="mono">fw-core.lab</span> and <span class="mono">sw-core.lab</span>.</div>
        <button class="btn btn-primary btn-sm" onclick="App.views.devices.openVlanModal()">+ Add VLAN</button>
      </div>
      <div class="grid-3">
        ${vlans.map(v => {
          const count = devices.filter(d => Number(d.vlan_id) === Number(v.id)).length;
          return `
            <div class="card" style="margin:0;border-top:3px solid ${App.esc(v.color)};">
              <div class="card-header" style="margin-bottom:8px;">
                <h3 class="card-title">VLAN ${v.id} · ${App.esc(v.name)}</h3>
                <span class="badge badge-vlan">${count} nodes</span>
              </div>
              <div class="kv-grid">
                <div class="kv"><div class="kv-k">Subnet</div><div class="kv-v mono">${App.esc(v.subnet)}</div></div>
                <div class="kv"><div class="kv-k">Gateway</div><div class="kv-v mono">${App.esc(v.gateway)}</div></div>
                <div class="kv"><div class="kv-k">DHCP Pool</div><div class="kv-v mono" style="font-size:11.5px;">${App.esc(v.dhcp_range)}</div></div>
                <div class="kv"><div class="kv-k">DNS</div><div class="kv-v mono">${App.esc(v.dns_server)}</div></div>
              </div>
              <div style="font-size:12.5px;margin-bottom:6px;">${App.esc(v.purpose)}</div>
              <div class="dim" style="font-size:11.5px;"><strong>Policy:</strong> ${App.esc(v.isolation)}</div>
            </div>
          `;
        }).join("")}
      </div>
    `;
  },

  renderFirewall(rules) {
    return `
      <div class="toolbar" style="justify-content:space-between;">
        <div class="muted">pfSense CE top-down packet filter matrix (first match wins).</div>
        <button class="btn btn-primary btn-sm" onclick="App.views.devices.openFirewallModal()">+ Add Firewall Rule</button>
      </div>
      <div class="table-wrap">
        <table>
          <thead><tr><th>#</th><th>Iface</th><th>Action</th><th>Proto</th><th>Source</th><th>Destination</th><th>Port</th><th>Description</th><th>Hits</th><th>Toggle</th></tr></thead>
          <tbody>
            ${rules.map(r => `
              <tr style="opacity:${r.enabled ? 1 : 0.48}">
                <td class="mono">${r.rule_order}</td>
                <td><span class="badge badge-vlan">${App.esc(r.interface_name)}</span></td>
                <td><span class="badge badge-${App.esc(r.action.toLowerCase())}">${App.esc(r.action)}</span></td>
                <td class="mono">${App.esc(r.protocol)}</td>
                <td class="mono">${App.esc(r.source)}</td>
                <td class="mono">${App.esc(r.destination)}</td>
                <td class="mono">${App.esc(r.dest_port)}</td>
                <td>${App.esc(r.description)}</td>
                <td class="mono muted">${Number(r.hit_count || 0).toLocaleString()}</td>
                <td>
                  <div class="section-actions">
                    <button class="btn btn-secondary btn-xs" onclick="App.views.devices.toggleFw(${r.id}, ${r.enabled ? 0 : 1})">${r.enabled ? 'Disable' : 'Enable'}</button>
                    <button class="btn btn-danger btn-xs" onclick="App.views.devices.deleteRow('/api/firewall/${r.id}')">Del</button>
                  </div>
                </td>
              </tr>
            `).join("")}
          </tbody>
        </table>
      </div>
    `;
  },

  renderDns(records) {
    return `
      <div class="toolbar" style="justify-content:space-between;">
        <div class="muted">Internal local DNS records hosted on <span class="mono">pihole-01.lab (10.10.20.10)</span>.</div>
        <button class="btn btn-primary btn-sm" onclick="App.views.devices.openDnsModal()">+ Add DNS Record</button>
      </div>
      <div class="table-wrap">
        <table>
          <thead><tr><th>Type</th><th>Hostname</th><th>Value / Target</th><th>TTL</th><th>Notes</th><th></th></tr></thead>
          <tbody>
            ${records.map(r => `
              <tr>
                <td><span class="badge badge-info mono">${App.esc(r.record_type)}</span></td>
                <td class="mono text-primary">${App.esc(r.hostname)}</td>
                <td class="mono">${App.esc(r.value)}</td>
                <td class="mono muted">${r.ttl}s</td>
                <td class="muted">${App.esc(r.notes)}</td>
                <td><button class="btn btn-danger btn-xs" onclick="App.views.devices.deleteRow('/api/dns/${r.id}')">Del</button></td>
              </tr>
            `).join("")}
          </tbody>
        </table>
      </div>
    `;
  },

  renderDhcp(leases) {
    return `
      <div class="toolbar" style="justify-content:space-between;">
        <div class="muted">ISC DHCP static reservations and active dynamic leases served by <span class="mono">fw-core.lab</span>.</div>
        <button class="btn btn-primary btn-sm" onclick="App.views.devices.openDhcpModal()">+ Add Reservation</button>
      </div>
      <div class="table-wrap">
        <table>
          <thead><tr><th>VLAN</th><th>Hostname</th><th>IP Address</th><th>MAC Address</th><th>Type</th><th>Expires</th><th></th></tr></thead>
          <tbody>
            ${leases.map(l => `
              <tr>
                <td><span class="badge badge-vlan">VLAN ${l.vlan_id}</span></td>
                <td class="mono">${App.esc(l.hostname)}</td>
                <td class="mono text-primary">${App.esc(l.ip_address)}</td>
                <td class="mono muted">${App.esc(l.mac_address)}</td>
                <td><span class="badge ${l.lease_type === 'static' ? 'badge-online' : 'badge-info'}">${App.esc(l.lease_type)}</span></td>
                <td class="muted">${App.esc(l.expires_at)}</td>
                <td><button class="btn btn-danger btn-xs" onclick="App.views.devices.deleteRow('/api/dhcp/${l.id}')">Del</button></td>
              </tr>
            `).join("")}
          </tbody>
        </table>
      </div>
    `;
  },

  async openDeviceDrawer(id) {
    const dev = await App.api(`/api/devices/${encodeURIComponent(id)}`);
    const specs = Object.entries(dev.specs || {}).map(([k, v]) => `
      <div class="kv"><div class="kv-k">${App.esc(k)}</div><div class="kv-v">${App.esc(v)}</div></div>
    `).join("");

    const html = `
      <div style="display:flex;justify-content:space-between;align-items:center;margin-bottom:14px;flex-wrap:wrap;gap:8px;">
        <div class="section-actions">
          <span class="badge badge-${App.esc(dev.status)}">${App.esc(dev.status)}</span>
          <span class="badge badge-vlan">VLAN ${dev.vlan_id}</span>
          ${dev.fault_mode && dev.fault_mode !== "none" ? `<span class="badge badge-critical">Fault: ${App.esc(dev.fault_mode)}</span>` : ""}
        </div>
        <div class="section-actions">
          <button class="btn btn-secondary btn-xs" onclick="App.navigate('terminal', {cmd:'ping ${App.esc(dev.id)}'})">&gt;_ Ping</button>
          <button class="btn btn-secondary btn-xs" onclick="App.views.devices.openDeviceModal('${App.esc(dev.id)}')">Edit Config</button>
          <button class="btn btn-secondary btn-xs" onclick="App.views.helpdesk.openNewTicketModal({device_id:'${App.esc(dev.id)}', title:'Issue on ${App.esc(dev.hostname)}'})">+ Ticket</button>
          <button class="btn btn-danger btn-xs" onclick="App.views.devices.deleteDevice('${App.esc(dev.id)}')">Delete</button>
        </div>
      </div>

      <div class="kv-grid">
        <div class="kv"><div class="kv-k">IP Address / Mask</div><div class="kv-v mono">${App.esc(dev.ip_address)} / ${App.esc(dev.subnet_mask)}</div></div>
        <div class="kv"><div class="kv-k">Gateway / DNS</div><div class="kv-v mono">${App.esc(dev.gateway)} · ${App.esc(dev.dns_servers)}</div></div>
        <div class="kv"><div class="kv-k">MAC Address</div><div class="kv-v mono">${App.esc(dev.mac_address)}</div></div>
        <div class="kv"><div class="kv-k">Uplink / Location</div><div class="kv-v">${App.esc(dev.uplink_port)} (${App.esc(dev.location)})</div></div>
        <div class="kv"><div class="kv-k">Hardware / Model</div><div class="kv-v">${App.esc(dev.vendor_model)}</div></div>
        <div class="kv"><div class="kv-k">OS / Firmware</div><div class="kv-v">${App.esc(dev.os_firmware)}</div></div>
        <div class="kv"><div class="kv-k">CPU / RAM / Disk / Temp</div><div class="kv-v mono">${dev.cpu_pct}% · ${dev.ram_pct}% · ${dev.disk_pct}% · ${dev.temp_c}°C</div></div>
        <div class="kv"><div class="kv-k">Latency / Loss / Uptime</div><div class="kv-v mono">${dev.latency_ms}ms · ${dev.packet_loss}% · ${App.fmtUptime(dev.uptime_seconds)}</div></div>
      </div>

      ${specs ? `<h4 style="margin:14px 0 8px;font-size:12px;text-transform:uppercase;color:var(--text-muted);">Specifications</h4><div class="kv-grid">${specs}</div>` : ""}

      <h4 style="margin:14px 0 8px;font-size:12px;text-transform:uppercase;color:var(--text-muted);">Interfaces</h4>
      <div class="table-wrap" style="margin-bottom:14px;">
        <table>
          <thead><tr><th>Name</th><th>IP / Link</th><th>VLAN</th><th>Speed</th><th>State</th></tr></thead>
          <tbody>
            ${(dev.interfaces || []).map(i => `
              <tr>
                <td class="mono">${App.esc(i.name)}</td>
                <td class="mono">${App.esc(i.ip)}</td>
                <td class="mono">${App.esc(i.vlan)}</td>
                <td>${App.esc(i.speed)}</td>
                <td><span class="badge badge-${i.status === 'up' ? 'up' : 'down'}">${App.esc(i.status)}</span></td>
              </tr>`).join("")}
          </tbody>
        </table>
      </div>

      <h4 style="margin:14px 0 8px;font-size:12px;text-transform:uppercase;color:var(--text-muted);">Services & Open Ports</h4>
      <div class="pill-row" style="margin-bottom:14px;">
        ${(dev.services || []).map(s => `<span class="badge badge-info mono">${App.esc(s.name)} :${App.esc(s.port)} (${App.esc(s.proto)})</span>`).join("") || `<span class="muted">No services listed</span>`}
      </div>

      <div style="display:flex;justify-content:space-between;align-items:center;margin:14px 0 8px;">
        <h4 style="margin:0;font-size:12px;text-transform:uppercase;color:var(--text-muted);">Running Configuration</h4>
        <div class="section-actions">
          <button class="btn btn-secondary btn-xs" onclick="App.copyText(App.views.devices._lastCfg, 'Config copied!')">Copy</button>
          <button class="btn btn-secondary btn-xs" onclick="App.downloadFile('${App.esc(dev.hostname)}.cfg', App.views.devices._lastCfg)">Download .cfg</button>
        </div>
      </div>
      <pre class="config-block">${App.esc(dev.config_text || "# No config stored")}</pre>
      ${dev.notes ? `<div class="card" style="margin-top:12px;padding:11px 13px;background:var(--surface-2);"><strong>Notes:</strong> ${App.esc(dev.notes)}</div>` : ""}
    `;
    this._lastCfg = dev.config_text || "";
    App.openDrawer(`${App.deviceTypeEmoji(dev.device_type)} ${dev.display_name}`, `${dev.hostname}  ·  ${dev.ip_address}`, html);
  },

  async openDeviceModal(editId = null) {
    const dev = editId ? await App.api(`/api/devices/${encodeURIComponent(editId)}`) : null;
    const html = `
      <form id="device-form" class="form-grid">
        <label class="field">Display Name<input name="display_name" required value="${App.esc(dev?.display_name || '')}" placeholder="e.g. Lab Backup Server"/></label>
        <label class="field">Hostname<input name="hostname" required value="${App.esc(dev?.hostname || '')}" placeholder="e.g. backup-01.lab"/></label>
        <label class="field">Device Type
          <select name="device_type">
            ${["server","firewall","switch","ap","nas","dns","monitor","dmz","workstation","laptop","printer","iot","modem"].map(t => `<option value="${t}" ${dev?.device_type === t ? 'selected' : ''}>${t}</option>`).join("")}
          </select>
        </label>
        <label class="field">VLAN
          <select name="vlan_id">
            ${App.vlans.map(v => `<option value="${v.id}" ${Number(dev?.vlan_id || 30) === Number(v.id) ? 'selected' : ''}>VLAN ${v.id} · ${App.esc(v.name)}</option>`).join("")}
          </select>
        </label>
        <label class="field">IP Address<input name="ip_address" required value="${App.esc(dev?.ip_address || '10.10.20.99')}"/></label>
        <label class="field">Gateway<input name="gateway" required value="${App.esc(dev?.gateway || '10.10.20.1')}"/></label>
        <label class="field">MAC Address<input name="mac_address" required value="${App.esc(dev?.mac_address || 'BC:24:11:20:00:99')}"/></label>
        <label class="field">Uplink Port<input name="uplink_port" value="${App.esc(dev?.uplink_port || 'Gi1/0/20')}"/></label>
        <label class="field">Vendor / Model<input name="vendor_model" value="${App.esc(dev?.vendor_model || 'Custom Node')}"/></label>
        <label class="field">OS / Firmware<input name="os_firmware" value="${App.esc(dev?.os_firmware || 'Ubuntu 24.04 LTS')}"/></label>
        <label class="field full">Role<input name="role" value="${App.esc(dev?.role || 'Homelab Service Node')}"/></label>
        <label class="field full">Running Configuration Text<textarea name="config_text" class="mono" style="min-height:130px;font-size:12px;">${App.esc(dev?.config_text || '')}</textarea></label>
        <label class="field full">Notes<input name="notes" value="${App.esc(dev?.notes || '')}"/></label>
        <div class="full" style="display:flex;justify-content:flex-end;gap:8px;margin-top:6px;">
          <button type="button" class="btn btn-secondary" onclick="App.closeModal()">Cancel</button>
          <button type="submit" class="btn btn-primary">${dev ? 'Save Changes' : 'Create Device'}</button>
        </div>
      </form>
    `;
    App.openModal(dev ? `Edit ${dev.hostname}` : "Add Configured Device", html);
    document.getElementById("device-form").onsubmit = async (e) => {
      e.preventDefault();
      const data = Object.fromEntries(new FormData(e.target).entries());
      data.vlan_id = Number(data.vlan_id);
      try {
        if (dev) {
          await App.api(`/api/devices/${encodeURIComponent(dev.id)}`, { method: "PUT", body: data });
          App.toast("Device configuration updated", "success");
        } else {
          await App.api("/api/devices", { method: "POST", body: data });
          App.toast("New device added to lab inventory", "success");
        }
        App.closeModal();
        App.closeDrawer();
        await App.loadCoreData();
        App.navigate(App.view);
      } catch (err) { App.toast(err.message, "error"); }
    };
  },

  async deleteDevice(id) {
    if (!confirm(`Delete device '${id}' from inventory?`)) return;
    try {
      await App.api(`/api/devices/${encodeURIComponent(id)}`, { method: "DELETE" });
      App.closeDrawer();
      App.toast("Device deleted", "success");
      await App.loadCoreData();
      App.navigate(App.view);
    } catch (e) { App.toast(e.message, "error"); }
  },

  openVlanModal() {
    App.openModal("Add VLAN", `
      <form id="vlan-form" class="form-grid">
        <label class="field">VLAN ID<input name="id" type="number" required placeholder="60"/></label>
        <label class="field">Name<input name="name" required placeholder="LAB-TEST"/></label>
        <label class="field">Subnet<input name="subnet" required placeholder="10.10.60.0/24"/></label>
        <label class="field">Gateway<input name="gateway" required placeholder="10.10.60.1"/></label>
        <label class="field">DHCP Range<input name="dhcp_range" value="10.10.60.100 - 10.10.60.200"/></label>
        <label class="field">Color<input name="color" type="color" value="#06b6d4" style="height:36px;padding:3px;"/></label>
        <label class="field full">Purpose<input name="purpose" required placeholder="Sandbox testing subnet"/></label>
        <label class="field full">Isolation Policy<input name="isolation" value="Isolated from LAN & MGMT"/></label>
        <div class="full" style="display:flex;justify-content:flex-end;gap:8px;">
          <button type="button" class="btn btn-secondary" onclick="App.closeModal()">Cancel</button>
          <button type="submit" class="btn btn-primary">Create VLAN</button>
        </div>
      </form>
    `);
    document.getElementById("vlan-form").onsubmit = async (e) => {
      e.preventDefault();
      try {
        await App.api("/api/vlans", { method: "POST", body: Object.fromEntries(new FormData(e.target).entries()) });
        App.closeModal(); App.toast("VLAN created", "success"); App.navigate("devices");
      } catch (err) { App.toast(err.message, "error"); }
    };
  },

  openFirewallModal() {
    App.openModal("Add Firewall Rule", `
      <form id="fw-form" class="form-grid">
        <label class="field">Rule Order<input name="rule_order" type="number" value="135"/></label>
        <label class="field">Interface<select name="interface_name"><option>LAN</option><option>IOT</option><option>GUEST</option><option>DMZ</option><option>MGMT</option><option>WAN</option></select></label>
        <label class="field">Action<select name="action"><option>ALLOW</option><option>BLOCK</option></select></label>
        <label class="field">Protocol<select name="protocol"><option>TCP</option><option>UDP</option><option>TCP/UDP</option><option>ICMP</option><option>ANY</option></select></label>
        <label class="field">Source<input name="source" value="10.10.30.0/24"/></label>
        <label class="field">Destination<input name="destination" value="10.10.20.40"/></label>
        <label class="field">Dest Port<input name="dest_port" value="443"/></label>
        <label class="field full">Description<input name="description" required placeholder="Allow LAN HTTPS to Docker"/></label>
        <div class="full" style="display:flex;justify-content:flex-end;gap:8px;">
          <button type="button" class="btn btn-secondary" onclick="App.closeModal()">Cancel</button>
          <button type="submit" class="btn btn-primary">Add Rule</button>
        </div>
      </form>
    `);
    document.getElementById("fw-form").onsubmit = async (e) => {
      e.preventDefault();
      try {
        await App.api("/api/firewall", { method: "POST", body: Object.fromEntries(new FormData(e.target).entries()) });
        App.closeModal(); App.toast("Firewall rule added", "success"); App.navigate("devices");
      } catch (err) { App.toast(err.message, "error"); }
    };
  },

  openDnsModal() {
    App.openModal("Add DNS Record", `
      <form id="dns-form" class="form-grid">
        <label class="field">Type<select name="record_type"><option>A</option><option>CNAME</option><option>TXT</option></select></label>
        <label class="field">Hostname<input name="hostname" required placeholder="app.lab"/></label>
        <label class="field">Value / IP<input name="value" required placeholder="10.10.20.40"/></label>
        <label class="field">TTL (s)<input name="ttl" type="number" value="300"/></label>
        <label class="field full">Notes<input name="notes" placeholder="Internal service alias"/></label>
        <div class="full" style="display:flex;justify-content:flex-end;gap:8px;">
          <button type="button" class="btn btn-secondary" onclick="App.closeModal()">Cancel</button>
          <button type="submit" class="btn btn-primary">Add Record</button>
        </div>
      </form>
    `);
    document.getElementById("dns-form").onsubmit = async (e) => {
      e.preventDefault();
      try {
        await App.api("/api/dns", { method: "POST", body: Object.fromEntries(new FormData(e.target).entries()) });
        App.closeModal(); App.toast("DNS record added", "success"); App.navigate("devices");
      } catch (err) { App.toast(err.message, "error"); }
    };
  },

  openDhcpModal() {
    App.openModal("Add DHCP Reservation", `
      <form id="dhcp-form" class="form-grid">
        <label class="field">VLAN ID<input name="vlan_id" type="number" value="30"/></label>
        <label class="field">Hostname<input name="hostname" required placeholder="lab-node.lab"/></label>
        <label class="field">IP Address<input name="ip_address" required placeholder="10.10.30.155"/></label>
        <label class="field">MAC Address<input name="mac_address" required placeholder="AA:BB:CC:DD:EE:01"/></label>
        <div class="full" style="display:flex;justify-content:flex-end;gap:8px;">
          <button type="button" class="btn btn-secondary" onclick="App.closeModal()">Cancel</button>
          <button type="submit" class="btn btn-primary">Save Lease</button>
        </div>
      </form>
    `);
    document.getElementById("dhcp-form").onsubmit = async (e) => {
      e.preventDefault();
      try {
        await App.api("/api/dhcp", { method: "POST", body: Object.fromEntries(new FormData(e.target).entries()) });
        App.closeModal(); App.toast("DHCP lease saved", "success"); App.navigate("devices");
      } catch (err) { App.toast(err.message, "error"); }
    };
  },

  async toggleFw(id, enabled) {
    await App.api(`/api/firewall/${id}`, { method: "PUT", body: { enabled: Boolean(enabled) } });
    App.toast(`Rule ${enabled ? 'enabled' : 'disabled'}`, "success");
    App.navigate("devices");
  },

  async deleteRow(endpoint) {
    await App.api(endpoint, { method: "DELETE" });
    App.toast("Deleted", "success");
    App.navigate("devices");
  },
};
