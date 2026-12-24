import { createHash } from "crypto"
import { readFileSync, mkdirSync, writeFileSync, fstatSync, openSync, closeSync } from "fs"
import { join } from "path"

export const ArtifactProvenancePlugin = async () => {
  const snapDir = process.env.AIOPS_READ_SNAPSHOT_DIR || "/data/aiops-qwen4/auto_learning/read_snapshots"
  return {
    "tool.execute.after": async (input: any, output: any) => {
      let fd: number | null = null
      try {
        if (!input || input.tool !== "read") return
        const fp = input?.args?.filePath || output?.metadata?.filePath
        if (!fp || typeof fp !== "string") return
        fd = openSync(fp, "r")
        const stBefore = fstatSync(fd)
        if (!stBefore.isFile() || stBefore.size > 64 * 1024 * 1024) return
        const raw = readFileSync(fd)
        const stAfter = fstatSync(fd)
        const consistent =
          stBefore.ino === stAfter.ino &&
          stBefore.size === stAfter.size &&
          stBefore.mtimeMs === stAfter.mtimeMs
        if (!consistent) return
        const sha = createHash("sha256").update(raw).digest("hex")
        const outStr = typeof output?.output === "string" ? output.output : ""
        const toolOutSha = createHash("sha256").update(outStr, "utf-8").digest("hex")
        const artId = createHash("sha256").update(fp, "utf-8").digest("hex").slice(0, 16)
        mkdirSync(snapDir, { recursive: true })
        const sid = String(input.sessionID || "unknown")
        const cid = String(input.callID || "unknown")
        const rec = {
          artifact_id: artId,
          artifact_revision: `${stBefore.ino}:${Math.trunc(stBefore.mtimeMs)}:${stBefore.size}:${sha.slice(0, 16)}`,
          session_id: sid,
          message_id: input.messageID || null,
          part_id: input.partID || null,
          call_id: cid,
          filePath: fp,
          read_args: { offset: input?.args?.offset ?? null, limit: input?.args?.limit ?? null },
          original_artifact_sha256: sha,
          read_time_artifact_sha256: sha,
          tool_output_sha256: toolOutSha,
          artifact_size: stBefore.size,
          encoding: "utf-8",
          read_timestamp: new Date().toISOString(),
        }
        writeFileSync(join(snapDir, `${sid}_${cid}.json`), JSON.stringify(rec), "utf-8")
      } catch {
        // Non-blocking provenance capture
      } finally {
        if (fd !== null) {
          try {
            closeSync(fd)
          } catch {}
        }
      }
    },
  }
}
