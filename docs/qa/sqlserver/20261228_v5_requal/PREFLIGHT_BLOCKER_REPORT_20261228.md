# PREFLIGHT VERIFICATION & PRE-INFERENCE SCOPE GATE REPORT (`2026-12-28`, IDE SQL SERVER)

- **Evaluator**: IDE Antigravity SQL Server (Independent Black-Box QA)
- **Directive**: `https://github.com/anhluongtuan1991-ops/LocalAIOps-Qwen4-Harness2/issues/5#issuecomment-8140692863`
- **Gate Status**: **`PREFLIGHT_LIVE_VERIFIED` • `BLOCKED_BEFORE_INFERENCE` (Awaiting Narrow `X-QA-Eval-Token` for Web UI `Eval QA` Scope `sqlserver-v5-requal-20261228`)**
- **Locked Protocol**: `PRE_DECLARED_SQL_V5_REQUAL_PROTOCOL.md` (`12,731` bytes, **`SHA-256: 8e01b1731649124e5da3add2c1b387853d3944545ccf192b51c3d9bac9ebb2da`**, locked at `2026-12-28T06:07:15Z` prior to any inference)
- **Operational Non-Contamination Proof**: **`0` inference turns executed**, **`0` operational (`portal_live`) sessions created** (`90` before == `90` after), **`0` candidate/store mutations** (`total_candidates = 102`, `operational_stored = 20`, `operational_usable = 4`, `evaluation_archived = 71`, `unknown_provenance = 11`, `teacher_experiences = 34` unchanged).

---

## 1. Independent Pre-Run Production Baseline Verification (`LIVE_VERIFIED`)

| Component | Expected (`#8140692863` §1) | Independently Verified on `https://10.176.69.41:8443` | Status |
| :--- | :--- | :--- | :---: |
| **Core Deployed SHA** | `9860af5eb600d91506a6be61a2bc9d9c8e473746` *(HEAD `651658e2...` adds evidence only)* | `git_sha = "9860af5eb600d91506a6be61a2bc9d9c8e473746"` (`runtime/knowledge_sync.py` `SHA-256: 7d5a42fa218dd789d424fa047848a560fddb48aa96aef266e612a159f0db8997`) | **`MATCH`** |
| **UI Deployed SHA & Assets** | Record actual deployed UI SHA & hashes | **`20de913ff6fac00e08ff4546b845a51763c302ef`** (`feature/all-in-one-web-ui`)<br/>`index.html`: `3c1c0a13b6c58bc9482f0ead111ca17ec8c612da3f7d49b4fd3a2b19334a67b8`<br/>`/assets/index-fCfNvSIp.js`: `8c6c71b375d0a2737de27b8d526def1ab18ee59234e44ebe424579d2d4381d0d` | **`VERIFIED`** |
| **Model, Engine & GPUs** | `qwen4-35b-a3b-compact` / `Strata`, `262144` ctx, `parallel=3` | `qwen4-35b-a3b-compact`, `Strata v0.1.88`, `context=262144`, `parallel=3`, `kv=int8`, `drafting=mtp`, `cache_slots=12`, `GPU0=RTX 2070 SUPER`, `GPU1=Quadro P5000` | **`MATCH`** |
| **Harness², Skills, Teacher & Memory** | `39/39` Harness², `22/22` Skills, `34` Teacher, Memory | `overall_status=MATCH`, `upstream_harness2=39/39 MATCH`, `skills=22/22 MATCH` (`runtime_discovery=22`), `teacher_experiences=34`, `LongTermMEMORY.md` (`43fd95ee...`, `6/6` modules) | **`MATCH`** |
| **Automatic Learning V5 Policy** | Reflection `ON`, Auto-Admit `op=true, eval=true, unk=false`, `requires_owner_admission=false`, Teacher MCP `OFF` | `auto_reflection_enabled=true`, `auto_admit_enabled=true`, `auto_admit_policy={"operational": true, "evaluation": true, "unknown": false}`, `requires_owner_admission=false`, `teacher_mcp_enabled=false`, `recovery_required=false` | **`MATCH`** |
| **`/ppc` `"Chi tiết"` Modal (`QA-SQL-DEFECT-01` Retest)** | Zero React Error `#31` crash, zero `[object Object]` | Clicked `"Chi tiết"` across 3 V5 candidates on `/ppc` + F5 reload (`screenshots/02_ppc_chi_tiet_card_1..3.png`, `03_ppc_after_f5_reload.png`): **`0` React 500 crashes, `0` `[object Object]`, `0` page errors** | **`FIXED (LIVE_VERIFIED)`** |
| **Authoritative Read-Only Scope API** | `GET /api/learning/session-scopes/<sid>` accurate | `ses_nonexistent_sql_requal_20261228` $\rightarrow$ `{"ok": true, "provenance_scope": "unknown", "directory": null}`; `ses_d44ea103cffeX965by4cRL6fxP` $\rightarrow$ `{"provenance_scope": "evaluation", "evaluation_scope": "eval-ab2-9860af5", "directory": "/data/aiops-qwen4/workspace/eval_scopes/eval-ab2-9860af5"}` | **`PASS`** |

