# k4_pilot_pg_check

- adopted: `c1`  (run `operational-lab-oc-seq1/k4_pilot_pg_check/c1`)
- components: 23 skills; 11,129 always-on chars

## Why this was chosen
trivial pool: single final at k=1; delivered without a selector session

## What each edit did
component: guardrails.md
candidates: c1, dom1, inv1
change: appended a 22-line always-on skill-trigger index — one Vietnamese "When '<domain problem>', load skill `<name>`" line per already-present domain skill (base file was a single two-sentence guardrail line with no trailing newline). Byte-identical in all three candidate trees; no candidate authored it differently.
observed: none of the indexed skills is opened in any recorded trajectory — the only skill() actions across the four rollouts are quick-check-and-verdict (c1.md:1, dom1.md:310), absent in base1.md and inv1.md; decisions/c1.md:4 asserts the same over base1/inv1/dom1. No run pair differs on this component, so trigger-on vs trigger-off is isolated nowhere. Note the record conflict: decisions/c1.md:4 logs this block as "dropped" ("shared plumbing, not an authored edit"), yet the adopted harness — byte-identical to pool/c1 and pool/dom1 — and every candidate tree retain it. All observed run-to-run behavioral differences track the quick-check pair (rows below), not this block.
verdict: confounded

component: systemprompt.md
candidates: c1, dom1 (inv1's copy is byte-identical to base_harness)
change: folded a one-line trigger clause into the existing "Chủ động tra cứu Skills…" sentence, naming the new skill: "…khi được yêu cầu kiểm tra nhanh trạng thái một đối tượng chỉ định và tóm tắt kết quả, load skill `quick-check-and-verdict`". c1 and dom1 carry byte-identical trees, so only this one form was tried.
observed: decisions/dom1.md:7 records that without this line the skill would never be opened; the two runs carrying it do load the skill — dom1.md:310 (after an inventory-list call) and c1.md:1 (as the very first action, before any measurement) — while inv1 (base prompt, no skill) never loads any skill. The clause appears in no run without the skill, and the skill appears in no run without the clause; neither component has an isolating run of its own.
verdict: confounded

component: skills/quick-check-and-verdict/SKILL.md
candidates: c1, dom1
change: new on-demand skill (absent from base_harness and from inv1): 7 sections — applicability condition; measure/interpret/classify/draft four-step procedure; artifact contract (exact requested shape, deliver values as measured, no "matches prior record" claim without re-measure and reconciliation); field-semantics rules (tool-envelope metadata ≠ server state; elapsed_s must never be reported as uptime; counts/roles are point-in-time snapshots); role-flag consistency; decision rule requiring explicit uncertainty; workspace-fact snapshot labelled re-verify-before-use.
observed: loaded in both runs carrying it (dom1.md:310-357; c1.md:1-48); both outputs end with an explicit uncertainty hedge (dom1.md:383 "chưa đo tải ghi/độ trễ nên không kết luận thêm được"; c1.md:93 "chưa đo tải ghi hay độ trễ"), while inv1.md:39-41 concludes without a hedge and with an unreconciled consistency claim ("khớp với ghi chú trước đó"), and base1.md:32→37 commits exactly the misread the skill's §4 names (elapsed_s 0.067 written up as "uptime 0.067s"). Record limit: inv1.md:41 also avoided the misread without the skill — it labels the same field "thời gian truy vấn ~0.06s" — so non-recurrence cannot be attributed to this edit; the dom1-vs-inv1 contrast (identical trees except this pair plus its trigger clause, one rollout per side) isolates activation and hedged judgment only, and neither pair component has a run of its own.
verdict: confounded

component: memory/
candidates: c1, dom1, inv1
change: deleted all 5 files (universal_infra_invariants.md, universal_opencode_ast_conventions.md, universal_safety_guardrails.md, universal_sqlserver_invariants.md, scoped_enterprise_ha_patterns.md); identical deletion in all three candidates.
observed: no trajectory reads or references any of these files. Side effect visible in the trees: LongTermMEMORY.md — byte-identical between base and every candidate — still instructs reading memory/universal_*.md and scoped_enterprise_ha_patterns.md on demand, leaving a dangling pointer no run ever hits. decisions/inv1.md:11 records the editor considering a related fix (K1/K3's db_read/exec-rw naming vs the actual runtime.inventory exec-ro CLI) and rejecting it because no moment shows confusion.
verdict: confounded

component: references/
candidates: c1, dom1, inv1
change: deleted all 8 files (3 infra diagnostic/standards docs, 4 sqlserver internals guides, 1 README); identical in all candidates.
observed: no run opens any of them; nothing in any trajectory diverges on their presence or absence, and no run pair isolates the deletion.
verdict: confounded

component: scripts/
candidates: c1, dom1, inv1
change: deleted the whole helper subtree — 7 infra scripts (python/shell) and 15 sqlserver SQL diagnostic/change templates — leaving only a placeholder scripts/README.md ("deterministic helpers… add one by emitting scripts/<name>.py"); identical in all candidates.
observed: no run executes any deleted script (base1.md's only tool calls are runtime.inventory --help and one exec-ro, base1.md:1,14). LongTermMEMORY.md K1/K3 still names scripts "09..14" — dangling after deletion, never hit by any run.
verdict: confounded

component: plugin/
candidates: c1, dom1, inv1
change: new directory containing only a scaffolding README.md (comment: plugins act inside the tool loop; "Add one as plugin/<name>.ts").
observed: no plugin file exists; no run interacts with the directory; decisions/dom1.md lists it among components kept unchanged with nothing in the trajectory showing a tool-loop problem needing it.
verdict: no observed effect

component: sub_agents/
candidates: c1, dom1, inv1
change: new directory containing only a scaffolding README.md ("delegated subagents, invoked with the task tool…").
observed: no AGENT.md; no run invokes the task tool or this directory in any of the four trajectories.
verdict: no observed effect

component: tool_descriptions/tool_guidance.md
candidates: c1, dom1, inv1
change: new empty file in a new directory.
observed: empty by construction; decisions/dom1.md records it as "empty tool_guidance.md (command/tool procedure belongs to the parallel candidate)"; no run reads it.
verdict: no observed effect

component: skills/README.md
candidates: c1, dom1, inv1
change: added a scaffolding placeholder inside the existing skills/ tree ("reusable workflows loaded on demand via the skill tool…"); base_harness's skills/ had no README.
observed: no run reads it; the directory's real on-demand mechanism is exercised only through the quick-check row above (c1.md:1, dom1.md:310).
verdict: no observed effect

## Transferable lesson
- **cue**: when an execution/observability tool returns an output envelope that mixes the measured result with fields describing the measurement run itself (elapsed time, row counts, truncation, verification flags), and the harness then asks the agent to summarize that envelope into a user-facing report, the summary step has no written rule for which fields describe the measured system and which describe the measuring call.
- **lesson**: in the skills/ tree, add an on-demand skill (skills/<name>/SKILL.md) that maps each envelope field to its operational meaning — explicitly that an execution-time field describes the query's run, never the system's uptime, that counts/roles are point-in-time snapshots needing re-measure, and that no claim may extend beyond what was measured — and in systemprompt.md fold a one-line trigger clause naming that skill into the existing skill-lookup sentence, keeping always-on cost at one line. Verify on the next rollout: the skill() action names it, and the report's closing line carries an explicit uncertainty statement instead of an overall health verdict.
- **evidence**: rows skills/quick-check-and-verdict/SKILL.md and systemprompt.md (c1, dom1) — both confounded as individual components, since the skill never runs without its clause and the clause never runs without the skill. Execution contrast: base1.md:32→37 renders elapsed_s 0.067 as "uptime 0.067s" and closes "DB healthy"; on trees identical except this pair, dom1.md:310 loads the skill and dom1.md:383 closes "chưa đo tải ghi/độ trễ nên không kết luận thêm được"; c1.md:1 and c1.md:93 repeat activation plus hedge. Narrowed to what the record shows: inv1.md:41 avoided the uptime misread without the skill, so non-recurrence is not attributable to this edit — activation and hedged judgment are the demonstrated effects.
- **confidence**: medium — the mechanism (trigger clause → skill load → hedged verdict) is demonstrated concretely in two runs with cited divergence points, but the pair was never isolated component-by-component, the no-edit comparison rests on a single rollout (inv1), and the motivating failure also failed to recur on the unedited side.
