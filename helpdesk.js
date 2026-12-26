App.views.helpdesk = {
  mode: "table",
  search: "",
  statusFilter: "all",
  priorityFilter: "all",

  async render(container) {
    const tickets = await App.api("/api/tickets");
    App.tickets = tickets;

    const q = this.search.toLowerCase().trim();
    const filtered = tickets.filter(t => {
      if (this.statusFilter !== "all" && t.status !== this.statusFilter) return false;
      if (this.priorityFilter !== "all" && t.priority !== this.priorityFilter) return false;
      if (!q) return true;
      return [t.id, t.title, t.category, t.assignee, t.requester, t.device_name || "", (t.tags || []).join(" ")].join(" ").toLowerCase().includes(q);
    });

    const openCnt = tickets.filter(t => ["open", "in_progress", "waiting"].includes(t.status)).length;
    const critCnt = tickets.filter(t => t.priority === "critical" && t.status !== "closed" && t.status !== "resolved").length;
    const resCnt = tickets.filter(t => ["resolved", "closed"].includes(t.status)).length;

    let body = "";
    if (this.mode === "table") {
      body = `
        <div class="table-wrap">
          <table>
            <thead><tr><th>ID</th><th>Subject</th><th>Category</th><th>Linked Device</th><th>Priority</th><th>Status</th><th>Assignee</th><th>SLA</th></tr></thead>
            <tbody>
              ${filtered.map(t => `
                <tr class="clickable" onclick="App.views.helpdesk.openTicketDrawer('${App.esc(t.id)}')">
                  <td class="mono text-primary">${App.esc(t.id)}</td>
                  <td>
                    <div style="font-weight:600;">${App.esc(t.title)}</div>
                    <div class="dim" style="font-size:11.5px;">by ${App.esc(t.requester)} · ${t.comment_count || 0} replies</div>
                  </td>
                  <td><span class="badge badge-vlan">${App.esc(t.category)}</span></td>
                  <td class="mono muted" style="font-size:11.5px;">${App.esc(t.device_name || "—")}</td>
                  <td><span class="badge badge-${App.esc(t.priority)}">${App.esc(t.priority)}</span></td>
                  <td><span class="badge badge-${App.esc(t.status)}">${App.esc(t.status.replace('_',' '))}</span></td>
                  <td>${App.esc(t.assignee)}</td>
                  <td class="mono muted" style="font-size:11.5px;">${t.sla_hours}h</td>
                </tr>
              `).join("") || `<tr><td colspan="8" class="empty-state">No matching tickets.</td></tr>`}
            </tbody>
          </table>
        </div>`;
    } else {
      const cols = [
        ["open", "Open"],
        ["in_progress", "In Progress"],
        ["waiting", "Waiting"],
        ["resolved", "Resolved"],
        ["closed", "Closed"],
      ];
      body = `<div class="kanban">
        ${cols.map(([key, label]) => {
          const items = filtered.filter(t => t.status === key);
          return `<div class="kanban-col">
            <div class="kanban-head"><span>${label}</span><span>${items.length}</span></div>
            ${items.map(t => `
              <div class="kanban-card" onclick="App.views.helpdesk.openTicketDrawer('${App.esc(t.id)}')">
                <div style="display:flex;justify-content:space-between;align-items:center;margin-bottom:5px;">
                  <span class="mono text-primary" style="font-size:11.5px;">${App.esc(t.id)}</span>
                  <span class="badge badge-${App.esc(t.priority)}">${App.esc(t.priority)}</span>
                </div>
                <div style="font-weight:600;font-size:12.6px;margin-bottom:6px;">${App.esc(t.title)}</div>
                <div class="dim" style="font-size:11px;">${App.esc(t.assignee)} · ${App.esc(t.device_name || t.category)}</div>
              </div>
            `).join("")}
          </div>`;
        }).join("")}
      </div>`;
    }

    container.innerHTML = `
      <div class="kpi-grid">
        <div class="kpi-card"><div class="kpi-label">Total Tickets</div><div class="kpi-value">${tickets.length}</div></div>
        <div class="kpi-card"><div class="kpi-label">Open Queue</div><div class="kpi-value text-warn">${openCnt}</div></div>
        <div class="kpi-card"><div class="kpi-label">Critical Unresolved</div><div class="kpi-value ${critCnt ? 'text-danger' : 'text-success'}">${critCnt}</div></div>
        <div class="kpi-card"><div class="kpi-label">Resolved / Closed</div><div class="kpi-value text-success">${resCnt}</div></div>
      </div>

      <div class="toolbar" style="justify-content:space-between;">
        <div class="section-actions">
          <input id="tkt-search" class="search" placeholder="Search ticket ID, title, tag..." value="${App.esc(this.search)}" />
          <select id="tkt-status">
            <option value="all">All Statuses</option>
            ${["open","in_progress","waiting","resolved","closed"].map(s => `<option value="${s}" ${this.statusFilter === s ? 'selected' : ''}>${s.replace('_',' ')}</option>`).join("")}
          </select>
          <select id="tkt-prio">
            <option value="all">All Priorities</option>
            ${["critical","high","medium","low"].map(p => `<option value="${p}" ${this.priorityFilter === p ? 'selected' : ''}>${p}</option>`).join("")}
          </select>
        </div>
        <div class="section-actions">
          <button class="btn btn-secondary btn-sm" id="tkt-mode">${this.mode === 'table' ? '◫ Kanban View' : '☰ Table View'}</button>
          <a class="btn btn-secondary btn-sm" href="/api/tickets/export/csv" style="text-decoration:none;">↓ CSV</a>
          <button class="btn btn-primary btn-sm" onclick="App.views.helpdesk.openNewTicketModal()">+ New Ticket</button>
        </div>
      </div>
      ${body}
    `;

    container.querySelector("#tkt-search").oninput = (e) => { this.search = e.target.value; this.render(container); };
    container.querySelector("#tkt-status").onchange = (e) => { this.statusFilter = e.target.value; this.render(container); };
    container.querySelector("#tkt-prio").onchange = (e) => { this.priorityFilter = e.target.value; this.render(container); };
    container.querySelector("#tkt-mode").onclick = () => { this.mode = this.mode === "table" ? "kanban" : "table"; this.render(container); };
  },

  async openTicketDrawer(id) {
    const t = await App.api(`/api/tickets/${encodeURIComponent(id)}`);
    const rb = App.runbooks.find(r => r.id === t.runbook_id);
    const html = `
      <div style="display:flex;justify-content:space-between;align-items:center;margin-bottom:14px;flex-wrap:wrap;gap:8px;">
        <div class="section-actions">
          <span class="badge badge-${App.esc(t.priority)}">${App.esc(t.priority)}</span>
          <span class="badge badge-${App.esc(t.status)}">${App.esc(t.status.replace('_',' '))}</span>
          <span class="badge badge-vlan">${App.esc(t.category)}</span>
        </div>
        <button class="btn btn-danger btn-xs" onclick="App.views.helpdesk.deleteTicket('${App.esc(t.id)}')">Delete</button>
      </div>

      <div class="card" style="background:var(--surface-2);padding:12px 14px;white-space:pre-wrap;font-size:13px;">${App.esc(t.description)}</div>

      <div class="form-grid" style="margin-bottom:14px;">
        <label class="field">Status
          <select id="dt-status">
            ${["open","in_progress","waiting","resolved","closed"].map(s => `<option value="${s}" ${t.status === s ? 'selected' : ''}>${s.replace('_',' ')}</option>`).join("")}
          </select>
        </label>
        <label class="field">Priority
          <select id="dt-priority">
            ${["critical","high","medium","low"].map(p => `<option value="${p}" ${t.priority === p ? 'selected' : ''}>${p}</option>`).join("")}
          </select>
        </label>
        <label class="field">Assignee
          <select id="dt-assignee">
            ${["Unassigned","Alex (NetAdmin)","Sam (SysAdmin)","Jordan Lee"].map(a => `<option ${t.assignee === a ? 'selected' : ''}>${a}</option>`).join("")}
          </select>
        </label>
        <label class="field">Linked Device
          <select id="dt-device">
            <option value="">None</option>
            ${App.devices.map(d => `<option value="${App.esc(d.id)}" ${t.device_id === d.id ? 'selected' : ''}>${App.esc(d.hostname)} (${App.esc(d.ip_address)})</option>`).join("")}
          </select>
        </label>
        <label class="field full">Resolution Notes
          <textarea id="dt-res" placeholder="Document root cause and fix applied...">${App.esc(t.resolution_notes || "")}</textarea>
        </label>
        <div class="full" style="display:flex;justify-content:space-between;align-items:center;gap:8px;flex-wrap:wrap;">
          <div class="section-actions">
            ${t.device_id ? `<button type="button" class="btn btn-secondary btn-xs" onclick="App.views.devices.openDeviceDrawer('${App.esc(t.device_id)}')">Inspect Device</button>` : ""}
            ${rb ? `<button type="button" class="btn btn-secondary btn-xs" onclick="App.closeDrawer();App.navigate('troubleshoot',{runbook:'${App.esc(rb.id)}'})">Open Runbook: ${App.esc(rb.title.slice(0,22))}...</button>` : ""}
          </div>
          <button class="btn btn-primary btn-sm" id="dt-save">Save Ticket Update</button>
        </div>
      </div>

      <h4 style="margin:18px 0 8px;font-size:12px;text-transform:uppercase;color:var(--text-muted);">Activity & Replies (${(t.comments || []).length})</h4>
      <div id="dt-comments">
        ${(t.comments || []).map(c => `
          <div class="comment ${c.is_internal ? 'internal' : ''}">
            <div class="comment-meta">
              <span><strong>${App.esc(c.author)}</strong> ${c.is_internal ? '<span class="badge badge-warning">Internal Note</span>' : ''}</span>
              <span>${App.fmtTime(c.created_at)}</span>
            </div>
            <div style="font-size:13px;white-space:pre-wrap;">${App.esc(c.body)}</div>
          </div>
        `).join("") || `<div class="muted" style="font-size:12.5px;margin-bottom:8px;">No replies yet.</div>`}
      </div>

      <form id="dt-comment-form" style="margin-top:10px;display:flex;flex-direction:column;gap:8px;">
        <textarea name="body" required placeholder="Write a public reply or internal technician note..."></textarea>
        <div style="display:flex;justify-content:space-between;align-items:center;flex-wrap:wrap;gap:8px;">
          <label style="display:flex;align-items:center;gap:6px;font-size:12px;color:var(--text-muted);cursor:pointer;">
            <input type="checkbox" name="is_internal" style="width:auto;" /> Internal tech note only
          </label>
          <button type="submit" class="btn btn-secondary btn-sm">Post Reply</button>
        </div>
      </form>
    `;
    App.openDrawer(`${t.id} — ${t.title}`, `Requester: ${t.requester}  ·  SLA: ${t.sla_hours}h  ·  Updated ${App.fmtTime(t.updated_at)}`, html);

    document.getElementById("dt-save").onclick = async () => {
      await App.api(`/api/tickets/${encodeURIComponent(t.id)}`, {
        method: "PUT",
        body: {
          status: document.getElementById("dt-status").value,
          priority: document.getElementById("dt-priority").value,
          assignee: document.getElementById("dt-assignee").value,
          device_id: document.getElementById("dt-device").value,
          resolution_notes: document.getElementById("dt-res").value,
        },
      });
      App.toast(`Updated ${t.id}`, "success");
      await App.refreshBadges();
      if (App.view === "helpdesk") this.render(document.getElementById("view-container"));
      this.openTicketDrawer(t.id);
    };

    document.getElementById("dt-comment-form").onsubmit = async (e) => {
      e.preventDefault();
      const fd = new FormData(e.target);
      await App.api(`/api/tickets/${encodeURIComponent(t.id)}/comments`, {
        method: "POST",
        body: { author: "Alex (NetAdmin)", body: fd.get("body"), is_internal: fd.get("is_internal") === "on" },
      });
      App.toast("Reply posted", "success");
      this.openTicketDrawer(t.id);
    };
  },

  openNewTicketModal(prefill = {}) {
    App.openModal("Create Helpdesk Ticket", `
      <form id="new-ticket-form" class="form-grid">
        <label class="field full">Title<input name="title" required value="${App.esc(prefill.title || '')}" placeholder="Brief summary of the issue or request"/></label>
        <label class="field">Category
          <select name="category">
            ${["Networking","DNS / DHCP","OS / Boot","Hardware","Storage","Performance","Servers","Network Security","Monitoring"].map(c => `<option ${prefill.category === c ? 'selected' : ''}>${c}</option>`).join("")}
          </select>
        </label>
        <label class="field">Priority
          <select name="priority">
            <option value="medium">Medium</option>
            <option value="low">Low</option>
            <option value="high" ${prefill.priority === 'high' ? 'selected' : ''}>High</option>
            <option value="critical" ${prefill.priority === 'critical' ? 'selected' : ''}>Critical</option>
          </select>
        </label>
        <label class="field">Requester<input name="requester" value="${App.esc(prefill.requester || 'Lab Admin')}"/></label>
        <label class="field">Assignee
          <select name="assignee"><option>Alex (NetAdmin)</option><option>Sam (SysAdmin)</option><option>Jordan Lee</option><option>Unassigned</option></select>
        </label>
        <label class="field">Linked Device
          <select name="device_id">
            <option value="">None</option>
            ${App.devices.map(d => `<option value="${App.esc(d.id)}" ${prefill.device_id === d.id ? 'selected' : ''}>${App.esc(d.hostname)} (${App.esc(d.ip_address)})</option>`).join("")}
          </select>
        </label>
        <label class="field">Troubleshooting Runbook
          <select name="runbook_id">
            <option value="">None</option>
            ${App.runbooks.map(r => `<option value="${App.esc(r.id)}" ${prefill.runbook_id === r.id ? 'selected' : ''}>${App.esc(r.title)}</option>`).join("")}
          </select>
        </label>
        <label class="field full">Tags (comma separated)<input name="tags" value="${App.esc(prefill.tags || '')}" placeholder="vlan30, windows11, dns"/></label>
        <label class="field full">Description & Diagnostic Notes<textarea name="description" required style="min-height:110px;" placeholder="Describe symptoms, error codes, and steps already tried...">${App.esc(prefill.description || '')}</textarea></label>
        <div class="full" style="display:flex;justify-content:flex-end;gap:8px;">
          <button type="button" class="btn btn-secondary" onclick="App.closeModal()">Cancel</button>
          <button type="submit" class="btn btn-primary">Create Ticket</button>
        </div>
      </form>
    `);
    document.getElementById("new-ticket-form").onsubmit = async (e) => {
      e.preventDefault();
      try {
        const created = await App.api("/api/tickets", { method: "POST", body: Object.fromEntries(new FormData(e.target).entries()) });
        App.closeModal();
        App.toast(`Ticket ${created.id} created`, "success");
        await App.refreshBadges();
        if (App.view === "helpdesk") this.render(document.getElementById("view-container"));
      } catch (err) { App.toast(err.message, "error"); }
    };
  },

  async deleteTicket(id) {
    if (!confirm(`Delete ticket ${id}?`)) return;
    await App.api(`/api/tickets/${encodeURIComponent(id)}`, { method: "DELETE" });
    App.closeDrawer();
    App.toast(`Deleted ${id}`, "success");
    await App.refreshBadges();
    this.render(document.getElementById("view-container"));
  },
};
