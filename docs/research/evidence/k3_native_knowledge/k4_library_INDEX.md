# Library — aiops

Each entry is an earlier task in THIS domain whose harness was chosen, stored with its FULL component tree and why it was picked. Browse this index, then open the entries that look relevant to the matter in front of you.

## `harnesses/k4_pilot_pg_check/`
- harness: `harnesses/k4_pilot_pg_check/harness/` — 23 skills; 11,129 always-on chars
- why:     `harnesses/k4_pilot_pg_check/EXPERIENCE.md`
- cue:     when an execution/observability tool returns an output envelope that mixes the measured result with fields describing the measurement run itself (elapsed time, row counts, truncation, verification flags), and the harness then asks the agent to summarize that envelope into a user-facing report, the summary step has no written rule for which fields describe the measured system and which describe the measuring call.
