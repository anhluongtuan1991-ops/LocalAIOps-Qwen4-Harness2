import assert from 'node:assert/strict'
import { spawn } from 'node:child_process'
import fs from 'node:fs'
import path from 'node:path'
import { chromium } from 'playwright'

const PORT = 4180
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

  // 1. FE-A06: Visual Showplan XML Viewer in /files
  await page.goto(`${BASE_URL}/files`, { waitUntil: 'networkidle' })
  await page.waitForSelector('text=sp_GetPatientOrders.sqlplan', { timeout: 10000 })
  await page
    .locator('tr', { hasText: 'sp_GetPatientOrders.sqlplan' })
    .first()
    .getByRole('button', { name: 'Xem' })
    .click()
  await page.waitForSelector('text=Sơ đồ Plan', { timeout: 5000 })
  await page.waitForSelector('text=Quét toàn bộ bảng (Clustered Index Scan)', { timeout: 5000 })
  await page.waitForSelector('text=Đọc bổ sung cột từ bảng gốc (Key Lookup)', { timeout: 5000 })

  // Select Key Lookup node and verify detail panel
  await page.locator('button:has-text("Đọc bổ sung cột từ bảng gốc (Key Lookup)")').first().click()
  await page.waitForSelector('text=Chi tiết toán tử', { timeout: 5000 })
  await page.screenshot({
    path: path.join(SCREENSHOT_DIR, 'desktop-fea06-sqlplan-viewer.png'),
    fullPage: false,
  })

  // Toggle Raw XML and back
  await page.locator('button:has-text("Raw XML")').click()
  await page.waitForSelector('text=<ShowPlanXML', { timeout: 5000 })
  await page.locator('button:has-text("Sơ đồ Plan")').click()
  await page.keyboard.press('Escape')
  results.push('FE-A06 Showplan XML visual tree + Raw XML toggle: PASS')

  // 2. FE-A07 / FE-A08 / FE-A09: Chat inline artifact -> Report & Compare Plan tab
  await page.goto(`${BASE_URL}/chat`, { waitUntil: 'networkidle' })
  await page.waitForSelector('text=Báo cáo tối ưu SP & So sánh Execution Plan', {
    timeout: 10000,
  })
  await page.locator('button:has-text("So sánh Plan")').first().click()

  await page.waitForSelector('text=So sánh Execution Plan Before / After', {
    timeout: 5000,
  })
  await page.waitForSelector('text=18.42', { timeout: 5000 })
  await page.waitForSelector('text=0.04', { timeout: 5000 })
  await page.waitForSelector('text=Fixture Synthetic Vòng A', { timeout: 5000 })
  await page.waitForSelector('text=Bảng đối chiếu hiệu năng & nguồn chứng minh', {
    timeout: 5000,
  })
  await page.screenshot({
    path: path.join(SCREENSHOT_DIR, 'desktop-fea07-09-report-compare.png'),
    fullPage: false,
  })
  results.push('FE-A07/A08 Report & Before/After Plan Compare Desktop: PASS')

  // 3. FE-A09: Click linked After .sqlplan file from Report tab -> opens visual plan
  await page
    .locator('button:has-text("sp_GetPatientOrders_after.sqlplan")')
    .first()
    .click()
  await page.waitForSelector('text=Tìm trực tiếp theo chỉ mục (Index Seek)', {
    timeout: 5000,
  })
  await page.keyboard.press('Escape')
  results.push('FE-A09 Provenance link to After .sqlplan preview: PASS')

  // 4. Mobile (390x844) Report & Compare Plan in Sheet
  const mobileCtx = await browser.newContext({
    viewport: { width: 390, height: 844 },
  })
  const mobilePage = await mobileCtx.newPage()
  mobilePage.on('pageerror', (e) => pageErrors.push(e.message))
  await mobilePage.goto(`${BASE_URL}/chat`, { waitUntil: 'networkidle' })
  await mobilePage.waitForSelector('button:has-text("So sánh Plan")', {
    timeout: 10000,
  })
  await mobilePage.locator('button:has-text("So sánh Plan")').first().click()
  await mobilePage.waitForSelector('text=So sánh Execution Plan Before / After', {
    timeout: 5000,
  })
  await mobilePage.waitForTimeout(450)
  const hasHorizontalOverflow = await mobilePage.evaluate(
    () => document.documentElement.scrollWidth > window.innerWidth + 2
  )
  assert.equal(
    hasHorizontalOverflow,
    false,
    'Mobile /chat report sheet must not overflow horizontally'
  )
  await mobilePage.screenshot({
    path: path.join(SCREENSHOT_DIR, 'mobile-fea07-09-report-compare.png'),
    fullPage: false,
  })
  results.push('Mobile 390x844 Report & Compare Plan Sheet: PASS')

  assert.equal(pageErrors.length, 0, `Page errors: ${pageErrors.join('; ')}`)
  assert.equal(consoleErrors.length, 0, `Console errors: ${consoleErrors.join('; ')}`)

  console.log(JSON.stringify({ ok: true, results, pageErrors, consoleErrors }, null, 2))
  await browser.close()
} finally {
  server.kill('SIGTERM')
}
