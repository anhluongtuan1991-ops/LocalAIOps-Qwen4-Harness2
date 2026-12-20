let activeSessionId = null;

async function api(path, opts = {}) {
  const res = await fetch(path, opts);
  return res.json();
}

function escapeHtml(s) {
  return String(s || "").replace(/[&<>]/g, c => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;" }[c]));
}

async function refreshTelemetry() {
  try {
    const t = await api("/api/telemetry");
    const gpus = (t.gpus || []).map(g =>
      g.error ? `GPU err: ${g.error}` : `GPU${g.index} (${g.name.replace("NVIDIA GeForce ", "")}): ${g.vram_used_mib}/${g.vram_total_mib} MiB (${g.temp_c}°C)`
    ).join("<br>");
    document.getElementById("telemetryBody").innerHTML =
      `Strata: <b>${t.strata_ok ? t.model : "OFFLINE"}</b><br>${gpus}<br>RAM: ${t.ram?.used_gib ?? "?"}/${t.ram?.total_gib ?? "?"} GiB`;
  } catch (e) {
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
  }
  if (activeSessionId) await loadMessages(activeSessionId);
}

async function selectSession(id, title) {
  activeSessionId = id;
  document.getElementById("activeTitle").textContent = title || id;
  await loadSessions();
}

async function loadMessages(sid) {
  const data = await api(`/api/sessions/${sid}/messages`);
  const feed = document.getElementById("chatFeed");
  feed.innerHTML = "";
  for (const m of data.messages || []) {
    const box = document.createElement("div");
    box.className = `msg ${m.role}`;
    let html = "";
    if (m.reasoning) {
      html += `<details><summary>Suy luận (Reasoning)</summary><pre>${escapeHtml(m.reasoning)}</pre></details>`;
    }
    for (const tc of m.tool_traces || []) {
      const ok = tc.result?.ok !== false;
      html += `<div class="tool-box ${ok ? "" : "fail"}"><b>[${tc.step}] ${escapeHtml(tc.name)}</b> ${escapeHtml(JSON.stringify(tc.arguments))}\n→ exit=${tc.result?.exit_code ?? (ok ? 0 : 1)} | ${escapeHtml((tc.result?.stdout || tc.result?.error || tc.result?.content || "").slice(0, 500))}</div>`;
    }
    html += `<div>${escapeHtml(m.content)}</div>`;
    if (m.stats && m.stats.elapsed_s !== undefined) {
      const st = m.stats.status || "DONE";
      html += `<div class="stats-line">Trạng thái: <b>${escapeHtml(st)}</b> | Công cụ: ${m.stats.steps} | Thời gian: ${m.stats.elapsed_s}s | Tokens: ${m.stats.prompt_tokens}+${m.stats.completion_tokens}</div>`;
    }
    box.innerHTML = html;
    feed.appendChild(box);
  }
  feed.scrollTop = feed.scrollHeight;
}

async function newSession() {
  const ses = await api("/api/sessions", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ title: "Phiên làm việc mới" }),
  });
  activeSessionId = ses.id;
  document.getElementById("activeTitle").textContent = ses.title;
  await loadSessions();
}

async function sendPrompt() {
  const input = document.getElementById("promptInput");
  const text = input.value.trim();
  if (!text) return;
  if (!activeSessionId) await newSession();
  input.value = "";

  const feed = document.getElementById("chatFeed");
  const userDiv = document.createElement("div");
  userDiv.className = "msg user";
  userDiv.textContent = text;
  feed.appendChild(userDiv);

  const asstDiv = document.createElement("div");
  asstDiv.className = "msg assistant";
  const toolsEl = document.createElement("div");
  const textEl = document.createElement("div");
  asstDiv.appendChild(toolsEl);
  asstDiv.appendChild(textEl);
  feed.appendChild(asstDiv);
  feed.scrollTop = feed.scrollHeight;

  document.getElementById("statusBadge").textContent = "Đang xử lý...";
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
      if (ev.type === "content_delta") {
        textEl.textContent += ev.delta;
      } else if (ev.type === "tool_call") {
        const tb = document.createElement("div");
        tb.className = "tool-box";
        tb.textContent = `[Bước ${ev.step}] Đang chạy ${ev.name}: ${JSON.stringify(ev.arguments)}`;
        toolsEl.appendChild(tb);
      } else if (ev.type === "tool_result") {
        const tb = document.createElement("div");
        const ok = ev.result?.ok !== false;
        tb.className = `tool-box ${ok ? "" : "fail"}`;
        tb.textContent = `[Kết quả ${ev.name}] exit=${ev.result?.exit_code ?? (ok ? 0 : 1)} | ${(ev.result?.stdout || ev.result?.error || ev.result?.content || "").slice(0, 400)}`;
        toolsEl.appendChild(tb);
      } else if (ev.type === "done") {
        const st = ev.status || ev.stats?.status || "DONE";
        document.getElementById("statusBadge").textContent = st === "DONE" ? "Hoàn tất" : (st === "INCOMPLETE" ? "Chưa hoàn tất (INCOMPLETE)" : "Lỗi (ERROR)");
        await loadSessions();
      } else if (ev.type === "error") {
        document.getElementById("statusBadge").textContent = "Lỗi";
        textEl.textContent += `\n[Lỗi]: ${ev.error}`;
      }
      feed.scrollTop = feed.scrollHeight;
    }
  }
}

document.getElementById("newSessionBtn").onclick = newSession;
document.getElementById("sendBtn").onclick = sendPrompt;
document.getElementById("promptInput").addEventListener("keydown", e => {
  if (e.key === "Enter" && !e.shiftKey) { e.preventDefault(); sendPrompt(); }
});
document.getElementById("reflectBtn").onclick = async () => {
  if (!activeSessionId) return;
  document.getElementById("statusBadge").textContent = "Đang rút kinh nghiệm...";
  const res = await api(`/api/sessions/${activeSessionId}/reflect`, { method: "POST" });
  alert(res.ok ? `Đã lưu bài học vào Harness² Library:\n${res.experience.lesson}` : `Lỗi: ${res.error}`);
  document.getElementById("statusBadge").textContent = "Sẵn sàng";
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
