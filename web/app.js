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
  const summary = args?.command ? args.command : (args?.path || args?.url || JSON.stringify(args || {}));
  const outTxt = hasRes ? (result.stdout || result.error || result.content || "") : "Đang chạy...";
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

async function refreshTelemetry() {
  try {
    const t = await api("/api/telemetry");
    const gpus = (t.gpus || []).map(g =>
      g.error ? `GPU err: ${escapeHtml(g.error)}` : `GPU${g.index} (${escapeHtml(g.name.replace("NVIDIA GeForce ", ""))}): ${g.vram_used_mib}/${g.vram_total_mib} MiB · ${g.temp_c}°C`
    ).join("<br>");
    document.getElementById("telemetryBody").innerHTML =
      `Model: <b>${escapeHtml(t.strata_ok ? t.model : "OFFLINE")}</b><br>${gpus}<br>RAM: ${t.ram?.used_gib ?? "?"}/${t.ram?.total_gib ?? "?"} GiB`;
  } catch {
    document.getElementById("telemetryBody").textContent = "Lỗi telemetry";
  }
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
  closeMobileSidebar();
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
  closeMobileSidebar();
  await loadSessions();
}

async function sendPrompt() {
  const input = document.getElementById("promptInput");
  const text = input.value.trim();
  if (!text) return;
  if (!activeSessionId) await newSession();
  input.value = "";
  input.style.height = "auto";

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
    body: JSON.stringify({ message: text }),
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
document.getElementById("harnessModalBtn").onclick = async () => {
  const h = await api("/api/harness");
  const filesHtml = (h.workspace_files || []).map(f => `• <a href="/api/files/${encodeURIComponent(f)}" target="_blank">${escapeHtml(f)}</a>`).join("<br>");
  document.getElementById("harnessBody").innerHTML =
    `<h4>Cây thành phần Harness² (c1..c8)</h4><pre>${escapeHtml((h.files || []).join("\n"))}</pre>` +
    `<h4>Experience Library (INDEX.md)</h4><pre>${escapeHtml(h.library_index || "(Chưa có bài học)")}</pre>` +
    `<h4>Tệp trong Workspace</h4><div>${filesHtml || "(Trống)"}</div>`;
  document.getElementById("harnessModal").classList.remove("hidden");
};
document.getElementById("closeModalBtn").onclick = () => document.getElementById("harnessModal").classList.add("hidden");

loadSessions();
refreshTelemetry();
setInterval(refreshTelemetry, 10000);
