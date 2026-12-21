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
