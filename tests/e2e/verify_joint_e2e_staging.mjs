import assert from 'node:assert/strict'
import { createHash, randomBytes } from 'node:crypto'
import fs from 'node:fs'
import http from 'node:http'
import http2 from 'node:http2'
import path from 'node:path'
import { createRequire } from 'node:module'

const require = createRequire('E:/AIServers/LocalAIOps-WebUI-issue4/web-portal/package.json')
const { chromium } = require('playwright')

const DIST_DIR = 'E:/AIServers/wt-issue4/.staging_ui_dist'
const PROXY_PORT = 4190
const CORE_PORT = 18001
const OC_PORT = 4096
const BASE_URL = `https://127.0.0.1:${PROXY_PORT}`
const EVIDENCE_DIR = path.resolve('docs/research/evidence/issue4_core')
fs.mkdirSync(EVIDENCE_DIR, { recursive: true })

const MIME = {
  '.html': 'text/html; charset=utf-8',
  '.js': 'application/javascript; charset=utf-8',
  '.css': 'text/css; charset=utf-8',
  '.svg': 'image/svg+xml',
  '.png': 'image/png',
  '.json': 'application/json',
}

function wait(ms) {
  return new Promise((r) => setTimeout(r, ms))
}

async function waitForServer(url, timeoutMs = 20000) {
  const start = Date.now()
  while (Date.now() - start < timeoutMs) {
    try {
      const res = await fetch(url)
      if (res.ok || res.status === 404) return
    } catch {
      // retry
    }
    await wait(300)
  }
  throw new Error(`Server did not start at ${url} within ${timeoutMs}ms`)
}

let capturedProxyPayload = null

function startProxy() {
  const tlsOpts = {
    key: fs.readFileSync(path.join(process.env.TEMP || '/tmp', 'e2e_key.pem')),
    cert: fs.readFileSync(path.join(process.env.TEMP || '/tmp', 'e2e_cert.pem')),
    allowHTTP1: true,
  }
  const server = http2.createSecureServer(tlsOpts, (req, res) => {
    const reqUrl = req.url || '/'
    const urlPath = reqUrl.split('?')[0]
    if (urlPath.startsWith('/api/opencode/') || urlPath.startsWith('/api/admin/') || urlPath.startsWith('/api/library/')) {
      const isOc = urlPath.startsWith('/api/opencode/')
      const targetPort = isOc ? OC_PORT : CORE_PORT
      const targetPath = isOc ? (reqUrl.slice('/api/opencode'.length) || '/') : reqUrl
      const fwdHeaders = {}
      for (const [k, v] of Object.entries(req.headers)) {
        if (!k.startsWith(':') && k.toLowerCase() !== 'connection' && k.toLowerCase() !== 'keep-alive') {
          fwdHeaders[k] = v
        }
      }
      if (!fwdHeaders.host && req.headers[':authority']) {
        fwdHeaders.host = req.headers[':authority']
      }
      if (!isOc && process.env.STAGING_ADMIN_TOKEN) {
        fwdHeaders['x-admin-token'] = process.env.STAGING_ADMIN_TOKEN
      }
      if (isOc && req.method === 'POST') {
        console.log('[PROXY_HIT]', req.method, targetPath, 'len=', fwdHeaders['content-length'])
        const chunks = []
        req.on('data', (c) => chunks.push(c))
        req.on('end', () => {
          const raw = Buffer.concat(chunks).toString('utf8')
          console.log('[PROXY_REQ]', req.method, targetPath, 'body=', raw.slice(0, 400))
          if (targetPath.includes('/message') || targetPath.includes('/prompt_async')) {
            try {
              capturedProxyPayload = JSON.parse(raw)
            } catch {}
          }
        })
      }
      const proxyReq = http.request(
        {
          hostname: '127.0.0.1',
          port: targetPort,
          path: targetPath,
          method: req.method,
          headers: fwdHeaders,
        },
        (proxyRes) => {
          if (isOc && req.method === 'POST') {
            console.log('[PROXY]', req.method, targetPath, '->', proxyRes.statusCode)
          }
          const respHeaders = {}
          for (const [k, v] of Object.entries(proxyRes.headers)) {
            if (!['connection', 'keep-alive', 'transfer-encoding', 'upgrade'].includes(k.toLowerCase())) {
              respHeaders[k] = v
            }
          }
          res.writeHead(proxyRes.statusCode || 502, respHeaders)
          proxyRes.pipe(res, { end: true })
        }
      )
      proxyReq.on('error', (err) => {
        res.writeHead(502, { 'Content-Type': 'application/json' })
        res.end(JSON.stringify({ error: 'proxy_error', message: String(err) }))
      })
      req.pipe(proxyReq, { end: true })
      return
    }

    const rel = urlPath === '/' ? 'index.html' : urlPath.replace(/^\/+/, '')
    let filePath = path.resolve(DIST_DIR, rel)
    if (!filePath.startsWith(path.resolve(DIST_DIR)) || !fs.existsSync(filePath) || fs.statSync(filePath).isDirectory()) {
      filePath = path.resolve(DIST_DIR, 'index.html')
    }
    const ext = path.extname(filePath).toLowerCase()
    res.writeHead(200, { 'Content-Type': MIME[ext] || 'application/octet-stream' })
    fs.createReadStream(filePath).pipe(res)
  })
  return new Promise((resolve) => {
    server.listen(PROXY_PORT, '127.0.0.1', () => resolve(server))
  })
}

