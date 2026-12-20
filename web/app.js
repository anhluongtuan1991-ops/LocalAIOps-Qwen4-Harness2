let activeSessionId = null;

async function api(path, opts = {}) {
  const res = await fetch(path, opts);
  return res.json();
}

function escapeHtml(s) {
  return String(s || "").replace(/[&<>"]/g, c => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;" }[c]));
}

function renderMarkdown(md) {
  let text = String(md || "");
  const codeBlocks = [];
  text = text.replace(/```([\w-]*)\n([\s\S]*?)```/g, (_, lang, code) => {
    const idx = codeBlocks.length;
    codeBlocks.push(`<div class="code-wrap"><button class="copy-btn" onclick="copyCode(this)">Sao chép</button><pre><code>${escapeHtml(code)}</code></pre></div>`);
    return `@@CODEBLOCK_${idx}@@`;
  });

  const lines = text.split("\n");
  const out = [];
  let inList = false;
  let inTable = false;

  for (let i = 0; i < lines.length; i++) {
    const line = lines[i];
    if (line.startsWith("@@CODEBLOCK_")) {
      if (inList) { out.push("</ul>"); inList = false; }
      if (inTable) { out.push("</tbody></table>"); inTable = false; }
      out.push(line);
      continue;
    }
    if (/^\s*\|.*\|\s*$/.test(line)) {
      if (inList) { out.push("</ul>"); inList = false; }
      const cells = line.trim().slice(1, -1).split("|").map(c => c.trim());
      if (cells.every(c => /^[-:]+$/.test(c))) continue;
      if (!inTable) {
        out.push("<table><thead><tr>" + cells.map(c => `<th>${inlineFmt(c)}</th>`).join("") + "</tr></thead><tbody>");
        inTable = true;
      } else {
        out.push("<tr>" + cells.map(c => `<td>${inlineFmt(c)}</td>`).join("") + "</tr>");
      }
      continue;
    } else if (inTable) {
      out.push("</tbody></table>");
      inTable = false;
    }

    if (/^###\s+/.test(line)) { out.push(`<h3>${inlineFmt(line.replace(/^###\s+/, ""))}</h3>`); continue; }
    if (/^##\s+/.test(line)) { out.push(`<h2>${inlineFmt(line.replace(/^##\s+/, ""))}</h2>`); continue; }
    if (/^#\s+/.test(line)) { out.push(`<h1>${inlineFmt(line.replace(/^#\s+/, ""))}</h1>`); continue; }
    if (/^\s*[-*]\s+/.test(line)) {
      if (!inList) { out.push("<ul>"); inList = true; }
      out.push(`<li>${inlineFmt(line.replace(/^\s*[-*]\s+/, ""))}</li>`);
      continue;
    } else if (inList) {
      out.push("</ul>");
      inList = false;
    }
    if (!line.trim()) { out.push(""); continue; }
    out.push(`<p>${inlineFmt(line)}</p>`);
  }
  if (inList) out.push("</ul>");
  if (inTable) out.push("</tbody></table>");

  let html = out.join("\n");
  codeBlocks.forEach((blk, idx) => { html = html.replace(`@@CODEBLOCK_${idx}@@`, blk); });
  return html;
}

function inlineFmt(s) {
  return escapeHtml(s)
    .replace(/`([^`]+)`/g, "<code>$1</code>")
    .replace(/\*\*([^*]+)\*\*/g, "<strong>$1</strong>");
}

window.copyCode = function(btn) {
  const code = btn.parentElement.querySelector("code").innerText;
  navigator.clipboard.writeText(code);
  btn.textContent = "Đã chép";
  setTimeout(() => { btn.textContent = "Sao chép"; }, 1200);
};

function renderStepCard(stepNum, name, args, result) {
  const hasRes = result !== undefined && result !== null;
  const ok = !hasRes || result.ok !== false;
  const cls = hasRes ? (ok ? "ok" : "fail") : "";
  const icon = hasRes ? (ok ? "✓" : "✗") : "●";
  const summary = args?.command ? args.command : (args?.payload || args?.path || args?.url || args?.query || JSON.stringify(args || {}));
  const outTxt = hasRes ? (result.stdout || result.body || (result.rows ? JSON.stringify(result.rows) : "") || result.error || result.content || "") : "Đang chạy...";
  return `<div class="step-card ${cls}">
    <div class="step-head"><span>${icon} [${stepNum}] <b>${escapeHtml(name)}</b>: ${escapeHtml(String(summary).slice(0, 110))}</span><span>${hasRes ? `exit=${result.exit_code ?? (ok ? 0 : 1)}` : ""}</span></div>
    ${outTxt ? `<details><summary style="cursor:pointer;font-size:11.5px;color:var(--muted);margin-top:4px;">Xem đầu ra (${String(outTxt).length} ký tự)</summary><pre class="step-out">${escapeHtml(String(outTxt).slice(0, 4000))}</pre></details>` : ""}
  </div>`;
}

function setBadge(status) {
  const b = document.getElementById("statusBadge");
  b.className = "badge";
  if (status === "DONE" || status === "Hoàn tất") { b.textContent = "Hoàn tất"; b.classList.add("ok"); }
  else if (status === "INCOMPLETE") { b.textContent = "Chưa hoàn tất"; b.classList.add("warn"); }
  else if (status === "ERROR") { b.textContent = "Lỗi"; b.classList.add("err"); }
  else { b.textContent = status; }
}

function switchView(name) {
  document.querySelectorAll(".nav-btn").forEach(b => b.classList.toggle("active", b.dataset.view === name));
  document.querySelectorAll(".view-pane").forEach(p => p.classList.toggle("active", p.id === `view-${name}`));
  closeMobileSidebar();
  if (name === "systems") loadSystemsView();
  if (name === "credentials") loadCredentialsView();
  if (name === "harness") loadHarnessView();
}

document.querySelectorAll(".nav-btn").forEach(b => {
  b.onclick = () => switchView(b.dataset.view);
});

async function refreshTelemetry() {
  try {
    const t = await api("/api/telemetry");
    const gpus = (t.gpus || []).map(g =>
      g.error ? `GPU err: ${escapeHtml(g.error)}` : `GPU${g.index} (${escapeHtml(g.name.replace("NVIDIA GeForce ", ""))}): ${g.vram_used_mib}/${g.vram_total_mib} MiB · ${g.temp_c}°C`
    ).join("<br>");
    const ppcLine = t.ppc_running ? `<br><b style="color:var(--accent)">Harness² PPC: Đang chạy...</b>` : "";
    document.getElementById("telemetryBody").innerHTML =
      `Model: <b>${escapeHtml(t.strata_ok ? t.model : "OFFLINE")}</b><br>${gpus}<br>RAM: ${t.ram?.used_gib ?? "?"}/${t.ram?.total_gib ?? "?"} GiB${ppcLine}`;
  } catch {
    document.getElementById("telemetryBody").textContent = "Lỗi telemetry";
  }
}

async function refreshTargetSelect() {
  const data = await api("/api/systems");
  const sel = document.getElementById("targetSelect");
  const cur = sel.value;
  sel.innerHTML = `<option value="">Tự động nhận diện từ danh mục</option>`;
  for (const s of data.systems || []) {
    if (!s.enabled) continue;
    const opt = document.createElement("option");
    opt.value = `${s.display_name} (${s.id}, host=${s.hostname})`;
    opt.textContent = `[${s.group_name}] ${s.display_name} (${s.hostname})`;
    sel.appendChild(opt);
  }
  if (cur) sel.value = cur;
}

async function loadSessions() {
  const data = await api("/api/sessions");
  const list = document.getElementById("sessionList");
  list.innerHTML = "";
  const sessions = data.sessions || [];
  if (!activeSessionId && sessions.length) activeSessionId = sessions[0].id;
  for (const s of sessions) {
    const div = document.createElement("div");
    div.className = "session-item" + (s.id === activeSessionId ? " active" : "");
    div.textContent = s.title || s.id;
    div.onclick = () => selectSession(s.id, s.title);
    list.appendChild(div);
    if (s.id === activeSessionId) document.getElementById("activeTitle").textContent = s.title || s.id;
  }
  if (activeSessionId) await loadMessages(activeSessionId);
}

async function selectSession(id, title) {
  activeSessionId = id;
  document.getElementById("activeTitle").textContent = title || id;
  switchView("chat");
  await loadSessions();
}

async function loadMessages(sid) {
  const data = await api(`/api/sessions/${sid}/messages`);
  const feed = document.getElementById("chatFeed");
  feed.innerHTML = "";
  for (const m of data.messages || []) {
    const box = document.createElement("div");
    box.className = `msg ${m.role}`;
    if (m.role === "user") {
      box.textContent = m.content;
    } else {
      let html = "";
      if (m.reasoning) {
        html += `<details class="ag-group"><summary>💭 Suy luận (Thought)</summary><div class="ag-group-body"><pre class="thought-text">${escapeHtml(m.reasoning)}</pre></div></details>`;
      }
      const tcs = m.tool_traces || [];
      if (tcs.length) {
        const cards = tcs.map(tc => renderStepCard(tc.step, tc.name, tc.arguments, tc.result)).join("");
        html += `<details class="ag-group"><summary>⚙ Tiến trình thực thi (${tcs.length} bước)</summary><div class="ag-group-body">${cards}</div></details>`;
      }
      html += `<div class="md-body">${renderMarkdown(m.content)}</div>`;
      if (m.stats && m.stats.elapsed_s !== undefined) {
        const st = m.stats.status || "DONE";
        html += `<div class="stats-line"><span>Trạng thái: <b>${escapeHtml(st)}</b> · Công cụ: ${m.stats.steps} · ${m.stats.elapsed_s}s · Tokens: ${m.stats.prompt_tokens}+${m.stats.completion_tokens}</span></div>`;
      }
      box.innerHTML = html;
    }
    feed.appendChild(box);
  }
  feed.scrollTop = feed.scrollHeight;
}

async function newSession() {
  const ses = await api("/api/sessions", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ title: "Hội thoại mới" }),
  });
  activeSessionId = ses.id;
  document.getElementById("activeTitle").textContent = ses.title;
  switchView("chat");
  await loadSessions();
}

async function sendPrompt() {
  const input = document.getElementById("promptInput");
  const text = input.value.trim();
  if (!text) return;
  if (!activeSessionId) await newSession();
  input.value = "";
  input.style.height = "auto";
  const targetHint = document.getElementById("targetSelect").value || "";

  const feed = document.getElementById("chatFeed");
  const userDiv = document.createElement("div");
  userDiv.className = "msg user";
  userDiv.textContent = text;
  feed.appendChild(userDiv);

  const asstDiv = document.createElement("div");
  asstDiv.className = "msg assistant";
  asstDiv.innerHTML = `
    <details class="ag-group hidden" open><summary>💭 Đang suy luận...</summary><div class="ag-group-body"><pre class="thought-text"></pre></div></details>
    <details class="ag-group hidden" open><summary>⚙ Tiến trình thực thi</summary><div class="ag-group-body"></div></details>
    <div class="md-body"></div>`;
  const [thoughtGrp, toolsGrp, mdEl] = asstDiv.children;
  const thoughtEl = thoughtGrp.querySelector(".thought-text");
  const toolsBody = toolsGrp.querySelector(".ag-group-body");
  feed.appendChild(asstDiv);
  feed.scrollTop = feed.scrollHeight;

  let rawMd = "";
  let stepCount = 0;
  setBadge("Đang suy luận...");

  const resp = await fetch(`/api/sessions/${activeSessionId}/chat`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ message: text, target_hint: targetHint }),
  });
  const reader = resp.body.getReader();
  const dec = new TextDecoder();
  let buf = "";

  while (true) {
    const { done, value } = await reader.read();
    if (done) break;
    buf += dec.decode(value, { stream: true });
    const parts = buf.split("\n\n");
    buf = parts.pop();
    for (const part of parts) {
      if (!part.startsWith("data: ")) continue;
      const ev = JSON.parse(part.slice(6));
      if (ev.type === "reasoning_delta") {
        thoughtGrp.classList.remove("hidden");
        thoughtEl.textContent += ev.delta;
      } else if (ev.type === "content_delta") {
        rawMd += ev.delta;
        mdEl.innerHTML = renderMarkdown(rawMd);
      } else if (ev.type === "tool_call") {
        stepCount++;
        setBadge(`Đang chạy ${ev.name}...`);
        toolsGrp.classList.remove("hidden");
        toolsGrp.querySelector("summary").textContent = `⚙ Tiến trình thực thi (${stepCount} bước)`;
        toolsBody.insertAdjacentHTML("beforeend", renderStepCard(ev.step, ev.name, ev.arguments, null));
      } else if (ev.type === "tool_result") {
        const lastCard = toolsBody.lastElementChild;
        if (lastCard) lastCard.outerHTML = renderStepCard(ev.step, ev.name, {}, ev.result);
      } else if (ev.type === "done") {
        setBadge(ev.status || ev.stats?.status || "DONE");
        await loadSessions();
      } else if (ev.type === "error") {
        setBadge("ERROR");
        rawMd += `\n\n**[Lỗi]**: ${ev.error}`;
        mdEl.innerHTML = renderMarkdown(rawMd);
      }
      feed.scrollTop = feed.scrollHeight;
    }
  }
}

// ---------------- SYSTEMS VIEW ----------------
async function loadSystemsView() {
  const q = document.getElementById("sysSearchInput").value.trim();
  const [sysData, credData] = await Promise.all([
    api(`/api/systems?search=${encodeURIComponent(q)}`),
    api("/api/credentials"),
  ]);
  const grpSel = document.getElementById("sysGroupSelect");
  grpSel.innerHTML = (sysData.groups || []).map(g => `<option value="${g.id}">${escapeHtml(g.name)} (${escapeHtml(g.environment || "")})</option>`).join("");
  document.getElementById("groupsList").innerHTML = (sysData.groups || []).map(g =>
    `<span class="badge">${escapeHtml(g.name)}</span>`
  ).join("");

  const credsOpts = `<option value="">(Không gán tài khoản)</option>` + (credData.credentials || []).map(c =>
    `<option value="${c.id}">${escapeHtml(c.label)} (${escapeHtml(c.username)})</option>`
  ).join("");

  const cont = document.getElementById("systemsContainer");
  cont.innerHTML = "";
  for (const s of sysData.systems || []) {
    const card = document.createElement("div");
    card.className = "card";
    const epsHtml = (s.endpoints || []).map(e => `
      <div class="ep-row">
        <div>
          <b>${escapeHtml(e.display_name)}</b> [${escapeHtml(e.protocol)}] ${escapeHtml(e.address)}:${e.port}
          ${e.database_name ? `· DB: <code>${escapeHtml(e.database_name)}</code>` : ""}
          ${e.credential_label ? `· Cred: <code>${escapeHtml(e.credential_label)}</code>` : ""}
          · <span class="badge ${e.last_check_status === "ONLINE" ? "ok" : (e.last_check_status === "UNCHECKED" ? "" : "err")}">${escapeHtml(e.last_check_status)}</span>
        </div>
        <div class="row-gap">
          <button class="btn-secondary" onclick="checkEndpoint('${e.id}')">Kiểm tra</button>
          <button class="btn-secondary" onclick="deleteEndpoint('${e.id}')">Xóa</button>
        </div>
      </div>`).join("");
    card.innerHTML = `
      <div class="pane-header">
        <div>
          <b>${escapeHtml(s.display_name)}</b> <span class="badge">${escapeHtml(s.group_name)}</span>
          <span class="badge ${s.enabled ? "ok" : "err"}">${s.enabled ? "Enabled" : "Disabled"}</span>
          <div class="muted-note">Host: <code>${escapeHtml(s.hostname)}</code> · Aliases: ${escapeHtml((s.aliases || []).join(", "))} · OS: ${escapeHtml(s.os_type)}</div>
        </div>
        <div class="row-gap">
          <button class="btn-secondary" onclick="toggleSystem('${s.id}', ${!s.enabled}, '${escapeHtml(s.group_id)}', '${escapeHtml(s.display_name)}', '${escapeHtml(s.hostname)}')">${s.enabled ? "Disable" : "Enable"}</button>
          <button class="btn-secondary" onclick="deleteSystem('${s.id}')">Xóa</button>
        </div>
      </div>
      ${epsHtml}
      <div class="form-grid" style="margin-top:8px;">
        <input id="ep_name_${s.id}" placeholder="Tên endpoint">
        <select id="ep_proto_${s.id}"><option>SSH</option><option>PostgreSQL</option><option>SQL Server</option><option>HTTP</option><option>HTTPS</option></select>
        <input id="ep_addr_${s.id}" value="${escapeHtml(s.hostname)}" placeholder="Địa chỉ">
        <input id="ep_port_${s.id}" type="number" placeholder="Port" style="width:85px">
        <input id="ep_db_${s.id}" placeholder="Database (tùy chọn)">
        <select id="ep_cred_${s.id}">${credsOpts}</select>
        <button class="btn-secondary" onclick="addEndpoint('${s.id}')">+ Endpoint</button>
      </div>`;
    cont.appendChild(card);
  }
  await refreshTargetSelect();
}

window.checkEndpoint = async (eid) => {
  const res = await api(`/api/endpoints/${eid}/check`, { method: "POST", headers: { "Content-Type": "application/json" }, body: "{}" });
  alert(`Kết quả kiểm tra (${eid}): ${res.status}\n${res.detail}`);
  await loadSystemsView();
};
window.toggleSystem = async (sid, en, gid, dn, host) => {
  await api("/api/systems", { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ id: sid, group_id: gid, display_name: dn, hostname: host, enabled: en }) });
  await loadSystemsView();
};
window.deleteSystem = async (sid) => {
  await api(`/api/systems/${sid}`, { method: "DELETE" });
  await loadSystemsView();
};
window.deleteEndpoint = async (eid) => {
  await api(`/api/endpoints/${eid}`, { method: "DELETE" });
  await loadSystemsView();
};
window.addEndpoint = async (sid) => {
  const payload = {
    system_id: sid,
    display_name: document.getElementById(`ep_name_${sid}`).value.trim() || "Endpoint",
    protocol: document.getElementById(`ep_proto_${sid}`).value,
    address: document.getElementById(`ep_addr_${sid}`).value.trim(),
    port: Number(document.getElementById(`ep_port_${sid}`).value),
    database_name: document.getElementById(`ep_db_${sid}`).value.trim(),
    credential_id: document.getElementById(`ep_cred_${sid}`).value || null,
  };
  await api("/api/endpoints", { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(payload) });
  await loadSystemsView();
};

document.getElementById("addGroupBtn").onclick = async () => {
  const name = document.getElementById("grpName").value.trim();
  if (!name) return;
  await api("/api/groups", { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ name, environment: document.getElementById("grpEnv").value.trim() }) });
  document.getElementById("grpName").value = "";
  await loadSystemsView();
};
document.getElementById("addSystemBtn").onclick = async () => {
  const display_name = document.getElementById("sysDisplayName").value.trim();
  const hostname = document.getElementById("sysHostname").value.trim();
  if (!display_name || !hostname) return;
  const aliases = document.getElementById("sysAliases").value.split(",").map(s => s.trim()).filter(Boolean);
  await api("/api/systems", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ group_id: document.getElementById("sysGroupSelect").value, display_name, hostname, aliases, os_type: document.getElementById("sysOsType").value.trim() }),
  });
  document.getElementById("sysDisplayName").value = "";
  document.getElementById("sysHostname").value = "";
  await loadSystemsView();
};
document.getElementById("refreshSystemsBtn").onclick = loadSystemsView;
document.getElementById("sysSearchInput").oninput = loadSystemsView;

// ---------------- CREDENTIALS VIEW ----------------
async function loadCredentialsView() {
  const data = await api("/api/credentials");
  const cont = document.getElementById("credsContainer");
  cont.innerHTML = "";
  for (const c of data.credentials || []) {
    const card = document.createElement("div");
    card.className = "ep-row";
    card.innerHTML = `
      <div><b>${escapeHtml(c.label)}</b> · user: <code>${escapeHtml(c.username)}</code> · type: ${escapeHtml(c.secret_type)} · key_id: <code>${escapeHtml(c.key_id)}</code> · secret: <code>${escapeHtml(c.secret_masked)}</code></div>
      <button class="btn-secondary" onclick="deleteCred('${c.id}')">Xóa</button>`;
    cont.appendChild(card);
  }
}
window.deleteCred = async (cid) => {
  const res = await api(`/api/credentials/${cid}`, { method: "DELETE" });
  if (!res.ok) alert(res.message || "Không thể xóa");
  await loadCredentialsView();
};
document.getElementById("addCredBtn").onclick = async () => {
  const label = document.getElementById("credLabel").value.trim();
  const username = document.getElementById("credUser").value.trim();
  const secret_value = document.getElementById("credSecret").value;
  if (!label || !username || !secret_value) return;
  await api("/api/credentials", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ label, username, secret_type: document.getElementById("credType").value, secret_value }),
  });
  document.getElementById("credSecret").value = "";
  await loadCredentialsView();
};
document.getElementById("rotateKeyBtn").onclick = async () => {
  const res = await api("/api/credentials/rotate", { method: "POST", headers: { "Content-Type": "application/json" }, body: "{}" });
  alert(res.ok ? `Đã xoay khóa Fernet: ${res.old_key_id} → ${res.new_key_id} (${res.rotated_count} tài khoản)` : `Lỗi: ${res.error}`);
  await loadCredentialsView();
};

// ---------------- HARNESS2 VIEW ----------------
async function loadHarnessView() {
  const h = await api("/api/harness");
  const filesHtml = (h.workspace_files || []).map(f => `• <a href="/api/files/${encodeURIComponent(f)}" target="_blank">${escapeHtml(f)}</a>`).join("<br>");
  const ppc = h.ppc_state || {};
  document.getElementById("ppcStatusText").textContent = ppc.running ? "Đang chạy Propose–Probe–Compose..." : (ppc.last_result ? `Lần gần nhất: ok=${ppc.last_result.ok}, finals=${JSON.stringify(ppc.last_result.finals)}, elapsed=${ppc.last_result.elapsed_s}s` : "");
  document.getElementById("harnessBody").innerHTML =
    `<h4>Cây thành phần Harness² (c1..c8)</h4><pre>${escapeHtml((h.files || []).join("\n"))}</pre>` +
    `<h4>Experience Library (INDEX.md)</h4><pre>${escapeHtml(h.library_index || "(Chưa có bài học)")}</pre>` +
    `<h4>Tệp trong Workspace</h4><div>${filesHtml || "(Trống)"}</div>`;
}
document.getElementById("refreshHarnessBtn").onclick = loadHarnessView;
document.getElementById("runPpcBtn").onclick = async () => {
  const task_id = document.getElementById("ppcTaskId").value.trim() || "ppc_lab";
  const prompt = document.getElementById("ppcPrompt").value.trim();
  if (!prompt) return;
  document.getElementById("ppcStatusText").textContent = "Đang chạy Propose–Probe–Compose (k=1)...";
  const res = await api("/api/harness/improve", { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ task_id, prompt, domain: "aiops" }) });
  await loadHarnessView();
  alert(res.ok ? `PPC hoàn tất: chosen=${res.selection?.chosen_label}` : `PPC kết thúc: ${res.error || JSON.stringify(res.stages)}`);
};

function closeMobileSidebar() {
  document.getElementById("sidebar").classList.remove("open");
  document.getElementById("backdrop").classList.add("hidden");
}
document.getElementById("menuBtn").onclick = () => {
  document.getElementById("sidebar").classList.add("open");
  document.getElementById("backdrop").classList.remove("hidden");
};
document.getElementById("closeSidebarBtn").onclick = closeMobileSidebar;
document.getElementById("backdrop").onclick = closeMobileSidebar;

document.getElementById("themeBtn").onclick = () => {
  const html = document.documentElement;
  const next = html.getAttribute("data-theme") === "dark" ? "light" : "dark";
  html.setAttribute("data-theme", next);
  localStorage.setItem("aiops_theme", next);
  document.getElementById("themeBtn").textContent = next === "dark" ? "☀️" : "🌙";
};
const savedTheme = localStorage.getItem("aiops_theme") || "dark";
document.documentElement.setAttribute("data-theme", savedTheme);
document.getElementById("themeBtn").textContent = savedTheme === "dark" ? "☀️" : "🌙";

document.getElementById("widthBtn").onclick = () => {
  const cur = getComputedStyle(document.documentElement).getPropertyValue("--feed-max").trim();
  const next = cur === "920px" ? "100%" : "920px";
  document.documentElement.style.setProperty("--feed-max", next);
  document.getElementById("widthBtn").textContent = next === "920px" ? "↔ 920px" : "↔ Toàn trang";
};

document.getElementById("newSessionBtn").onclick = newSession;
document.getElementById("sendBtn").onclick = sendPrompt;
document.getElementById("promptInput").addEventListener("input", function () {
  this.style.height = "auto";
  this.style.height = Math.min(180, this.scrollHeight) + "px";
});
document.getElementById("promptInput").addEventListener("keydown", e => {
  if (e.key === "Enter" && !e.shiftKey) { e.preventDefault(); sendPrompt(); }
});
document.getElementById("reflectBtn").onclick = async () => {
  if (!activeSessionId) return;
  setBadge("Đang rút kinh nghiệm...");
  const res = await api(`/api/sessions/${activeSessionId}/reflect`, { method: "POST" });
  alert(res.ok ? `Đã lưu bài học vào Harness² Library:\n${res.experience.lesson}` : `Lỗi: ${res.error}`);
  setBadge("Sẵn sàng");
};

loadSessions();
refreshTargetSelect();
refreshTelemetry();
setInterval(refreshTelemetry, 10000);
