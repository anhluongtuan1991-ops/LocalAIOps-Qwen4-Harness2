import assert from 'node:assert/strict'
import { spawn } from 'node:child_process'
import fs from 'node:fs'
import path from 'node:path'
import { chromium } from 'playwright'

const PORT = 4185
const BASE_URL = `http://127.0.0.1:${PORT}`
const SCREENSHOT_DIR = path.resolve('evidence/screenshots/issue4')
fs.mkdirSync(SCREENSHOT_DIR, { recursive: true })

function wait(ms) {
  return new Promise((r) => setTimeout(r, ms))
}

async function waitForServer(url, timeoutMs = 15000) {
  const start = Date.now()
  while (Date.now() - start < timeoutMs) {
    try {
      const res = await fetch(url)
      if (res.ok) return
    } catch {
      // retry
    }
    await wait(300)
  }
  throw new Error(`Preview server did not start within ${timeoutMs}ms`)
}

// Build a live-mode bundle into dist-live-test? Or run vite dev with VITE_OPENCODE_MOCK=false!
// Running vite dev on a separate port with VITE_OPENCODE_MOCK=false & VITE_ENABLE_LIVE_UPLOAD=true
// tests the exact live code paths without touching dist/ or Portal Live!
const server = spawn(
  'pnpm.cmd',
  ['exec', 'vite', '--port', String(PORT), '--host', '127.0.0.1', '--strictPort'],
  {
    stdio: 'pipe',
    shell: true,
    env: {
      ...process.env,
      VITE_OPENCODE_MOCK: 'false',
      VITE_ENABLE_LIVE_UPLOAD: 'true',
      VITE_OPENCODE_DIRECTORY: '/data/aiops-qwen4/workspace/portal_live',
    },
  }
)

const FULL_PLAN_A = `<?xml version="1.0" encoding="utf-8"?>
<ShowPlanXML xmlns="http://schemas.microsoft.com/sqlserver/2004/07/showplan" Version="1.564">
  <BatchSequence><Batch><Statements>
    <StmtSimple StatementText="SELECT * FROM dbo.Orders" StatementSubTreeCost="12.5" StatementEstRows="100">
      <QueryPlan>
        <RelOp NodeId="0" PhysicalOp="Clustered Index Scan" LogicalOp="Clustered Index Scan" EstimateRows="100" EstimatedTotalSubtreeCost="12.5">
          <IndexScan><Object Schema="[dbo]" Table="[Orders]" Index="[PK_Orders]" /></IndexScan>
        </RelOp>
      </QueryPlan>
    </StmtSimple>
  </Statements></Batch></BatchSequence>
</ShowPlanXML>`

const FULL_PLAN_B = `<?xml version="1.0" encoding="utf-8"?>
<ShowPlanXML xmlns="http://schemas.microsoft.com/sqlserver/2004/07/showplan" Version="1.564">
  <BatchSequence><Batch><Statements>
    <StmtSimple StatementText="SELECT OrderId FROM dbo.Orders WHERE Id = @Id" StatementSubTreeCost="0.02" StatementEstRows="1">
      <QueryPlan>
        <RelOp NodeId="0" PhysicalOp="Index Seek" LogicalOp="Index Seek" EstimateRows="1" EstimatedTotalSubtreeCost="0.02">
          <IndexScan><Object Schema="[dbo]" Table="[Orders]" Index="[IX_Orders_Id]" /></IndexScan>
        </RelOp>
      </QueryPlan>
    </StmtSimple>
  </Statements></Batch></BatchSequence>
</ShowPlanXML>`

const pageErrors = []
const results = []

