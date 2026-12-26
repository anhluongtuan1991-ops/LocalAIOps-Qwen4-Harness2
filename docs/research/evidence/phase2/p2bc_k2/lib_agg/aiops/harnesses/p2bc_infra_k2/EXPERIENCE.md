# p2bc_infra_k2

- adopted: `agg2`  (run `operational-lab-oc-agg2/p2bc_infra_k2/agg2`)
- components: 1 skills; 2,549 always-on chars

## Why this was chosen
No context/source/ exists, so fidelity can't be checked against source; judgment rests on conformance to task.md and internal consistency. Both deliver the required three parts (health+stats, processes/disk/memory, evidence with commands) in Vietnamese. A contains an arithmetic self-contradiction: it counts 58 nginx workers yet explains them as `worker_processes auto` on 56 visible CPUs (auto would yield 56, not 58) — internal-consistency defect. B is self-consistent (56 workers = nproc 56, haproxy running, etime matches container uptime) and adds exact command strings, port-mapping verification, and a scope warning on df/free — the same conformance the task asks for without extras that break shape.

## What each edit did
component: guardrails.md
candidates: dom2, agg1, agg2
change: added the same trigger line that activates the `lab-infra-health-report` skill on lab-infra health/stats requests
observed: the skill loaded as the first action in all three edited runs (dom2.md:1-3, agg1.md:1-3, agg2.md:1-3); neither base run ever activated a skill and both fell back to manual awk
verdict: helped
component: skills/infra-health/SKILL.md
candidates: dom1
change: rich, anchor-style procedure body mandating header-name-based CSV parsing, whose parse step points at a top-level script (`python3 scripts/haproxy_stats.py '<URL>'`, dom1.md:23) while the script itself sits outside the skill directory
observed: the skill loaded but its referenced script was unreachable — the run globbed `.opencode/skills/infra-health/scripts/*` and got "No files found" (dom1.md:197-198), then fell back to manual awk with four consecutive failures (an all-None column pass, then SyntaxError dom1.md:294, KeyError 'svname' dom1.md:304, AttributeError dom1.md:314) before finally parsing correctly; the report was still correct, so the mismatch cost recovery turns rather than correctness
verdict: hurt
component: skills/lab-infra-health-report/SKILL.md
candidates: dom2
change: 43-line self-contained body — header-name parse procedure, aggregate-row warning, host/container scope rules — with no helper script anywhere in the harness
observed: the run parsed by header manually and correctly (stot=36, hrsp_2xx=33, deliverables/dom2/answer.md.txt:17) and produced a self-consistent report (56 workers = nproc, :27, :48) with no script at all
verdict: helped
component: skills/lab-infra-health-report/SKILL.md with scripts/lab-infra-health-report/scripts/haproxy_stats.py co-located inside the skill
candidates: agg2
change: dom2's body plus four additions (aggregate-row rule, mandatory parse procedure naming the co-located script, DB-UNREACHABLE-as-driver-gap note, "đáng lưu ý ≠ lỗi" rule); the parser script sits in the skill directory with a zero-arg default URL, stdin `-` mode, JSON unwrapping, aggregate lines to stderr, exit codes 0/1/2
observed: the co-located script was listed in `<skill_files>` (agg2.md:63-65); the agent curled the CSV to a file and in one call ran the script with `- < file`, getting parser_exit=0, the correct backend row, and aggregates cleanly separated to stderr (agg2.md:213-225); its deliverable is internally consistent (56 workers = nproc 56, deliverables/agg2/answer.md.txt:33, 54-55)
verdict: helped
component: scripts/haproxy_stats.py (top-level)
candidates: agg1, inv1, inv2, dom1
change: a new deterministic header-based parser placed at top level in four interface variants — agg1 argparse `--url` with built-in default; inv1 `[--url URL] [FILE ...]` reading stdin by default (no args → exit 2 "empty input"); inv2 `--url` only (rejects positional args); dom1 pointed-at by its skill body but located here
observed: dom1's copy was never found (dom1.md:197-198); inv1's bare invocation hit "empty input" and the agent had to read all 122 lines of source to learn usage (inv1.md:275-276, 279-281), then parsed correctly yet its report mis-transcribed the script's own 4xx=3 as "không có 4xx/5xx" (inv1.md:408-415 vs deliverables/inv1/answer.md.txt:29, 31); inv2 rejected a positional file path (inv2.md:289-299) before succeeding bare; agg1 found it by glob and its bare run worked, yielding correct hrsp_3xx=0 / hrsp_4xx=3 (agg1.md:320-321, 355-360). Each variant has a single rollout and each run bundled other components, so placement and interface effects cannot be isolated
verdict: confounded
component: tool_descriptions/tool_guidance.md
candidates: inv1, agg1
change: inv1 added a long bullet documenting the script's path, usage (URL / files / stdin), exit-code semantics, and guards against past awk column misreads; agg1 added a shorter bullet pointing at the same path with auto-unwrap and exit semantics
observed: in both runs the bullet steered the agent to glob-found and execute the top-level script instead of writing awk — inv1.md:244-257 then :408-415; agg1.md:320-360 — and both parsed by header name, avoiding exactly the failures that hit the base runs (base1.md:67-71 awk mislabeling with "lbtot=21" actually the stot column; base1 deliverable shipped lbtot=2272, the `bin` column, deliverables/base1/answer.md.txt:9; base2.md:332 shipped hrsp_3xx=3 where the true row had 4xx=3). Each candidate bundled several components with one rollout each, so the bullet's isolated effect cannot be separated from the script-interface frictions around it
verdict: confounded
component: systemprompt.md
candidates: dom1
change: added an `infra-health` activation trigger only (no other prompt changes)
observed: the trigger fired — the run loaded the skill whose body then pointed at the unreachable script (dom1.md:23 → :197-198). Activation itself worked and matches the guardrails-trigger runs (dom2/agg1/agg2 all loaded on first action), but it did nothing about the dangling-pointer arc that followed
verdict: helped
component: systemprompt.md
candidates: inv2
change: split edit — removed the "verify from actual output" clause and added a script-pointer bullet
observed: one rollout, two bundled changes, no isolating execution; the friction observable in inv2.md (permission rule blocking two /tmp writes, :251-258 area; script CLI rejecting a positional file, :289-299) traces to the separate script-interface component, so the prompt edit's own effect on execution cannot be read from this run
verdict: confounded
component: LongTermMEMORY.md
candidates: dom1, agg2
change: replaced task-specific long-term memory content with universal operating rules (identical form in both candidates)
observed: no observable difference — both dom1 and agg2 started clean through their skills (dom1.md:23 loaded body, agg2.md:1-3), and the base runs re-resolved environment facts without issue too; nothing in any trajectory diverges in a way the trim explains
verdict: no observed effect

