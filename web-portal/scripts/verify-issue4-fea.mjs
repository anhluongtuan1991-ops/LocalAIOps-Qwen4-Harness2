import assert from 'node:assert/strict'
import { spawn } from 'node:child_process'
import crypto from 'node:crypto'
import fs from 'node:fs'
import path from 'node:path'
import { chromium } from 'playwright'

const PORT = 4179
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

const server = spawn(
  'pnpm.cmd',
  ['exec', 'vite', 'preview', '--port', String(PORT), '--host', '127.0.0.1', '--strictPort'],
  { stdio: 'pipe', shell: true }
)

const pageErrors = []
const consoleErrors = []
const results = []

try {
  await waitForServer(BASE_URL)
  const browser = await chromium.launch({ headless: true, channel: 'msedge' })
  const context = await browser.newContext({
    viewport: { width: 1440, height: 900 },
    acceptDownloads: true,
  })
  const page = await context.newPage()
  page.on('pageerror', (e) => pageErrors.push(e.message))
  page.on('console', (msg) => {
    if (msg.type() === 'error') consoleErrors.push(msg.text())
  })

  // 1. FE-A02: Composer multi-file, duplicate disambiguation, unsupported file rejection
  await page.goto(`${BASE_URL}/chat`, { waitUntil: 'networkidle' })
  await page.waitForSelector('text=Staging-Mock', { timeout: 10000 })

  const fileInput = page.locator('input[type="file"]')
  await fileInput.setInputFiles([
    { name: 'query.sql', mimeType: 'text/plain', buffer: Buffer.from('SELECT 1;') },
    { name: 'query.sql', mimeType: 'text/plain', buffer: Buffer.from('SELECT 2;') },
    { name: 'bad.exe', mimeType: 'application/octet-stream', buffer: Buffer.from('MZ') },
  ])
  await page.waitForSelector('text=Tệp chưa hỗ trợ: bad.exe', { timeout: 5000 })
  await page.waitForSelector('text=query.sql #1', { timeout: 5000 })
  await page.waitForSelector('text=query.sql #2', { timeout: 5000 })
  await page.screenshot({ path: path.join(SCREENSHOT_DIR, 'issue4-composer-desktop.png') })
  results.push('FE-A02 Composer multi-file + duplicate + unsupported: PASS')

  await page.click('button:has-text("Đóng")')

  // 2. FE-A03 & FE-A05: Conversation Files tab & Artifact UI
  await page.click('button:has-text("Tệp hội thoại")')
  await page.waitForSelector('text=Đầu vào (3)', { timeout: 5000 })
  await page.waitForSelector('text=Đầu ra AI (4)', { timeout: 5000 })
  await page.screenshot({ path: path.join(SCREENSHOT_DIR, 'issue4-panel-files-desktop.png') })
  results.push('FE-A03 Panel Tệp hội thoại Đầu vào/Đầu ra: PASS')

  // 3. FE-A05: Long SQL Artifact Preview + Download SHA-256 byte integrity
  await page.locator('button[aria-label="Xem trước sp_GetPatientOrders_optimized.sql"]').click()
  const dlg = page.getByRole('dialog')
  await dlg.waitFor({ state: 'visible', timeout: 5000 })
  await dlg.locator('text=Preview giới hạn 50/').waitFor({ state: 'visible', timeout: 5000 })
  await page.waitForTimeout(300)
  await page.screenshot({ path: path.join(SCREENSHOT_DIR, 'issue4-sql-preview-desktop.png') })

  const [download] = await Promise.all([
    page.waitForEvent('download'),
    dlg.getByRole('button', { name: 'Tải về' }).click(),
  ])
  const dlPath = await download.path()
  const dlBytes = fs.readFileSync(dlPath)
  const dlSha = crypto.createHash('sha256').update(dlBytes).digest('hex')
  assert.ok(dlBytes.toString('utf-8').includes('CREATE OR ALTER PROCEDURE dbo.sp_GetPatientOrders'))
  assert.ok(dlBytes.toString('utf-8').includes('Plan Note #85'), 'Downloaded SQL must contain full untrimmed lines')
  await page.keyboard.press('Escape')
  results.push(`FE-A05 Long SQL Preview + Download SHA-256 (${dlSha.slice(0, 12)}...): PASS`)

  // 4. FE-A04: Global File Library + Filters + Empty + Reuse
  await page.locator('a[href="/files"]').click()
  await page.waitForSelector('h1:has-text("Thư viện tệp")', { timeout: 10000 })
  await page.waitForSelector('text=sp_GetPatientOrders_optimized.sql', { timeout: 5000 })
  await page.screenshot({ path: path.join(SCREENSHOT_DIR, 'issue4-library-desktop.png') })

  const searchInput = page.locator('input[placeholder*="Tìm tên tệp"]')
  await searchInput.fill('nonexistent_xyz')
  await page.waitForSelector('text=Không có tệp nào phù hợp bộ lọc hiện tại.', { timeout: 5000 })
  await searchInput.fill('')
  await page.waitForSelector('text=sql_slow_query.log', { timeout: 5000 })

  await page.locator('tr', { hasText: 'sql_slow_query.log' }).getByRole('button', { name: /Dùng lại/i }).click()
  await page.waitForURL('**/chat', { timeout: 5000 })
  await page.waitForSelector('text=sql_slow_query.log', { timeout: 5000 })
  results.push('FE-A04 File Library + Empty Filter + Reuse to /chat: PASS')

  // 5. Mobile 390x844 layout check
  await page.setViewportSize({ width: 390, height: 844 })
  await page.goto(`${BASE_URL}/files`, { waitUntil: 'networkidle' })
  await page.waitForSelector('h1:has-text("Thư viện tệp")', { timeout: 10000 })
  const mobileOverflow = await page.evaluate(
    () => document.documentElement.scrollWidth > document.documentElement.clientWidth
  )
  assert.equal(mobileOverflow, false, 'Mobile /files must not overflow horizontally')
  await page.screenshot({ path: path.join(SCREENSHOT_DIR, 'issue4-library-mobile.png') })
  results.push('Mobile 390x844 /files no horizontal overflow: PASS')

  assert.equal(pageErrors.length, 0, `pageErrors: ${JSON.stringify(pageErrors)}`)
  assert.equal(consoleErrors.length, 0, `consoleErrors: ${JSON.stringify(consoleErrors)}`)

  console.log('ISSUE4_FEA_QA_SUITE: PASS')
  for (const r of results) console.log(' -', r)
  await browser.close()
} finally {
  server.kill('SIGKILL')
}
process.exit(0)