try {
  await waitForServer(BASE_URL, 35000)
  const browser = await chromium.launch({ headless: true, channel: 'msedge' })
  const context = await browser.newContext({ viewport: { width: 1440, height: 900 } })
  const page = await context.newPage()
  await page.addInitScript(() => {
    const origFetch = window.fetch.bind(window)
    window.__capturedPrompts = []
    window.fetch = async (input, init) => {
      try {
        const url = typeof input === 'string' ? input : input?.url || ''
        if (url.includes('/prompt_async') || (url.includes('/message') && (init?.method === 'POST' || (input instanceof Request && input.method === 'POST')))) {
          let bodyText = ''
          if (typeof init?.body === 'string') {
            bodyText = init.body
          } else if (input instanceof Request) {
            bodyText = await input.clone().text()
          }
          window.__capturedPrompts.push({ url, body: bodyText ? JSON.parse(bodyText) : null })
        }
      } catch {}
      return origFetch(input, init)
    }
  })
  page.on('pageerror', (e) => pageErrors.push(e.message))

  let uploadCalled = false
  let promptPartsSeen = null
  const postUrls = []

  // Intercept API calls on local vite dev server to verify exact C0 contract & I4-02/I4-05 UI behavior
  await page.route('**/api/**', async (route) => {
    const url = route.request().url()
    if (route.request().method() === 'POST') {
      postUrls.push(url)
    }
    if (url.includes('/api/admin/status')) {
      return route.fulfill({
        status: 200,
        contentType: 'application/json',
        body: JSON.stringify({
          mode: 'chat_live_exclusive',
          chat_live_exclusive: true,
          parallel: 1,
          opencode_serve_up: true,
          strata_up: true,
          owner_ingress_verified: true,
          lock_state: 'idle',
          status: 'idle',
        }),
      })
    }
    if (url.includes('/api/admin/inventory')) {
      return route.fulfill({
        status: 200,
        contentType: 'application/json',
        body: JSON.stringify({ groups: [], systems: [] }),
      })
    }
    if (url.includes('/api/library/files/file_plan_a/preview')) {
      return route.fulfill({
        status: 200,
        contentType: 'application/json',
        body: JSON.stringify({
          ok: true,
          id: 'file_plan_a',
          preview_kind: 'text',
          is_derivative: false,
          content: FULL_PLAN_A.slice(0, 140), // truncated!
          offset: 0,
          limit: 65536,
          total_bytes: 120000,
          has_more: true,
          sha256: 'aaaa1111',
        }),
      })
    }
    if (url.includes('/api/library/files/file_plan_a/download')) {
      return route.fulfill({
        status: 200,
        contentType: 'application/xml',
        body: FULL_PLAN_A,
      })
    }
    if (url.includes('/api/library/files/file_plan_b/download')) {
      return route.fulfill({
        status: 200,
        contentType: 'application/xml',
        body: FULL_PLAN_B,
      })
    }
    if (url.includes('/api/library/files')) {
      return route.fulfill({
        status: 200,
        contentType: 'application/json',
        body: JSON.stringify({
          ok: true,
          contract_version: '1.0.0',
          core_contract_ready: true,
          is_mock: false,
          items: [
            {
              id: 'file_plan_a',
              session_id: 'ses_live_01',
              session_title: 'Live Test',
              filename: 'plan_one.sqlplan',
              mime_type: 'application/xml',
              extension: '.sqlplan',
              size_bytes: 120000,
              sha256: 'aaaa1111',
              direction: 'input',
              source: 'owner_upload',
              status: 'ready',
              created_at: '2026-12-23T03:00:00Z',
              preview_kind: 'text',
              download_url: '/api/library/files/file_plan_a/download',
              preview_url: '/api/library/files/file_plan_a/preview',
            },
            {
              id: 'file_plan_b',
              session_id: 'ses_live_01',
              session_title: 'Live Test',
              filename: 'plan_two.sqlplan',
              mime_type: 'application/xml',
              extension: '.sqlplan',
              size_bytes: FULL_PLAN_B.length,
              sha256: 'bbbb2222',
              direction: 'output',
              source: 'ai_generated',
              status: 'ready',
              created_at: '2026-12-23T03:05:00Z',
              preview_kind: 'text',
              download_url: '/api/library/files/file_plan_b/download',
              preview_url: '/api/library/files/file_plan_b/preview',
            },
          ],
        }),
      })
    }
    if (url.includes('/api/admin/upload')) {
      uploadCalled = true
      return route.fulfill({
        status: 200,
        contentType: 'application/json',
        body: JSON.stringify({
          ok: true,
          contract_version: '1.0.0',
          items: [
            {
              id: 'file_uploaded_live',
              filename: 'canary.sql',
              mime_type: 'text/plain',
              extension: '.sql',
              size_bytes: 16,
              sha256: 'cccc3333',
              workspace_path: '.attachments/file_uploaded_live_canary.sql',
              download_url: '/api/library/files/file_uploaded_live/download',
              opencode_file_part: {
                type: 'file',
                mime: 'text/plain',
                filename: 'canary.sql',
                url: 'file:///data/aiops-qwen4/workspace/portal_live/.attachments/file_uploaded_live_canary.sql',
              },
            },
          ],
          errors: [],
        }),
      })
    }
    if (url.includes('/api/opencode/path')) {
      return route.fulfill({
        status: 200,
        contentType: 'application/json',
        body: JSON.stringify({
          directory: '/data/aiops-qwen4/workspace/portal_live',
        }),
      })
    }
    if (url.includes('/api/opencode/session') && route.request().method() === 'GET') {
      if (url.endsWith('/session') || url.includes('/session?')) {
        return route.fulfill({
          status: 200,
          contentType: 'application/json',
          body: JSON.stringify([
            {
              id: 'ses_live_01',
              title: 'Live Test',
              directory: '/data/aiops-qwen4/workspace/portal_live',
              time: { created: 1734922800000, updated: 1734922800000 },
            },
          ]),
        })
      }
      if (url.includes('/message')) {
        return route.fulfill({
          status: 200,
          contentType: 'application/json',
          body: JSON.stringify([]),
        })
      }
      return route.fulfill({
        status: 200,
        contentType: 'application/json',
        body: JSON.stringify({}),
      })
    }
    if (
      route.request().method() === 'POST' &&
      (url.endsWith('/session') || url.includes('/session?'))
    ) {
      return route.fulfill({
        status: 200,
        contentType: 'application/json',
        body: JSON.stringify({
          id: 'ses_live_01',
          title: 'Live Test',
          directory: '/data/aiops-qwen4/workspace/portal_live',
          time: { created: 1734922800000, updated: 1734922800000 },
        }),
      })
    }
    if (
      route.request().method() === 'POST' &&
      (url.includes('/prompt') || url.includes('/message'))
    ) {
      try {
        const buf = route.request().postDataBuffer()
        const raw = buf ? buf.toString('utf8') : route.request().postData()
        const body = raw ? JSON.parse(raw) : null
        promptPartsSeen = body?.parts ?? body ?? { emptyRaw: true, method: route.request().method() }
      } catch (e) {
        promptPartsSeen = { parseErr: String(e), raw: route.request().postData() }
      }
      return route.fulfill({ status: 204, body: '' })
    }
    return route.fulfill({ status: 200, contentType: 'application/json', body: '{}' })
  })

  // 1. I4-05: Partial .sqlplan preview must NOT parse truncated XML; must offer full-plan load
  await page.goto(`${BASE_URL}/files`, { waitUntil: 'networkidle' })
  await page.waitForSelector('text=plan_one.sqlplan', { timeout: 10000 })
  await page
    .locator('tr', { hasText: 'plan_one.sqlplan' })
    .first()
    .getByRole('button', { name: 'Xem' })
    .click()
  await page.waitForSelector('text=Tệp Execution Plan mới tải một phần', { timeout: 5000 })
  await page.locator('button:has-text("Tải toàn bộ Plan để dựng sơ đồ")').click()
  await page.waitForSelector('text=Quét chỉ mục cụm (Clustered Index Scan)', { timeout: 5000 })
  await page.keyboard.press('Escape')
  results.push('I4-05 Partial .sqlplan guard + full-plan quota load: PASS')

  // 2. I4-05 Explicit Plan A/B selection on /chat (no auto-pairing) + I4-02 native FilePartInput
  await page.goto(`${BASE_URL}/chat`, { waitUntil: 'networkidle' })
  await page.locator('button:has-text("Bằng chứng")').click()
  await page.locator('button[aria-label="Mở thêm tab bằng chứng"]').click()
  await page.locator('text=Báo cáo & So sánh Plan').click()
  await page.waitForSelector('text=Chọn Plan A (độc lập)', { timeout: 5000 })
  await page.waitForSelector('text=Giao diện không tự ghép cặp theo thứ tự hay tên tệp', {
    timeout: 5000,
  })
  await page.locator('select').nth(0).selectOption('file_plan_a')
  await page.locator('select').nth(1).selectOption('file_plan_b')
  await page.waitForSelector('text=So sánh Execution Plan Before / After', { timeout: 5000 })
  await page.waitForSelector('text=12.50', { timeout: 5000 })
  await page.waitForSelector('text=0.02', { timeout: 5000 })
  results.push('I4-05 Explicit Plan A/B selection (no auto-pair): PASS')

  // 3. I4-02 Native FilePartInput submission
  const fileInput = page.locator('input[type="file"]')
  await fileInput.setInputFiles([
    { name: 'canary.sql', mimeType: 'text/plain', buffer: Buffer.from('SELECT 1 AS ok;') },
  ])
  await page.waitForSelector('text=canary.sql', { timeout: 5000 })
  await page.locator('textarea').fill('Kiểm tra file canary')
  await page.locator('button:has-text("Gửi")').click()
  await page.waitForTimeout(600)
  const captured = await page.evaluate(() => window.__capturedPrompts || [])
  const latestParts = captured[captured.length - 1]?.body?.parts ?? promptPartsSeen
  assert.equal(uploadCalled, true, 'POST /api/admin/upload must be called')
  assert.ok(
    Array.isArray(latestParts) &&
      latestParts.some(
        (p) => p.type === 'file' && p.url?.includes('file_uploaded_live_canary.sql')
      ),
    `Expected native FilePartInput in OpenCode prompt parts, got: ${JSON.stringify(latestParts)} | captured: ${JSON.stringify(captured)}`
  )
  results.push('I4-02 Native FilePartInput + /api/admin/upload C0 wiring: PASS')

  assert.equal(pageErrors.length, 0, `Page errors: ${pageErrors.join('; ')}`)
  console.log(JSON.stringify({ ok: true, results, pageErrors }, null, 2))
  await browser.close()
} finally {
  server.kill('SIGTERM')
}
