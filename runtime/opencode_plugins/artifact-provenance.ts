import { createHash } from "crypto"
import {
  closeSync,
  existsSync,
  fstatSync,
  mkdirSync,
  openSync,
  readFileSync,
  readSync,
  renameSync,
  unlinkSync,
  writeFileSync,
} from "fs"
import { join } from "path"

type PreReadState = {
  sha256: string
  ino: number
  size: number
  mtimeMs: number
  consistent: boolean
  casBlobPath: string | null
  filePath: string
  args: { offset: number | null; limit: number | null }
}

function streamHashAndCas(
  fp: string,
  casDir: string,
): { sha256: string; ino: number; size: number; mtimeMs: number; consistent: boolean; casBlobPath: string | null } {
  const fd = openSync(fp, "r")
  let tmpPath: string | null = null
  try {
    const stBefore = fstatSync(fd)
    if (!stBefore.isFile()) {
      throw new Error("not_a_regular_file")
    }
    const h = createHash("sha256")
    const buf = Buffer.allocUnsafe(1024 * 1024)
    const tmpDir = join(casDir, "_tmp")
    mkdirSync(tmpDir, { recursive: true })
    tmpPath = join(tmpDir, `${process.pid}_${Date.now()}_${Math.random().toString(36).slice(2)}.tmp`)
    const outFd = openSync(tmpPath, "w")
    try {
      let pos = 0
      while (true) {
        const n = readSync(fd, buf, 0, buf.length, pos)
        if (n <= 0) break
        const slice = buf.subarray(0, n)
        h.update(slice)
        writeFileSync(outFd, slice)
        pos += n
      }
    } finally {
      closeSync(outFd)
    }
    const stAfter = fstatSync(fd)
    const consistent =
      stBefore.ino === stAfter.ino && stBefore.size === stAfter.size && stBefore.mtimeMs === stAfter.mtimeMs
    const sha256 = h.digest("hex")
    let casBlobPath: string | null = null
    if (consistent) {
      const subDir = join(casDir, sha256.slice(0, 2))
      mkdirSync(subDir, { recursive: true })
      const finalPath = join(subDir, `${sha256}.blob`)
      if (!existsSync(finalPath)) {
        renameSync(tmpPath, finalPath)
        tmpPath = null
        // Post-write SHA-256 verification
        const vHash = createHash("sha256").update(readFileSync(finalPath)).digest("hex")
        if (vHash !== sha256) {
          try {
            unlinkSync(finalPath)
          } catch {}
          throw new Error("cas_post_write_hash_mismatch")
        }
      }
      casBlobPath = finalPath
    }
    return {
      sha256,
      ino: stBefore.ino,
      size: stBefore.size,
      mtimeMs: stBefore.mtimeMs,
      consistent,
      casBlobPath,
    }
  } finally {
    closeSync(fd)
    if (tmpPath && existsSync(tmpPath)) {
      try {
        unlinkSync(tmpPath)
      } catch {}
    }
  }
}

function parseReadRanges(outStr: string): Array<{ start_line: number; end_line: number; total_lines: number | null; truncated: boolean }> {
  const lines = outStr.split(/\r?\n/)
  const nums: number[] = []
  let totalLines: number | null = null
  let truncated = false
  for (const ln of lines) {
    const m = /^(\d+):\s/.exec(ln)
    if (m) nums.push(Number(m[1]))
    const mEof = /^\(End of file - total (\d+) lines\)$/.exec(ln.trim())
    if (mEof) totalLines = Number(mEof[1])
    const mMore = /^\(Showing lines \d+-\d+ of (\d+)\./.exec(ln.trim())
    if (mMore) {
      totalLines = Number(mMore[1])
      truncated = true
    }
    if (/^\(Output capped at /.test(ln.trim())) truncated = true
  }
  if (!nums.length) return []
  return [{ start_line: nums[0], end_line: nums[nums.length - 1], total_lines: totalLines, truncated }]
}

export const ArtifactProvenancePlugin = async () => {
  const snapDir = process.env.AIOPS_READ_SNAPSHOT_DIR || "/data/aiops-qwen4/auto_learning/read_snapshots"
  const casDir = process.env.AIOPS_CAS_DIR || "/data/aiops-qwen4/auto_learning/cas_blobs"
  const preReads = new Map<string, PreReadState>()

  return {
    "tool.execute.before": async (input: any, output: any) => {
      try {
        if (!input || input.tool !== "read") return
        const fp = output?.args?.filePath || input?.args?.filePath
        if (!fp || typeof fp !== "string") return
        const key = `${String(input.sessionID || "")}_${String(input.callID || "")}`
        const res = streamHashAndCas(fp, casDir)
        preReads.set(key, {
          ...res,
          filePath: fp,
          args: { offset: output?.args?.offset ?? null, limit: output?.args?.limit ?? null },
        })
      } catch {
        // Non-blocking
      }
    },
    "tool.execute.after": async (input: any, output: any) => {
      try {
        if (!input || input.tool !== "read") return
        const sid = String(input.sessionID || "")
        const cid = String(input.callID || "")
        const key = `${sid}_${cid}`
        const pre = preReads.get(key)
        preReads.delete(key)

        const fp = input?.args?.filePath || output?.metadata?.filePath || pre?.filePath
        if (!fp || typeof fp !== "string") return
        const post = streamHashAndCas(fp, casDir)

        // Race-condition check: pre-read AND post-read must match identically!
        const revisionVerified = Boolean(
          pre &&
            pre.consistent &&
            post.consistent &&
            pre.sha256 === post.sha256 &&
            pre.ino === post.ino &&
            pre.size === post.size &&
            pre.mtimeMs === post.mtimeMs,
        )

        const outStr = typeof output?.output === "string" ? output.output : ""
        const toolOutSha = createHash("sha256").update(outStr, "utf-8").digest("hex")
        const artId = createHash("sha256").update(fp, "utf-8").digest("hex").slice(0, 16)
        const verifiedSha = revisionVerified && pre ? pre.sha256 : "UNKNOWN"
        const readRanges = parseReadRanges(outStr)

        mkdirSync(snapDir, { recursive: true })
        const rec = {
          artifact_id: artId,
          artifact_revision: revisionVerified && pre ? `${pre.ino}:${Math.trunc(pre.mtimeMs)}:${pre.size}:${pre.sha256.slice(0, 16)}` : "UNKNOWN",
          session_id: sid,
          message_id: input.messageID || null,
          part_id: input.partID || null,
          call_id: cid,
          filePath: fp,
          read_args: pre?.args ?? { offset: input?.args?.offset ?? null, limit: input?.args?.limit ?? null },
          read_ranges: readRanges,
          original_artifact_sha256: verifiedSha,
          read_time_artifact_sha256: verifiedSha,
          pre_sha256: pre?.sha256 ?? "UNKNOWN",
          post_sha256: post.sha256,
          revision_verified: revisionVerified,
          cas_blob_path: revisionVerified ? pre?.casBlobPath ?? null : null,
          tool_output_sha256: toolOutSha,
          artifact_size: revisionVerified && pre ? pre.size : null,
          encoding: "utf-8",
          read_timestamp: new Date().toISOString(),
        }
        writeFileSync(join(snapDir, `${sid}_${cid}.json`), JSON.stringify(rec), "utf-8")
      } catch {
        // Non-blocking provenance capture
      }
    },
  }
}