## Transferable lesson
- **cue**: a harness edit adds a skill whose procedure consumes machine-generated tabular status output (CSV/stats pages) and also ships a deterministic parser script for that output
- **lesson**: in the same edit that adds the skill body, place the parser script inside the skill's own directory and reference it from the body by that relative path; give it a zero-argument default input path, explicit exit codes, and route non-fatal aggregate/diagnostic lines to stderr instead of the result stream, so the skill's mandatory procedure resolves to one executable call with no discovery step
- **evidence**: the skills rows carry the contrast — dom1's body pointed its parse step at a top-level script the run globbed without success (dom1.md:197-198 "No files found"), after which manual awk failed four times (dom1.md:294, 304, 314); dom2's self-contained body succeeded with no script at all; agg2's co-located script appeared in `<skill_files>` (agg2.md:63-65) and its mandatory procedure executed in one call with exit 0 and stderr-separated aggregates (agg2.md:213-225). The scripts/tool_guidance rows (confounded) corroborate from the other side: every orphaned top-level placement added an interface detour (inv1.md:275-281 "empty input" plus a 122-line source read; inv2.md:289-299 unrecognized arguments). What the record shows is the failure mode — a body referencing a script that is not co-located — and that co-location is the form that ran clean; co-location's benefit rests on one rollout each side, so the claim is kept to the mismatch itself
- **confidence**: medium — the failure mode (dom1) and the clean fix (agg2) are each backed by a single rollout, and the top-level variants' frictions are confounded with their interface choices; the contrast is concrete and observable in the trajectories, which makes it transferable, but one-side-per-form support caps it below high
