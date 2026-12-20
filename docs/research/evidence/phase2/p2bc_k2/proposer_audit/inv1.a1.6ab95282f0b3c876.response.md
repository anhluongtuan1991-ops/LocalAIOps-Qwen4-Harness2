<notes>
One defensible divergence in the evidence, hence two linked changes (one new script + one pointer line). Everything else is untouched — rationale at the end.

CHANGE 1 — new `context/harness/scripts/haproxy_stats.py` + one appended line in `context/harness/tool_descriptions/tool_guidance.md`.

Motivating moment (the earliest concrete failure in the base evidence): the HAProxy stats CSV step diverges between the two trajectories.

- base1.md line 67–68: the agent guesses awk column offsets to read `http://127.0.0.1:18404/stats;csv;norefresh` (`print $1","$2" status="$3" check="$18" lbtot="$8"`). The echoed header comes out mangled — `status=qcur check=status lbtot=stot` — i.e. the offsets are wrong, yet the run does not notice.
- base1.md line 87–92: it retries with a second, different set of guessed offsets. The real CSV shows why both were wrong: `status` is column 18, `check_status` is column 37, `stot` is 8, `bin` is 9. So its "status=0" is really qcur, "check=UP" is really the status field, and "lbtot=2272" is really `bin`.
- The corruption propagates into the finished artifact: `context/deliverables/base1/answer.md.txt` line 9 reports `lab_api_back/app1: status=0, check=UP, lbtot=2272` — while the actual row (base2.md line 273, raw CSV) is `status=UP, check_status=L4OK, stot=22`.
- Contrast moment: base2.md line 273+ fetches the raw CSV and resolves every field by header name, and its final report (line 332) correctly gives `check_status=L4OK`, `stot=22`. So the procedure that works exists; it just isn't encoded.

Fix rationale: field resolution is mechanical, so a script is cheaper and more reliable than always-on prose telling the model to remember a 121-column layout that shifts between HAProxy versions (offsets are exactly what both base1 attempts got wrong). `haproxy_stats.py` reads stdin or an optional file arg, validates that the header begins `# pxname,svname` (the rule already recorded in LongTermMEMORY.md), builds a name→column index, prints `# header_fields=N rows=M` plus one `pxname=..|svname=..|status=..|check_status=..|qcur=..|scur=..|act=..|stot=..|hrsp_2xx=..|hrsp_3xx=..|hrsp_4xx=..|hrsp_5xx=..|lastchg=..|last_chk=..` line per row. On bad input it fails loudly instead of emitting mislabeled numbers: exit 2 with bounded guidance when no valid header is found (likely an HTML error page or a shell-split URL — single-quote the URL once per LongTermMEMORY.md, then stop), exit 1 when there are no data rows, exit 2 for argument/IO errors. Tested against the real CSV from base2.md line 273 (exit 0, correct name-based values), an HTML page (exit 2 + guidance), header-only input (exit 1), bad args, missing file, and stdin-vs-file equivalence. The one appended line in tool_guidance.md is the pointer so the always-on text names the shipped script and forbids hand-counting offsets — that satisfies the rule that every script named in always-on text must ship alongside it.

WHY THE REST STAYS (no other change is supported by the evidence):

- No plugin: both trajectories completed and wrote readable `answer.md` (deliverables INDEX.md confirms readability through the assessment reader); no ignored invariant, no runaway.
- No subagent: no large-input/small-answer investigation pattern appears in either run.
- No skill: neither run stumbled on a procedure it had to learn mid-flight (both completed end-to-end); a skill would also require a trigger line in always-on text, and the only procedure failure here (CSV field parsing) is more cheaply fixed by the script above.
- systemprompt.md, guardrails.md, LongTermMEMORY.md unchanged: their existing rules (single-quote the stats URL, validate the `# pxname,svname` header, endpoint_exec protocols) were used correctly by both runs; the new guidance line references LongTermMEMORY rather than duplicating it.
- No subject-domain facts added: domain content belongs to the parallel candidate; only the procedural anchor ("parse the stats CSV with the shipped parser, never count offsets by hand") was added.

Kept: everything else in the checkpoint, including the README stubs in scripts/, plugin/, sub_agents/, skills/ (the scripts README remains the directory's stub).
</notes>