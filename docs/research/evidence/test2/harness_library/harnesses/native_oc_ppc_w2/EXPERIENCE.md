# native_oc_ppc_w2

- adopted: `c1`  (run `operational-lab-oc-seq1/native_oc_ppc_w2/c1`)
- components: 1 skills; 3,550 always-on chars

## Why this was chosen
trivial pool: single final at k=1; delivered without a selector session

## What each edit did
component: LongTermMEMORY.md
candidates: inv1
change: Appended one anchored line recording the verified inventory CLI as a fixed invocation: `python3 -m runtime.inventory` with subcommands `list` / `get <name|alias|id>` / `test <endpoint_id>` / `exec <endpoint_id> '<payload>'`, payload rules (SSH = one shell command; PostgreSQL/SQL Server = one SQL statement; HTTP adds `--method`/`--path`), default DB `$AIOPS_DB_PATH` = /data/aiops-qwen4/data/sessions.db (overridable with `--db`), and result shapes (SSH -> `exit_code`/`stdout`; SQL -> `columns`/`rows`); plus two negative facts: `python3 -m inventory` fails ("No module named inventory") and the real module is the `runtime` package at /data/aiops-qwen4/app, already on PYTHONPATH, so do not `find`/hunt the filesystem.
observed: Divergence at the first tool call. base1.md:16 -- the run lacking this line opened with the exact invocation the line forbids (`python3 -m inventory list`), failed with "No module named inventory" (base1.md:17), then burned a filesystem-wide `find /` that timed out (base1.md:19-37) and reads of decoy copies (base1.md:43-196) before the correct `python3 -m runtime.inventory list` at base1.md:240: 10 discovery/recovery actions, 13 total, answer at base1.md:514. inv1.md:1 -- the run carrying this line opened with the recorded invocation, issued two measured execs (inv1.md:244 `uname -r`, inv1.md:256 `SELECT version();`), 3 actions total, answer at inv1.md:274. Both trajectories reached the same correct versions (kernel 5.15.0-181-generic; PostgreSQL 14.25 (Debian 14.25-1.pgdg13+1)), so the change shows up only as discovery cost, not correctness. Rests on one rollout per side and shares the four scaffold READMEs every candidate carries, so it cannot cleanly isolate the line.
verdict: confounded
component: skills/inventory-verify/SKILL.md
candidates: dom1, c1
change: Added a new skill file (new `skills/inventory-verify/` directory) carrying the same verified-CLI mechanism: exact subcommands (sourced from the `__main__` block of /data/aiops-qwen4/app/runtime/inventory.py), endpoint anchors (lab-infra `sys_763807c9`/`ep_42d07b7a` -> `5.15.0-181-generic`; lab-pg `sys_5f114bdc`/`ep_c9ae9c17` -> `PostgreSQL 14.25 (Debian 14.25-1.pgdg13+1)`), decision rules (measured `exec` output beats `os_type`/`last_check_detail` metadata; report at measured granularity; each requested value appears once, in the delivered shape), and an artifact contract.
observed: dom1.md:1 and c1.md:1 -- both sessions carrying this skill opened with `skill({"name":"inventory-verify"})` and went straight to the verified invocation (list at dom1.md:43 / c1.md:43, execs at dom1.md:286,298 / c1.md:286,298): 4 actions, answers at dom1.md:316 / c1.md:316. Against base1.md:16, which guessed the entry point. But the file shipped together with the systemprompt.md trigger line below, and dom1.md/c1.md are two sessions of the SAME harness tree, not two isolating forms -- no execution contains the skill without the trigger or the trigger without the skill, so the file's effect cannot be separated from the line's.
verdict: confounded
component: systemprompt.md
candidates: dom1, c1
change: Added one always-on trigger line: "Khi cần đo version/trạng thái của hệ thống trong danh mục, load skill `inventory-verify`." (when measuring version/status of a cataloged system, load the skill). The base systemprompt.md mentions no skill at all; without this line nothing in the harness directs the agent to the new skill.
observed: dom1.md:1 -- the first action is the skill load, which only the edited systemprompt.md could have requested; the base systemprompt's run instead guessed the CLI (base1.md:16). Same un-isolability as the row above: this line and the SKILL.md file always ship together (dom1 = c1 = the final harness), and dom1's decision notes the line was required by the skill-validation rule, yet no run carries exactly one of the two, so this row cannot stand apart from the SKILL.md row. Whether the trigger line costs anything when unused was never exercised in either direction.
verdict: confounded
component: plugin/README.md, scripts/README.md, skills/README.md, sub_agents/README.md
candidates: inv1, dom1, c1
change: Added four scaffold docs, each a short HTML comment (c5-c8) explaining how to add a component to that directory (plugin, script, skill, sub-agent); byte-identical across all three candidates and the final harness (md5-verified) and absent from base_harness.
observed: No trajectory ever read or referenced them -- a grep for `README` across all four rollouts returns nothing, and none of the final answers cite them. They changed nothing in any execution, and being identical in every candidate, no comparison could vary them.
verdict: no observed effect

## Transferable lesson
- **cue**: A harness run opens by guessing how to invoke a workspace tool that the harness never documents: the first action runs a plausible-but-wrong entry point, then spends calls on filesystem-wide discovery and decoy source reads before reaching the right one; the task can still finish correctly, so only the path is wasted.
- **lesson**: Check whether the harness records the exact verified invocation (and its known wrong form) for workspace CLIs; when it does not, encode both into a fact-carrying component -- an anchored line in `LongTermMEMORY.md` (always-on), or an on-demand skill `skills/<name>/SKILL.md` plus a load trigger in `systemprompt.md` -- then verify by comparing the next run's first tool call against the recorded invocation instead of a guess.
- **evidence**: Rests on the confounded edit rows above: LongTermMEMORY.md/inv1 (base1.md:16-17 guessed the forbidden invocation and detoured ~10 actions, including a timed-out `find /`, to base1.md:240 vs inv1.md:1 opening clean, 3 actions, answer inv1.md:274) and skills/inventory-verify/SKILL.md + systemprompt.md for dom1/c1 (dom1.md:1 and c1.md:1 opened with the skill load, 4 actions, answers dom1.md:316 / c1.md:316). The record shows the shape -- unrecorded invocation -> guessed open -> discovery detour; either recorded form -> verified open -- but every contrast is single-run and the skill evidence bundles two components no execution isolates, so no attribution is claimed.
- **confidence**: low -- one rollout per harness per contrast, dom1.md and c1.md are near-identical sessions of the same tree (no independent repetition), and the skill evidence bundles two components no execution isolates; the pattern is coherent across three runs and visible at the first action, but nothing here is replicated.