---

## 2. Exact Pre-Inference Blocker (`#8140692863` §1 Bullet 4 Compliance)

Per `#issuecomment-8140692863` §1:
> *"Mọi session QA phải thuộc một evaluation_scope duy nhất, mới và xác thực (ví dụ `sqlserver-v5-requal-20261228`). Dùng cơ chế đăng ký trusted QA scope hiện hành đã được Owner cấp quyền trước inference; xác nhận session/oc_sid/scope/directory bằng read-only API, không giả mạo header, không dùng admin/token để bypass tool/permission/admission. Nếu Web UI mặc định operational và chưa có cách gắn scope hợp lệ, báo BLOCKED trước inference, yêu cầu đúng cơ chế hiện có; tuyệt đối không dùng operational làm fallback."*

### Empirical Reproduction on Chrome Web UI (`https://10.176.69.41:8443/chat`):
1. Web UI `/chat` defaults to **`Op` (`operational`)**.
2. Toggling **`Op` $\rightarrow$ `Eval QA`** in the sidebar exposes two inputs (`screenshots/05_chat_eval_qa_missing_token_blocked_403.png`):
   - `Evaluation scope`: filled with `sqlserver-v5-requal-20261228`
   - `QA Token`: `X-QA-Eval-Token (in-memory)`
3. Because **no `X-QA-Eval-Token` credential has been supplied to this IDE workstation** (and QA strictly obeys zero host-secret probing and zero `X-Admin-Token` usage), submitting a session creation request in `Eval QA` mode sends:
   - `POST https://10.176.69.41:8443/api/opencode/session`
   - Headers: `x-aiops-provenance-scope: evaluation`, `x-aiops-evaluation-scope: sqlserver-v5-requal-20261228`
   - Body: `{"provenance_scope":"evaluation","evaluation_scope":"sqlserver-v5-requal-20261228"}`
   - Response: **`HTTP 403`** (`{"ok": false, "error": "cross_origin_forbidden", "message": "Yêu cầu cross-origin không được phép."}`)
4. **Fail-Closed Verification (`PASS`)**: Web UI R3.1 guard **blocked inference completely** and created **`0` fallback `operational` sessions** in `portal_live` (`new_operational_sessions_created = []`).

### Two Minor UI / Error-Message Defects Noted During Preflight (Non-Blocking Once `X-QA-Eval-Token` Is Provided):
- **`QA-SQL-REQUAL-OBS-01` (P2 UI Layout & Silent Error Feedback in `Eval QA` Mode)**:
  - On `/chat`, toggling `Eval QA` renders the purple `Eval scope / QA Token` panel twice and overflows the `Phiên gần đây` flex row horizontally (`screenshots/05_chat_eval_qa_missing_token_blocked_403.png`), pushing the sidebar session list off-canvas to the left.
  - When `POST /api/opencode/session` returns `HTTP 403`, `/chat` displays **no visible error banner/toast** to the operator (only logging `[assistant-ui] Message append failed` in DevTools Console while clearing the chat input).
- **`QA-SQL-REQUAL-OBS-02` (P3 Misleading `403 cross_origin_forbidden` Error Code on Missing `X-QA-Eval-Token` via `:8443`)**:
  - When `X-QA-Eval-Token` is absent or not yet provisioned in `/data/aiops-qwen4/secrets/qa_eval.token`, `POST /api/opencode/session` falls back to `_is_admin_mutation_allowed()`, where browser `Origin: https://10.176.69.41:8443` mismatches Nginx-proxied `Host: 10.176.69.41` (port `:8443` stripped), returning `"cross_origin_forbidden"` instead of `"qa_eval_token_required"`. Note: When `/data/aiops-qwen4/secrets/qa_eval.token` exists on `10.176.69.41` and matches `X-QA-Eval-Token`, `web_server.py` reads `secrets/qa_eval.token` dynamically per request and sets `allowed = True, 200` **without requiring any service restart or code change**.

---

## 3. Exact Action Needed from Owner to Resume Full Execution Immediately

To proceed immediately with all locked tracks (`B_ctrl → A → Watcher Auto-Admit → B_post`, `G01–G03`, `T01–T10`, `K10`, and Adaptive Latency) inside `sqlserver-v5-requal-20261228` via Chrome Web UI:
1. Ensure `/data/aiops-qwen4/secrets/qa_eval.token` exists on `10.176.69.41` (read dynamically by `runtime.web_server`, **zero restart required**), and
2. Provide the narrow **`X-QA-Eval-Token`** value in the IDE SQL Server chat session (never committed to Git or persisted to disk/localStorage; entered strictly in-memory in Chrome Web UI's `QA Token` field).
