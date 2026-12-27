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
    "Execute a verified read-only inspection command (no shell chaining, redirection, or mutations) on an enabled SSH endpoint from inventory.",
  args: {
    endpoint_id: tool.schema.string().describe("SSH endpoint id from inventory (e.g. ep_42d07b7a)"),
    command: tool.schema.string().describe("Single read-only shell command or safe read-only pipe (e.g. 'df -h', 'ss -tulpn', 'systemctl status nginx')"),
    description: tool.schema.string().optional().describe("Short purpose of this read-only SSH check"),
  },
  async execute(args) {
    const res = await runInventoryCli(["exec-ssh-ro", args.endpoint_id, args.command]);
    if (res.code !== 0 && !res.stdout) {
      return JSON.stringify({ ok: false, error: res.stderr || `exit_${res.code}` });
    }
    return res.stdout || res.stderr;
  },
});
