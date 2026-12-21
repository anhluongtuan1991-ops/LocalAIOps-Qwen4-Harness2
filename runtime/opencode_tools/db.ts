import { tool } from "@opencode-ai/plugin";

const APP_ROOT = process.env.AIOPS_APP_ROOT || "/data/aiops-qwen4/app";
const PYTHON_BIN = process.env.AIOPS_PYTHON_BIN || "/usr/bin/python3";

async function runInventoryCli(cliArgs: string[]): Promise<{ code: number; stdout: string; stderr: string }> {
  const proc = Bun.spawn([PYTHON_BIN, "-m", "runtime.inventory", ...cliArgs], {
    cwd: APP_ROOT,
    stdout: "pipe",
    stderr: "pipe",
  });
  const [stdout, stderr, code] = await Promise.all([
    new Response(proc.stdout).text(),
    new Response(proc.stderr).text(),
    proc.exited,
  ]);
  return { code, stdout: stdout.trim(), stderr: stderr.trim() };
}

export const read = tool({
  description:
    "Execute a single read-only SQL query (SELECT/CTE/DMV) on an enabled SQL Server or PostgreSQL endpoint via AST validation. Writes/DDL/batches are blocked.",
  args: {
    endpoint_id: tool.schema.string().describe("SQL endpoint id from inventory (e.g. ep_e0b258d8)"),
    sql: tool.schema.string().describe("Single read-only SELECT/CTE/DMV SQL query"),
    description: tool.schema.string().optional().describe("Short purpose of this read query"),
  },
  async execute(args) {
    const res = await runInventoryCli(["exec-ro", args.endpoint_id, args.sql]);
    if (res.code !== 0 && !res.stdout) {
      return JSON.stringify({ ok: false, error: res.stderr || `exit_${res.code}` });
    }
    return res.stdout || res.stderr;
  },
});

export const write = tool({
  description:
    "Execute a SQL write, DDL, or unverified SQL statement on an enabled SQL endpoint. Always requires Owner approval before execution.",
  args: {
    endpoint_id: tool.schema.string().describe("SQL endpoint id from inventory"),
    sql: tool.schema.string().describe("SQL statement requiring Owner approval"),
    reason: tool.schema.string().describe("Clear reason and expected impact for Owner approval"),
  },
  async execute(args, ctx) {
    const insp = await runInventoryCli(["inspect-sql", args.endpoint_id, args.sql]);
    let meta: Record<string, any> = {
      endpoint_name: "unknown",
      database: "unknown",
      protocol: "unknown",
      operation_category: "UNSAFE_OR_UNKNOWN",
      reason: args.reason || "SQL write/unverified operation",
      risk: "May modify data or schema on target database.",
    };
    try {
      const parsed = JSON.parse(insp.stdout || "{}");
      if (parsed && typeof parsed === "object") {
        meta = { ...meta, ...parsed };
      }
    } catch {
      // keep safe unknown defaults
    }

    const targetLabel = `${meta.endpoint_name} (${args.endpoint_id}) / db=${meta.database}`;
    const reasonText = `${meta.operation_category} — ${args.reason || meta.reason} | Rủi ro: ${meta.risk}`;

    await ctx.ask({
      permission: "db_write",
      patterns: [`${args.endpoint_id}:${meta.database}:${args.sql}`],
      always: [],
      metadata: {
        target: targetLabel,
        endpoint_id: args.endpoint_id,
        endpoint_name: String(meta.endpoint_name || "unknown"),
        database: String(meta.database || "unknown"),
        protocol: String(meta.protocol || "unknown"),
        operation_category: String(meta.operation_category || "UNSAFE_OR_UNKNOWN"),
        reason: reasonText,
        risk: String(meta.risk || "May modify database state"),
        sql_preview: args.sql.slice(0, 400),
      },
    });

    const execRes = await runInventoryCli(["exec-rw", args.endpoint_id, args.sql]);
    if (execRes.code !== 0 && !execRes.stdout) {
      return JSON.stringify({ ok: false, error: execRes.stderr || `exit_${execRes.code}` });
    }
    return execRes.stdout || execRes.stderr;
  },
});
