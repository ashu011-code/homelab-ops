App.views.terminal = {
  history: [],
  histIdx: 0,
  lines: [
    { type: "sys", text: "NetPulse Home Lab Diagnostic CLI v1.0 — connected to live SQLite inventory." },
    { type: "sys", text: "Type 'help' to list all commands (try: devices, show vlan, show firewall, ping truenas-01, show run fw-core)." },
  ],
  prompt: "admin@ws-admin-win11:~$",
  deviceId: "pc-main",

  async render(container, opts = {}) {
    container.innerHTML = `
      <div class="terminal-shell">
        <div class="terminal-bar">
          <div style="display:flex;align-items:center;gap:12px;">
            <div class="terminal-dots">
              <span style="background:#f43f5e;"></span>
              <span style="background:#f59e0b;"></span>
              <span style="background:#34d399;"></span>
            </div>
            <span class="mono muted" style="font-size:12px;">Active Context:</span>
            <select id="term-ctx" style="width:auto;padding:3px 8px;font-size:11.5px;font-family:var(--font-mono);">
              ${App.devices.map(d => `<option value="${App.esc(d.id)}" ${this.deviceId === d.id ? 'selected' : ''}>${App.esc(d.hostname)} (${App.esc(d.ip_address)})</option>`).join("")}
            </select>
          </div>
          <div class="pill-row">
            ${["help", "devices", "show vlan", "show firewall", "arp -a", "ping pve-01", "show run fw-core", "nmap docker-01"].map(cmd =>
              `<button class="chip mono" style="font-size:10.5px;" onclick="App.views.terminal.run('${cmd}')">${cmd}</button>`
            ).join("")}
            <button class="chip" onclick="App.views.terminal.clear()">Clear</button>
          </div>
        </div>
        <div class="terminal-output" id="term-out"></div>
        <div class="terminal-input-row">
          <span class="terminal-prompt" id="term-prompt">${App.esc(this.prompt)}</span>
          <input id="term-input" type="text" autocomplete="off" spellcheck="false" placeholder="Type command and press Enter..." />
        </div>
      </div>
    `;

    this.paintOutput();

    const ctxSel = container.querySelector("#term-ctx");
    ctxSel.onchange = () => {
      this.deviceId = ctxSel.value;
      const d = App.devices.find(x => x.id === this.deviceId);
      this.prompt = `admin@${d ? d.hostname.split(".")[0] : "homelab"}:~$`;
      container.querySelector("#term-prompt").textContent = this.prompt;
    };

    const inp = container.querySelector("#term-input");
    inp.focus();
    inp.onkeydown = async (e) => {
      if (e.key === "Enter") {
        const val = inp.value;
        inp.value = "";
        await this.run(val);
      } else if (e.key === "ArrowUp") {
        if (this.histIdx > 0) { this.histIdx--; inp.value = this.history[this.histIdx] || ""; }
        e.preventDefault();
      } else if (e.key === "ArrowDown") {
        if (this.histIdx < this.history.length - 1) { this.histIdx++; inp.value = this.history[this.histIdx] || ""; }
        else { this.histIdx = this.history.length; inp.value = ""; }
        e.preventDefault();
      }
    };

    if (opts.cmd) {
      await this.run(opts.cmd);
    }
  },

  paintOutput() {
    const out = document.getElementById("term-out");
    if (!out) return;
    out.innerHTML = this.lines.map(l => {
      if (l.type === "cmd") return `<div class="term-cmd">${App.esc(l.text)}</div>`;
      if (l.type === "err") return `<div class="term-err">${App.esc(l.text)}</div>`;
      return `<div>${App.esc(l.text)}</div>`;
    }).join("");
    out.scrollTop = out.scrollHeight;
  },

  clear() {
    this.lines = [];
    this.paintOutput();
  },

  async run(command) {
    const cmd = (command || "").trim();
    if (!cmd) return;
    if (cmd.toLowerCase() === "clear") { this.clear(); return; }

    this.history.push(cmd);
    this.histIdx = this.history.length;
    this.lines.push({ type: "cmd", text: `${this.prompt} ${cmd}` });
    this.paintOutput();

    try {
      const res = await App.api("/api/cli", { method: "POST", body: { command: cmd, device_id: this.deviceId } });
      if (res.prompt) {
        this.prompt = res.prompt;
        const p = document.getElementById("term-prompt");
        if (p) p.textContent = this.prompt;
      }
      this.lines.push({ type: "out", text: res.output || "" });
    } catch (e) {
      this.lines.push({ type: "err", text: `Error: ${e.message}` });
    }
    this.paintOutput();
  },
};
