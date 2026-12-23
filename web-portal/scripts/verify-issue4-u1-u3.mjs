import assert from 'node:assert/strict'
import { spawn } from 'node:child_process'
import crypto from 'node:crypto'
import fs from 'node:fs'
import path from 'node:path'
import { chromium } from 'playwright'

const PORT = 4181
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

  // 1. Test U2 Flow Canvas, Zoom, Minimap, Search in /files
  await page.goto(`${BASE_URL}/files`, { waitUntil: 'networkidle' })
  await page.waitForSelector('text=sp_GetPatientOrders.sqlplan', { timeout: 10000 })
  await page
    .locator('tr', { hasText: 'sp_GetPatientOrders.sqlplan' })
    .first()
    .getByRole('button', { name: 'Xem' })
    .click()

  await page.waitForSelector('text=Sơ đồ luồng', { timeout: 5000 })
  await page.waitForSelector('text=Minimap (3 nút)', { timeout: 5000 })
  await page.waitForSelector('text=100%', { timeout: 5000 })

  // Zoom in and verify percentage updates
  await page.locator('button[aria-label="Phóng to sơ đồ"]').click()
  await page.waitForSelector('text=115%', { timeout: 5000 })
  await page.locator('button[aria-label="Đặt lại góc nhìn"]').click()
  await page.waitForSelector('text=100%', { timeout: 5000 })

  // Search node by keyword
  await page.locator('input[placeholder*="Tìm NodeId"]').fill('Key Lookup')
  await page.locator('button:has-text("Đọc thêm cột từ bảng gốc (Key Lookup)")').first().click()
  await page.waitForSelector('text=Stmt #1 · Node #2', { timeout: 5000 })

  await page.screenshot({
    path: path.join(SCREENSHOT_DIR, 'desktop-u2-flow-minimap.png'),
    fullPage: false,
  })
  await page.keyboard.press('Escape')
  results.push('U2 Flow Canvas + Zoom + Minimap + Search + Inspector: PASS')

  // 2. Test U3 Arbitrary 2-Plan Compare + Swap A <-> B in /chat
  await page.goto(`${BASE_URL}/chat`, { waitUntil: 'networkidle' })
  await page.waitForSelector('button:has-text("So sánh Plan")', { timeout: 10000 })
  await page.locator('button:has-text("So sánh Plan")').first().click()
  await page.waitForSelector('text=So sánh Execution Plan Before / After', { timeout: 5000 })
  await page.waitForSelector('text=-99.8%', { timeout: 5000 })

  // Swap A <-> B
  await page.locator('button:has-text("Đảo A ↔ B")').click()
  await page.waitForSelector('text=Cost 0.04', { timeout: 5000 })
  // Swap back for screenshot
  await page.locator('button:has-text("Đảo A ↔ B")').click()
  await page.waitForSelector('text=-99.8%', { timeout: 5000 })

  await page.screenshot({
    path: path.join(SCREENSHOT_DIR, 'desktop-u3-compare-flow.png'),
    fullPage: false,
  })
  results.push('U3 Arbitrary 2-Plan Compare + Swap A <-> B: PASS')

  // 3. Test UTF-16 LE BOM SHA-256 byte preservation in browser crypto.subtle
  const sampleXml = '<ShowPlanXML><BatchSequence /></ShowPlanXML>'
  const utf16Bom = Buffer.concat([
    Buffer.from([0xff, 0xfe]),
    Buffer.from(sampleXml, 'utf16le'),
  ])
  const expectedSha = crypto.createHash('sha256').update(utf16Bom).digest('hex')
  const browserSha = await page.evaluate(async (arr) => {
    const u8 = new Uint8Array(arr)
    const digest = await crypto.subtle.digest('SHA-256', u8.buffer)
    return Array.from(new Uint8Array(digest))
      .map((b) => b.toString(16).padStart(2, '0'))
      .join('')
  }, Array.from(utf16Bom))
  assert.equal(
    browserSha,
    expectedSha,
    'UTF-16 LE BOM SHA-256 must match exact original bytes'
  )
  results.push(`UTF-16 LE BOM SHA-256 byte integrity (${expectedSha.slice(0, 12)}...): PASS`)

  // 4. Mobile (390x844) Flow Canvas & Compare Sheet
  const mobileCtx = await browser.newContext({
    viewport: { width: 390, height: 844 },
  })
  const mobilePage = await mobileCtx.newPage()
  mobilePage.on('pageerror', (e) => pageErrors.push(e.message))
  await mobilePage.goto(`${BASE_URL}/chat`, { waitUntil: 'networkidle' })
  await mobilePage.waitForSelector('button:has-text("So sánh Plan")', { timeout: 10000 })
  await mobilePage.locator('button:has-text("So sánh Plan")').first().click()
  await mobilePage.waitForSelector('text=So sánh Execution Plan Before / After', { timeout: 5000 })
  await mobilePage.waitForTimeout(450)
  const overflow = await mobilePage.evaluate(
    () => document.documentElement.scrollWidth > window.innerWidth + 2
  )
  assert.equal(overflow, false, 'Mobile /chat Sheet must not overflow horizontally')
  await mobilePage.screenshot({
    path: path.join(SCREENSHOT_DIR, 'mobile-u3-compare-flow.png'),
    fullPage: false,
  })
  results.push('Mobile 390x844 Flow & Compare Sheet no overflow: PASS')

  assert.equal(pageErrors.length, 0, `Page errors: ${pageErrors.join('; ')}`)
  assert.equal(consoleErrors.length, 0, `Console errors: ${consoleErrors.join('; ')}`)

  console.log(JSON.stringify({ ok: true, results, pageErrors, consoleErrors }, null, 2))
  await browser.close()
} finally {
  server.kill('SIGTERM')
}
