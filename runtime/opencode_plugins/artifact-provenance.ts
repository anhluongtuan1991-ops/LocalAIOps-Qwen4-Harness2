import { createHash } from "crypto"
import { StringDecoder } from "string_decoder"
import {
  closeSync,
  existsSync,
  fstatSync,
  mkdirSync,
  openSync,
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

function hashFileStream(fp: string): string {
  const fd = openSync(fp, "r")
  try {
    const h = createHash("sha256")
    const buf = Buffer.allocUnsafe(1024 * 1024)
    let pos = 0
    while (true) {
      const n = readSync(fd, buf, 0, buf.length, pos)
      if (n <= 0) break
      h.update(buf.subarray(0, n))
      pos += n
    }
    return h.digest("hex")
  } finally {
    closeSync(fd)
  }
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
      const needsWrite = !existsSync(finalPath) || hashFileStream(finalPath) !== sha256
      if (needsWrite) {
        renameSync(tmpPath, finalPath)
        tmpPath = null
        if (hashFileStream(finalPath) !== sha256) {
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

function parseReadOutput(outStr: string): {
  ranges: Array<{ start_line: number; end_line: number; total_lines: number | null; truncated: boolean }>
  lines: string[]
  lineTruncated: boolean
} {
  const rawLines = outStr.split(/\r?\n/)
  const nums: number[] = []
  const contentLines: string[] = []
  let totalLines: number | null = null
  let truncated = false
  let lineTruncated = false
  for (const ln of rawLines) {
    const m = /^(\d+):(?:\s(.*))?$/.exec(ln)
    if (m) {
      const body = m[2] ?? ""
      nums.push(Number(m[1]))
      contentLines.push(body)
      if (body.length > 2000 && body.slice(2000) === "... (line truncated to 2000 chars)") {
        truncated = true
        lineTruncated = true
      }
    }
    const mEof = /^\(End of file - total (\d+) lines\)$/.exec(ln.trim())
    if (mEof) totalLines = Number(mEof[1])
    const mMore = /^\(Showing lines \d+-\d+ of (\d+)\./.exec(ln.trim())
    if (mMore) {
      totalLines = Number(mMore[1])
      truncated = true
    }
    if (/^\(Output capped at /.test(ln.trim())) truncated = true
  }
  const ranges = nums.length
    ? [{ start_line: nums[0], end_line: nums[nums.length - 1], total_lines: totalLines, truncated }]
    : []
  return { ranges, lines: contentLines, lineTruncated }
}

export const ArtifactProvenancePlugin = async (ctx: any = {}) => {
  const snapDir = process.env.AIOPS_READ_SNAPSHOT_DIR || "/data/aiops-qwen4/auto_learning/read_snapshots"
  const execSnapDir = process.env.AIOPS_EXEC_SNAPSHOT_DIR || "/data/aiops-qwen4/auto_learning/exec_snapshots"
  const casDir = process.env.AIOPS_CAS_DIR || "/data/aiops-qwen4/auto_learning/cas_blobs"
  const workspaceDir = String(ctx?.directory || ctx?.worktree || process.cwd() || "/data/aiops-qwen4/workspace/portal_live").replace(/\/+$/, "")
  const preReads = new Map<string, PreReadState>()
  const preExecs = new Map<string, { command: string; files: Record<string, PreReadState> }>()

  const findScratchPyTargets = (cmd: string): string[] => {
    const out = new Set<string>()
    const rx = /((?:\/[^\s"'`]+)?scratch\/[^\s"'`;|&]+\.py)\b/g
    let m: RegExpExecArray | null
    while ((m = rx.exec(cmd)) !== null) {
      const p = m[1].startsWith("/") ? m[1] : `${workspaceDir}/${m[1]}`
      if (existsSync(p)) out.add(p)
    }
    return Array.from(out)
  }

  return {
    "tool.execute.before": async (input: any, output: any) => {
      try {
        if (!input) return
        const key = `${String(input.sessionID || "")}_${String(input.callID || "")}`
        if (input.tool === "bash" || input.tool === "exec-rw" || input.tool === "exec-ro") {
          const cmd = String(output?.args?.command || input?.args?.command || "")
          const targets = findScratchPyTargets(cmd)
          if (targets.length > 0) {
            const files: Record<string, PreReadState> = {}
            for (const fp of targets) {
              files[fp] = { ...streamHashAndCas(fp, casDir), filePath: fp, args: { offset: null, limit: null } }
            }
            preExecs.set(key, { command: cmd, files })
          }
          return
        }
        if (input.tool !== "read") return
        const fp = output?.args?.filePath || input?.args?.filePath
        if (!fp || typeof fp !== "string") return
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
        if (!input) return
        const sid = String(input.sessionID || "")
        const cid = String(input.callID || "")
        const key = `${sid}_${cid}`
        if (input.tool === "bash" || input.tool === "exec-rw" || input.tool === "exec-ro") {
          const preEx = preExecs.get(key)
          preExecs.delete(key)
          if (!preEx) return
          const outStr = typeof output?.output === "string" ? output.output : ""
          const artifacts = Object.entries(preEx.files).map(([fp, pre]) => {
            const post = streamHashAndCas(fp, casDir)
            const verified = Boolean(pre.consistent && post.consistent && pre.sha256 === post.sha256)
            return {
              filePath: fp,
              pre_sha256: pre.sha256,
              post_sha256: post.sha256,
              hash_method: "pre_post_stat_cas",
              execution_bytes_inferred_unchanged: verified,
              executed_artifact_sha256: verified ? pre.sha256 : null,
              cas_blob_path: verified ? pre.casBlobPath : null,
            }
          })
          mkdirSync(execSnapDir, { recursive: true })
          const execRec = {
            session_id: sid,
            call_id: cid,
            message_id: input.messageID || null,
            part_id: input.partID || null,
            command: preEx.command,
            exit_code: typeof output?.metadata?.exit === "number" ? output.metadata.exit : null,
            tool_output_sha256: createHash("sha256").update(outStr, "utf-8").digest("hex"),
            artifacts,
            executed_at: new Date().toISOString(),
          }
          const ep = join(execSnapDir, `${sid}_${cid}.json`)
          const etmp = `${ep}.tmp.${process.pid}`
          writeFileSync(etmp, JSON.stringify(execRec), "utf-8")
          renameSync(etmp, ep)
          return
        }
        if (input.tool !== "read") return
        const pre = preReads.get(key)
        preReads.delete(key)

        const fp = input?.args?.filePath || output?.metadata?.filePath || pre?.filePath
        if (!fp || typeof fp !== "string") return
        const post = streamHashAndCas(fp, casDir)

        const outStr = typeof output?.output === "string" ? output.output : ""
        const parsed = parseReadOutput(outStr)

        // D01/D02: Pre/post must match AND output lines must match CAS blob lines (catches A->B->A)
        let revisionVerified = Boolean(
          pre &&
            pre.consistent &&
            post.consistent &&
            pre.sha256 === post.sha256 &&
            pre.ino === post.ino &&
            pre.size === post.size &&
            pre.mtimeMs === post.mtimeMs &&
            pre.casBlobPath &&
            parsed.ranges.length > 0,
        )

        let sawCR = false
        let endsWithNL = false
        if (revisionVerified && pre?.casBlobPath) {
          // Verify parsed lines match CAS blob lines at start_line..end_line
          const r0 = parsed.ranges[0]
          const fdCas = openSync(pre.casBlobPath, "r")
          try {
            const casChunks: string[] = []
            const b = Buffer.allocUnsafe(64 * 1024)
            let p = 0
            let lastByte = -1
            // Stream-scan lines in CAS up to end_line
            const decoder = new StringDecoder("utf8")
            let curLine = 1
            let carry = ""
            while (curLine <= r0.end_line) {
              const n = readSync(fdCas, b, 0, b.length, p)
              if (n <= 0) break
              lastByte = b[n - 1]
              p += n
              carry += decoder.write(b.subarray(0, n))
              const parts = carry.split("\n")
              carry = parts.pop() ?? ""
              for (const rawLn of parts) {
                if (rawLn.endsWith("\r")) sawCR = true
                const ln = rawLn.endsWith("\r") ? rawLn.slice(0, -1) : rawLn
                if (curLine >= r0.start_line && curLine <= r0.end_line) casChunks.push(ln)
                curLine++
                if (curLine > r0.end_line) break
              }
            }
            endsWithNL = lastByte === 0x0a
            const tail = decoder.end()
            if (tail) carry += tail
            if (curLine <= r0.end_line && carry && curLine >= r0.start_line) {
              if (carry.endsWith("\r")) sawCR = true
              casChunks.push(carry.endsWith("\r") ? carry.slice(0, -1) : carry)
            }
            if (casChunks.length !== parsed.lines.length) {
              revisionVerified = false
            } else {
              for (let i = 0; i < casChunks.length; i++) {
                const casLn = casChunks[i]
                const outLn = parsed.lines[i]
                const exactOk = casLn === outLn
                const lineTruncOk =
                  casLn.length > 2000 &&
                  outLn === casLn.slice(0, 2000) + "... (line truncated to 2000 chars)"
                if (!exactOk && !lineTruncOk) {
                  revisionVerified = false
                  break
                }
              }
            }
          } finally {
            closeSync(fdCas)
          }
        }

        const toolOutSha = createHash("sha256").update(outStr, "utf-8").digest("hex")
        const artId = createHash("sha256").update(fp, "utf-8").digest("hex").slice(0, 16)
        const verifiedSha = revisionVerified && pre ? pre.sha256 : "UNKNOWN"
        const isFullFileVerified = Boolean(
          revisionVerified &&
            pre &&
            !sawCR &&
            !parsed.lineTruncated &&
            parsed.ranges.length === 1 &&
            !parsed.ranges[0].truncated &&
            parsed.ranges[0].start_line === 1 &&
            parsed.ranges[0].end_line === parsed.ranges[0].total_lines,
        )
        let consumedBytesSha256: string | null = null
        if (isFullFileVerified && pre) {
          const consumedText = parsed.lines.join("\n") + (endsWithNL && parsed.lines.length > 0 ? "\n" : "")
          const consumedCandidateSha = createHash("sha256").update(consumedText, "utf-8").digest("hex")
          if (consumedCandidateSha === pre.sha256) {
            consumedBytesSha256 = consumedCandidateSha
          }
        }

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
          read_ranges: parsed.ranges,
          original_artifact_sha256: verifiedSha,
          read_time_artifact_sha256: verifiedSha,
          consumed_bytes_sha256: consumedBytesSha256,
          consumed_content_verified: consumedBytesSha256 !== null,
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
