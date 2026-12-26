App.views.troubleshoot = {
  tab: "library",
  search: "",
  activeRunbookId: null,
  wizardNode: "start",
  wizardTrail: [],

  wizardTree: {
    start: {
      q: "What primary symptom is the PC or Home Lab device showing?",
      opts: [
        { label: "Won't power on / shuts off suddenly", next: "power" },
        { label: "No Internet / can't reach websites or lab servers", next: "net_check" },
        { label: "Blue Screen (BSOD) or Windows boot loop", next: "bsod" },
        { label: "Very slow PC / 100% CPU, RAM, or Disk", next: "slow" },
        { label: "Linux / Proxmox / Docker / NAS issue", next: "linux" },
      ],
    },
    power: {
      q: "Do fans or motherboard LEDs turn on briefly when pressing Power?",
      opts: [
        { label: "No — completely dead (no lights/fans)", result: { title: "PSU / AC Power / Front Panel Fault", steps: ["Verify wall outlet, UPS load, and PSU rear switch (I).", "Unplug AC and hold power button 20s to drain residual charge.", "Test PSU with paperclip/tester or swap known-good cable.", "Verify chassis F_PANEL PWR_SW header is seated properly."], runbook: "rb-power-thermal", cat: "Hardware" } },
        { label: "Yes — fans spin then shuts off or stays black", result: { title: "POST Failure / RAM / Thermal Protection", steps: ["Inspect motherboard debug LEDs (CPU, DRAM, VGA, BOOT).", "Reseat RAM sticks in slots A2/B2 (try 1 DIMM only).", "Confirm CPU 8-pin EPS and GPU power plugs are fully clicked.", "If shutoff happens after 10-30s, inspect CPU cooler pump / paste."], runbook: "rb-power-thermal", cat: "Hardware" } },
      ],
    },
    net_check: {
      q: "Can the device successfully ping an external IP like 1.1.1.1?",
      opts: [
        { label: "Yes — ping 1.1.1.1 works, websites don't load", result: { title: "DNS Resolution Failure (Pi-hole / Cache)", steps: ["Check DNS server is set to 10.10.20.10 (Pi-hole).", "Run nslookup fw-core.lab and ipconfig /flushdns.", "Verify Pi-hole LXC 201 FTLDNS service is running.", "Check firewall rule #20 allows UDP/TCP 53 to 10.10.20.10."], runbook: "rb-no-internet", cat: "DNS / DHCP", cli: "nslookup pve-01.lab" } },
        { label: "No — ping 1.1.1.1 fails or times out", next: "net_ip" },
      ],
    },
    net_ip: {
      q: "What IP address does ipconfig / ip a show?",
      opts: [
        { label: "169.254.x.x (APIPA) or no IP", result: { title: "DHCP Lease / VLAN Switch Port Failure", steps: ["Check physical Ethernet cable / Wi-Fi SSID (avoid wrong VLAN).", "Verify switch port access VLAN matches pfSense DHCP pool.", "Confirm ISC DHCP service is running on fw-core.lab.", "Run ipconfig /release && ipconfig /renew."], runbook: "rb-no-internet", cat: "DNS / DHCP", cli: "show dhcp" } },
        { label: "Valid 10.10.x.x IP address", result: { title: "Gateway / Firewall / ISP WAN Outage", steps: ["Ping default gateway (10.10.30.1). If failing, check switch trunk.", "Check pfSense firewall live logs for blocked egress rules.", "Check ISP ONT modem optical link & WAN interface igc0."], runbook: "rb-vlan-firewall", cat: "Networking", cli: "ping isp-modem" } },
      ],
    },
    bsod: {
      q: "Can you boot into Windows Safe Mode?",
      opts: [
        { label: "Yes — Safe Mode boots cleanly", result: { title: "Likely Driver / Update / Startup Fault", steps: ["Check Event Viewer > System (Event ID 41) & C:\\Windows\\Minidump.", "Roll back recent GPU/NIC driver or uninstall latest quality update.", "Run DISM /Online /Cleanup-Image /RestoreHealth then sfc /scannow."], runbook: "rb-bsod-boot", cat: "OS / Boot" } },
        { label: "No — crashes even in Safe Mode", result: { title: "Hardware / RAM / Boot Drive Fault", steps: ["Check BIOS storage mode (AHCI vs RAID) and NVMe detection.", "Disable XMP/EXPO overclock and test RAM with MemTest86.", "Run chkdsk C: /f /r from WinRE command prompt."], runbook: "rb-bsod-boot", cat: "OS / Boot" } },
      ],
    },
    slow: {
      q: "Which resource is highest in Task Manager / htop?",
      opts: [
        { label: "CPU 90–100% or high fan noise", result: { title: "Runaway Process or Thermal Throttling", steps: ["Sort processes by CPU and end/update offending background task.", "Check CPU temperature — >90°C triggers thermal clock drop.", "Run a full Defender malware scan if unknown binary spikes CPU."], runbook: "rb-slow-pc", cat: "Performance" } },
        { label: "Disk 100% or slow app/file opens", result: { title: "SSD Saturation / Aging Drive / Indexing", steps: ["Keep SSD below 85% full for optimal write performance.", "Verify TRIM is enabled (fsutil behavior query DisableDeleteNotify).", "Inspect SMART health (reallocated/pending sectors)."], runbook: "rb-slow-pc", cat: "Storage", cli: "df -h" } },
      ],
    },
    linux: {
      q: "Which server component has the issue?",
      opts: [
        { label: "TrueNAS ZFS pool warning / SMART error", result: { title: "Storage Capacity or Failing Disk", steps: ["Run zpool status -v tank and smartctl -a /dev/sdc.", "Confirm off-site backup succeeded BEFORE replacing disks.", "Free snapshots if usage exceeds 80%."], runbook: "rb-nas-smart", cat: "Storage", cli: "df -h" } },
        { label: "SSH refused / Docker / Proxmox Web UI down", result: { title: "Service Crash / Full Disk / Firewall Lockout", steps: ["Probe TCP port 22 or 8006 using Network Monitor Real Host Probe.", "Run df -h to confirm root filesystem isn't 100% full.", "Inspect systemctl --failed and container logs."], runbook: "rb-linux-ssh", cat: "Servers", cli: "systemctl status" } },
      ],
    },
  },

  _loadChecks() {
    try { return JSON.parse(localStorage.getItem("netpulse_rb_checks") || "{}"); } catch (_) { return {}; }
  },

  _saveCheck(rbId, idx, val) {
    const all = this._loadChecks();
    all[`${rbId}:${idx}`] = val;
    localStorage.setItem("netpulse_rb_checks", JSON.stringify(all));
  },

  async render(container, opts = {}) {
    if (opts.tab) this.tab = opts.tab;
    if (opts.runbook) { this.tab = "library"; this.activeRunbookId = opts.runbook; }
    App.runbooks = await App.api("/api/runbooks");

    let body = "";
    if (this.tab === "library") {
      body = this.activeRunbookId ? this.renderRunbookDetail(this.activeRunbookId) : this.renderLibrary();
    } else if (this.tab === "wizard") {
      body = this.renderWizard();
    } else if (this.tab === "bsod") {
      body = this.renderStopCodes();
    } else if (this.tab === "cheatsheet") {
      body = this.renderCheatsheet();
    }

    container.innerHTML = `
      <div class="tabs">
        <button class="tab ${this.tab === 'library' ? 'active' : ''}" data-rt="library">Runbooks (${App.runbooks.length})</button>
        <button class="tab ${this.tab === 'wizard' ? 'active' : ''}" data-rt="wizard">Guided Diagnostic Wizard</button>
        <button class="tab ${this.tab === 'bsod' ? 'active' : ''}" data-rt="bsod">BSOD Stop Codes</button>
        <button class="tab ${this.tab === 'cheatsheet' ? 'active' : ''}" data-rt="cheatsheet">Command Cheat-Sheet</button>
      </div>
      ${body}
    `;

    container.querySelectorAll("[data-rt]").forEach(b => {
      b.onclick = () => { this.tab = b.dataset.rt; if (this.tab === "library") this.activeRunbookId = null; this.render(container); };
    });

    const sr = container.querySelector("#rb-search");
    if (sr) sr.oninput = (e) => { this.search = e.target.value; this.render(container); };
  },

  renderLibrary() {
    const q = this.search.toLowerCase().trim();
    const list = App.runbooks.filter(r => !q || [r.title, r.category, r.summary, (r.symptoms || []).join(" ")].join(" ").toLowerCase().includes(q));
    return `
      <div class="toolbar" style="justify-content:space-between;">
        <input id="rb-search" class="search" placeholder="Search symptom, BSOD, DNS, ZFS..." value="${App.esc(this.search)}" />
        <button class="btn btn-primary btn-sm" onclick="App.views.troubleshoot.openNewRunbookModal()">+ Add Custom Runbook</button>
      </div>
      <div class="grid-3">
        ${list.map(r => `
          <div class="runbook-card" onclick="App.views.troubleshoot.activeRunbookId='${App.esc(r.id)}';App.views.troubleshoot.render(document.getElementById('view-container'))">
            <div style="display:flex;justify-content:space-between;align-items:center;gap:6px;">
              <span class="badge badge-info">${App.esc(r.category)}</span>
              <span class="dim" style="font-size:11.5px;">${App.esc(r.difficulty)} · ~${r.est_minutes}m</span>
            </div>
            <div style="font-weight:700;font-size:15px;">${App.esc(r.title)}</div>
            <div class="muted" style="font-size:12.5px;flex:1;">${App.esc(r.summary)}</div>
            <div class="dim" style="font-size:11.5px;">${(r.steps || []).length} steps · ${(r.commands || []).length} commands</div>
          </div>
        `).join("")}
      </div>
    `;
  },

  renderRunbookDetail(id) {
    const r = App.runbooks.find(x => x.id === id);
    if (!r) return `<div class="empty-state">Runbook not found.</div>`;
    const checks = this._loadChecks();
    const doneCount = (r.steps || []).filter((_, i) => checks[`${r.id}:${i}`]).length;
    const pct = Math.round((doneCount / Math.max(1, (r.steps || []).length)) * 100);

    return `
      <div style="display:flex;justify-content:space-between;align-items:center;margin-bottom:14px;flex-wrap:wrap;gap:8px;">
        <button class="btn btn-secondary btn-sm" onclick="App.views.troubleshoot.activeRunbookId=null;App.views.troubleshoot.render(document.getElementById('view-container'))">← Back to Runbooks</button>
        <div class="section-actions">
          <button class="btn btn-secondary btn-sm" onclick="App.views.troubleshoot.resetChecks('${App.esc(r.id)}')">Reset Checklist</button>
          <button class="btn btn-primary btn-sm" onclick="App.views.helpdesk.openNewTicketModal({title:'[Escalated] ${App.esc(r.title)}', category:'${App.esc(r.category)}', runbook_id:'${App.esc(r.id)}', description:'Escalated from troubleshooting runbook (${doneCount}/${(r.steps||[]).length} steps completed).'})">Escalate to Ticket</button>
        </div>
      </div>

      <div class="card">
        <div class="card-header">
          <div>
            <div style="display:flex;gap:8px;align-items:center;margin-bottom:6px;">
              <span class="badge badge-info">${App.esc(r.category)}</span>
              <span class="badge badge-vlan">${App.esc(r.difficulty)} · ~${r.est_minutes} min</span>
            </div>
            <h2 style="margin:0;font-size:20px;">${App.esc(r.title)}</h2>
            <div class="muted" style="margin-top:4px;">${App.esc(r.summary)}</div>
          </div>
          <div style="min-width:160px;text-align:right;">
            <div class="mono" style="font-size:12px;margin-bottom:4px;">Progress: ${doneCount} / ${(r.steps || []).length} (${pct}%)</div>
            <div class="bar"><div class="bar-fill" style="width:${pct}%;background:#34d399;"></div></div>
          </div>
        </div>

        ${(r.symptoms || []).length ? `
          <div style="margin-bottom:14px;">
            <div class="kv-k" style="margin-bottom:6px;">Common Symptoms</div>
            <div class="pill-row">${r.symptoms.map(s => `<span class="badge badge-warning">${App.esc(s)}</span>`).join("")}</div>
          </div>
        ` : ""}

        <h4 style="margin:14px 0 8px;">Interactive Diagnostic Checklist</h4>
        ${(r.steps || []).map((st, idx) => {
          const checked = Boolean(checks[`${r.id}:${idx}`]);
          return `
            <div class="step-item ${checked ? 'done' : ''}">
              <input type="checkbox" ${checked ? 'checked' : ''} onchange="App.views.troubleshoot.toggleStep('${App.esc(r.id)}', ${idx}, this.checked)" />
              <div>
                <div style="font-weight:700;font-size:13.5px;">${idx + 1}. ${App.esc(st.title)}</div>
                <div class="muted" style="font-size:12.5px;margin-top:2px;">${App.esc(st.detail)}</div>
              </div>
            </div>`;
        }).join("")}

        ${(r.commands || []).length ? `
          <h4 style="margin:18px 0 8px;">Quick Diagnostic Commands</h4>
          <div class="table-wrap">
            <table>
              <thead><tr><th>OS / Scope</th><th>Action</th><th>Command</th><th></th></tr></thead>
              <tbody>
                ${r.commands.map(c => `
                  <tr>
                    <td><span class="badge badge-vlan">${App.esc(c.os)}</span></td>
                    <td>${App.esc(c.label)}</td>
                    <td class="mono text-primary" style="font-size:12px;">${App.esc(c.cmd)}</td>
                    <td>
                      <div class="section-actions">
                        <button class="btn btn-secondary btn-xs" onclick="App.copyText(${JSON.stringify(c.cmd).replace(/"/g,'&quot;')})">Copy</button>
                        ${c.cli_cmd ? `<button class="btn btn-primary btn-xs" onclick="App.navigate('terminal', {cmd:${JSON.stringify(c.cli_cmd).replace(/"/g,'&quot;')}})">Run CLI</button>` : ""}
                      </div>
                    </td>
                  </tr>`).join("")}
              </tbody>
            </table>
          </div>
        ` : ""}
      </div>
    `;
  },

  renderWizard() {
    const node = this.wizardTree[this.wizardNode] || this.wizardTree.start;
    if (node.result) {
      const res = node.result;
      return `
        <div class="wizard-box">
          <span class="badge badge-online" style="margin-bottom:8px;">Probable Root Cause Identified</span>
          <h2 style="margin:4px 0 12px;">${App.esc(res.title)}</h2>
          <div style="margin-bottom:16px;">
            ${res.steps.map((s, i) => `<div class="step-item"><strong class="text-primary">${i + 1}.</strong><span>${App.esc(s)}</span></div>`).join("")}
          </div>
          <div class="section-actions">
            <button class="btn btn-secondary btn-sm" onclick="App.views.troubleshoot.wizardNode='start';App.views.troubleshoot.wizardTrail=[];App.views.troubleshoot.render(document.getElementById('view-container'))">↺ Start Over</button>
            ${res.cli ? `<button class="btn btn-secondary btn-sm" onclick="App.navigate('terminal',{cmd:'${App.esc(res.cli)}'})">&gt;_ Run '${App.esc(res.cli)}'</button>` : ""}
            <button class="btn btn-secondary btn-sm" onclick="App.views.troubleshoot.tab='library';App.views.troubleshoot.activeRunbookId='${App.esc(res.runbook)}';App.views.troubleshoot.render(document.getElementById('view-container'))">Open Full Runbook</button>
            <button class="btn btn-primary btn-sm" onclick="App.views.helpdesk.openNewTicketModal({title:'${App.esc(res.title)}', category:'${App.esc(res.cat)}', runbook_id:'${App.esc(res.runbook)}', description:'Identified via Guided Diagnostic Wizard.\\nSteps:\\n- ${App.esc(res.steps.join('\\n- '))}'})">Create Helpdesk Ticket</button>
          </div>
        </div>
      `;
    }

    return `
      <div class="wizard-box">
        <div style="display:flex;justify-content:space-between;align-items:center;margin-bottom:10px;">
          <span class="badge badge-info">Step ${this.wizardTrail.length + 1} · Decision Tree</span>
          ${this.wizardTrail.length ? `<button class="btn btn-secondary btn-xs" onclick="App.views.troubleshoot.wizardBack()">← Back</button>` : ""}
        </div>
        <h2 style="margin:0;font-size:21px;">${App.esc(node.q)}</h2>
        <div class="wizard-options">
          ${node.opts.map((o, i) => `
            <button class="wizard-opt" onclick="App.views.troubleshoot.wizardChoose(${i})">${App.esc(o.label)}</button>
          `).join("")}
        </div>
      </div>
    `;
  },

  wizardChoose(idx) {
    const node = this.wizardTree[this.wizardNode];
    const opt = node.opts[idx];
    if (opt.next) {
      this.wizardTrail.push(this.wizardNode);
      this.wizardNode = opt.next;
    } else if (opt.result) {
      this.wizardTrail.push(this.wizardNode);
      this.wizardTree.__res = { result: opt.result };
      this.wizardNode = "__res";
    }
    this.render(document.getElementById("view-container"));
  },

  wizardBack() {
    this.wizardNode = this.wizardTrail.pop() || "start";
    this.render(document.getElementById("view-container"));
  },

  renderStopCodes() {
    const allCodes = App.runbooks.flatMap(r => r.stop_codes || []);
    return `
      <div class="card">
        <div class="card-header">
          <div><h3 class="card-title">Windows BSOD Stop Code Quick Reference</h3><div class="card-sub">Common Blue Screen hex codes, root causes, and first-line remediation</div></div>
        </div>
        <div class="table-wrap">
          <table>
            <thead><tr><th>Hex Code</th><th>Stop Code Name</th><th>Typical Cause</th><th>Recommended Fix</th></tr></thead>
            <tbody>
              ${allCodes.map(sc => `
                <tr>
                  <td class="mono text-danger">${App.esc(sc.code)}</td>
                  <td class="mono" style="font-weight:700;">${App.esc(sc.name)}</td>
                  <td>${App.esc(sc.cause)}</td>
                  <td class="text-success">${App.esc(sc.fix)}</td>
                </tr>`).join("")}
            </tbody>
          </table>
        </div>
      </div>
    `;
  },

  renderCheatsheet() {
    const cmds = App.runbooks.flatMap(r => (r.commands || []).map(c => ({ ...c, source: r.title })));
    return `
      <div class="card">
        <div class="card-header">
          <div><h3 class="card-title">PC & Network Diagnostic Command Cheat-Sheet</h3><div class="card-sub">Copy for Windows/Linux or run lab-simulated equivalents directly in the built-in CLI</div></div>
        </div>
        <div class="table-wrap">
          <table>
            <thead><tr><th>Scope</th><th>Purpose</th><th>Command</th><th>Runbook</th><th>Actions</th></tr></thead>
            <tbody>
              ${cmds.map(c => `
                <tr>
                  <td><span class="badge badge-vlan">${App.esc(c.os)}</span></td>
                  <td><strong>${App.esc(c.label)}</strong></td>
                  <td class="mono text-primary" style="font-size:12px;">${App.esc(c.cmd)}</td>
                  <td class="muted" style="font-size:11.5px;">${App.esc(c.source)}</td>
                  <td>
                    <div class="section-actions">
                      <button class="btn btn-secondary btn-xs" onclick="App.copyText(${JSON.stringify(c.cmd).replace(/"/g,'&quot;')})">Copy</button>
                      ${c.cli_cmd ? `<button class="btn btn-primary btn-xs" onclick="App.navigate('terminal',{cmd:${JSON.stringify(c.cli_cmd).replace(/"/g,'&quot;')}})">CLI</button>` : ""}
                    </div>
                  </td>
                </tr>`).join("")}
            </tbody>
          </table>
        </div>
      </div>
    `;
  },

  toggleStep(rbId, idx, checked) {
    this._saveCheck(rbId, idx, checked);
    this.render(document.getElementById("view-container"));
  },

  resetChecks(rbId) {
    const all = this._loadChecks();
    Object.keys(all).forEach(k => { if (k.startsWith(rbId + ":")) delete all[k]; });
    localStorage.setItem("netpulse_rb_checks", JSON.stringify(all));
    this.render(document.getElementById("view-container"));
  },

  openNewRunbookModal() {
    App.openModal("Create Custom Troubleshooting Runbook", `
      <form id="rb-form" class="form-grid">
        <label class="field full">Title<input name="title" required placeholder="e.g. Lab GPU Passthrough Audio Crackling"/></label>
        <label class="field">Category<input name="category" value="Hardware"/></label>
        <label class="field">Difficulty<select name="difficulty"><option>Beginner</option><option>Intermediate</option><option>Advanced</option></select></label>
        <label class="field full">Summary<input name="summary" required placeholder="Short description of what this guide fixes"/></label>
        <label class="field full">Symptoms (one per line)<textarea name="symptoms" placeholder="Crackling audio over HDMI&#10;Drops after sleep"></textarea></label>
        <label class="field full">Steps (one per line — "Title | Detail")<textarea name="steps" style="min-height:110px;" required placeholder="Enable MSI interrupts | Toggle Message Signaled Interrupts in registry&#10;Update chipset driver | Install latest AMD/Intel chipset package"></textarea></label>
        <div class="full" style="display:flex;justify-content:flex-end;gap:8px;">
          <button type="button" class="btn btn-secondary" onclick="App.closeModal()">Cancel</button>
          <button type="submit" class="btn btn-primary">Save Runbook</button>
        </div>
      </form>
    `);
    document.getElementById("rb-form").onsubmit = async (e) => {
      e.preventDefault();
      const fd = new FormData(e.target);
      const symptoms = (fd.get("symptoms") || "").split("\n").map(s => s.trim()).filter(Boolean);
      const steps = (fd.get("steps") || "").split("\n").map(s => s.trim()).filter(Boolean).map(line => {
        const [title, detail] = line.split("|");
        return { title: (title || "").trim(), detail: (detail || "").trim() };
      });
      await App.api("/api/runbooks", {
        method: "POST",
        body: { title: fd.get("title"), category: fd.get("category"), difficulty: fd.get("difficulty"), summary: fd.get("summary"), symptoms, steps, commands: [] },
      });
      App.closeModal(); App.toast("Custom runbook created", "success"); this.render(document.getElementById("view-container"));
    };
  },
};