const proxyServer = await startProxy()
const trace = {
  started_at: new Date().toISOString(),
  steps: {},
}

try {
  await waitForServer(`http://127.0.0.1:${CORE_PORT}/api/version`)
  await waitForServer(`http://127.0.0.1:${OC_PORT}/session`)

  const browser = await chromium.launch({
    headless: true,
    executablePath: 'C:/Program Files/Google/Chrome/Application/chrome.exe',
    args: ['--host-resolver-rules=MAP gc.kis.v2.scr.kaspersky-labs.com 0.0.0.0'],
  })
  const context = await browser.newContext({ viewport: { width: 1440, height: 900 }, ignoreHTTPSErrors: true })
  const page = await context.newPage()
  page.on('pageerror', (err) => console.error('[PAGEERROR]', err.message))
  page.on('requestfailed', (req) => console.error('[REQ_FAIL]', req.method(), req.url(), req.failure()?.errorText))
  page.on('console', (msg) => {
    if (msg.type() === 'error') console.error('[CONSOLE_ERR]', msg.text())
  })

  const canaryToken = `CANARY_${randomBytes(4).toString('hex')}`
  const utf8Text = `AếB😀C ${canaryToken}\nDòng 2 kiểm thử nguyên vẹn byte.`
  const utf8Bytes = Buffer.from(utf8Text, 'utf-8')
  const expectedSha = createHash('sha256').update(utf8Bytes).digest('hex')

  const tempDir = fs.mkdtempSync(path.join(process.env.TEMP || '/tmp', 'i4_e2e_'))
  const canaryFilePath = path.join(tempDir, 'canary_utf8.txt')
  fs.writeFileSync(canaryFilePath, utf8Bytes)

  let uploadResponse = null
  let ocMessagePayload = null
  let ocSessionId = null

  page.on('response', async (resp) => {
    try {
      const u = resp.url()
      if (u.includes('/api/admin/upload') && resp.request().method() === 'POST') {
        uploadResponse = await resp.json()
      }
    } catch {}
  })
  page.on('request', (req) => {
    try {
      const pathname = new URL(req.url()).pathname
      if (pathname.includes('/api/opencode/session/') && (pathname.endsWith('/message') || pathname.endsWith('/prompt_async')) && req.method() === 'POST') {
        ocMessagePayload = JSON.parse(req.postData() || '{}')
        ocSessionId = pathname.slice(pathname.indexOf('/session/') + 9).split('/')[0]
        console.log('[E2E] Captured OpenCode session:', ocSessionId, 'parts:', (ocMessagePayload.parts || []).map((p) => p.type))
      }
    } catch {}
  })

  await page.goto(`${BASE_URL}/chat`, { waitUntil: 'networkidle' })
  await page.waitForTimeout(1000)

  const fileInput = page.locator('input[type="file"]').first()
  await fileInput.setInputFiles(canaryFilePath)
  await page.waitForTimeout(800)

  const outFilename = `e2e_joint_proof_${canaryToken}.md`
  const promptText = `Hãy đọc tệp đính kèm và dùng tool write tạo file \`${outFilename}\` ngay trong workspace hiện tại có nội dung gồm đúng mã canary bạn đọc được từ tệp đính kèm và 1 dòng kết luận tiếng Việt.`
  const textarea = page.locator('textarea').first()
  await textarea.fill(promptText)
  await textarea.press('Enter')

  const startWait = Date.now()
  let syncedList = null
  let permissionClicked = false
  while (Date.now() - startWait < 180000) {
    if (!permissionClicked) {
      const allowBtn = page.getByRole('button', { name: /Cho phép một lần|Allow once/i }).first()
      if (await allowBtn.isVisible().catch(() => false)) {
        await allowBtn.click()
        permissionClicked = true
        console.log('[E2E] Clicked native OpenCode permission: Cho phép một lần')
      }
    }
    if (ocSessionId) {
      const libRes = await fetch(`${BASE_URL}/api/library/files?session_id=${encodeURIComponent(ocSessionId)}`)
      if (libRes.ok) {
        const libJson = await libRes.json()
        const foundArt = (libJson.items || []).find((it) => it.filename === outFilename && it.direction === 'output')
        if (foundArt) {
          syncedList = libJson.items
          break
        }
      }
    }
    await wait(2500)
  }

  assert.ok(uploadResponse && uploadResponse.ok, `Upload response must succeed, got: ${JSON.stringify(uploadResponse)}`)
  const uploadedItem = uploadResponse.items[0]
  assert.equal(uploadedItem.sha256, expectedSha, 'Uploaded SHA-256 must match original bytes')
  trace.steps.upload = {
    id: uploadedItem.id,
    filename: uploadedItem.filename,
    sha256: uploadedItem.sha256,
    opencode_file_part: uploadedItem.opencode_file_part,
  }

  const effectivePayload = (capturedProxyPayload && Array.isArray(capturedProxyPayload.parts)) ? capturedProxyPayload : ocMessagePayload
  assert.ok(ocSessionId, 'OpenCode session ID must be captured')
  assert.ok(effectivePayload, 'OpenCode message payload must be captured')
  const hasFilePart = Array.isArray(effectivePayload.parts) && effectivePayload.parts.some((p) => p.type === 'file')
  assert.ok(hasFilePart, `OpenCode parts[] must contain native FilePartInput, got: ${JSON.stringify(effectivePayload.parts)}`)
  assert.ok(syncedList, `AI-generated artifact ${outFilename} must be auto-synced into File Library for session ${ocSessionId}`)

  const artItem = syncedList.find((it) => it.filename === outFilename)
  assert.equal(artItem.source, 'ai_generated')
  assert.equal(artItem.session_id, ocSessionId)
  assert.ok(artItem.message_id, 'Artifact must have real OpenCode message_id')

  const dlRes = await fetch(`${BASE_URL}/api/library/files/${uploadedItem.id}/download`)
  assert.equal(dlRes.status, 200)
  const dlBuf = Buffer.from(await dlRes.arrayBuffer())
  assert.equal(createHash('sha256').update(dlBuf).digest('hex'), expectedSha)

  const artDlRes = await fetch(`${BASE_URL}/api/library/files/${artItem.id}/download`)
  assert.equal(artDlRes.status, 200)
  const artText = await artDlRes.text()
  assert.ok(artText.includes(canaryToken), `AI-generated artifact must contain canary token ${canaryToken}`)

  const p1 = await (await fetch(`${BASE_URL}/api/library/files/${uploadedItem.id}/preview?offset=0&limit=2`)).json()
  const p2 = await (await fetch(`${BASE_URL}/api/library/files/${uploadedItem.id}/preview?offset=2&limit=500`)).json()
  assert.equal(p1.content + p2.content, utf8Text)

  const reuseRes = await (await fetch(`${BASE_URL}/api/library/reuse`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json', 'X-Admin-Token': process.env.STAGING_ADMIN_TOKEN || '' },
    body: JSON.stringify({ asset_id: uploadedItem.id, session_id: 'ses_joint_reuse_e2e', session_title: 'Reuse E2E' }),
  })).json()
  assert.equal(reuseRes.ok, true)
  const reuseList = await (await fetch(`${BASE_URL}/api/library/files?session_id=ses_joint_reuse_e2e`)).json()
  assert.equal(reuseList.items[0].session_id, 'ses_joint_reuse_e2e')
  assert.equal(reuseList.items[0].source, 'reused')

  await page.screenshot({ path: path.join(EVIDENCE_DIR, 'joint_e2e_desktop.png'), fullPage: false })

  trace.steps.native_chat = {
    oc_session_id: ocSessionId,
    has_native_file_part: hasFilePart,
    permission_approved_in_ui: permissionClicked,
    parts_types: (effectivePayload.parts || []).map((p) => p.type),
  }
  trace.steps.artifact_sync = {
    id: artItem.id,
    filename: artItem.filename,
    session_id: artItem.session_id,
    message_id: artItem.message_id,
    part_id: artItem.part_id,
    source: artItem.source,
    contains_canary: artText.includes(canaryToken),
  }
  trace.steps.integrity_and_reuse = {
    download_sha_match: true,
    utf8_pagination_exact: true,
    reuse_session_id_match: true,
  }
  trace.ok = true

  fs.writeFileSync(path.join(EVIDENCE_DIR, 'joint_e2e_trace.json'), JSON.stringify(trace, null, 2))
  console.log('JOINT_E2E_PASS', JSON.stringify(trace, null, 2))

  await browser.close()
} finally {
  proxyServer.close()
}
