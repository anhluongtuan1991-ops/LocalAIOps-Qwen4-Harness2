import assert from 'node:assert/strict'
import { spawn } from 'node:child_process'
import fs from 'node:fs'
import path from 'node:path'
import { chromium } from 'playwright'

const PORT = 4175
const BASE_URL = `http://127.0.0.1:${PORT}`
const SCREENSHOT_DIR = path.resolve('evidence/screenshots')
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
  process.execPath,
  ['node_modules/vite/bin/vite.js', 'preview', '--port', String(PORT), '--strictPort'],
  { stdio: 'pipe' }
)

const pageErrors = []
const consoleErrors = []

try {
  await waitForServer(BASE_URL)
  const browser = await chromium.launch({ headless: true, channel: 'msedge' })
  const context = await browser.newContext({ viewport: { width: 1440, height: 900 } })
  const page = await context.newPage()
  page.on('pageerror', (e) => pageErrors.push(e.message))
  page.on('console', (msg) => {
    if (msg.type() === 'error') consoleErrors.push(msg.text())
  })

  // 1. F1: Native Permission Approval on /chat
  await page.goto(`${BASE_URL}/chat`, { waitUntil: 'networkidle' })
  await page.waitForSelector('textarea', { timeout: 10000 })

  // Trigger mock native permission via Bằng chứng -> Log kiểm toán
  await page.getByRole('button', { name: /Mở bảng bằng chứng/i }).click()
  await wait(200)
  await page.getByRole('button', { name: /Thêm tab bằng chứng/i }).click()
  await wait(200)
  await page.getByRole('menuitem', { name: /Log kiểm toán/i }).click()
  await wait(200)
  const permTrigger = page.getByRole('button', {
    name: /Kích hoạt yêu cầu cấp quyền \(Permission\)/i,
  })
  await permTrigger.waitFor({ state: 'visible', timeout: 5000 })
  await permTrigger.click()

  await page.waitForSelector('text=Yêu cầu cấp quyền thực thi', { timeout: 5000 })
  const permBody = await page.locator('body').innerText()
  assert.ok(permBody.includes('Đang chờ phê duyệt'), 'F1 FAIL: Missing pending status badge')
  assert.ok(permBody.includes('Lý do / Rủi ro:'), 'F1 FAIL: Missing reason/risk field')
  assert.equal(await page.getByRole('button', { name: /Luôn cho phép/i }).count(), 0, 'F1 FAIL: Must NOT render Luôn cho phép / always button')
  assert.equal(await page.getByRole('button', { name: /Cho phép một lần/i }).count(), 1, 'F1 FAIL: Missing Cho phép một lần button')
  assert.equal(await page.getByRole('button', { name: /Từ chối/i }).count(), 2, 'F1 FAIL: Missing Từ chối button (mock bar + native bar)')

  await page.screenshot({ path: path.join(SCREENSHOT_DIR, 'f1-approval-once-reject.png') })

  // Click Cho phép một lần
  await page.getByRole('button', { name: /Cho phép một lần/i }).click()
  await wait(400)
  assert.equal(await page.locator('text=Yêu cầu cấp quyền thực thi').count(), 0, 'F1 FAIL: Permission should resolve after once')

  // Trigger again and click Từ chối (inside the native permission alert)
  await permTrigger.click()
  await page.waitForSelector('text=Yêu cầu cấp quyền thực thi', { timeout: 5000 })
  await page.locator('[role="alert"]', { hasText: 'Yêu cầu cấp quyền thực thi' }).getByRole('button', { name: /Từ chối/i }).click()
  await wait(400)
  assert.equal(await page.locator('text=Yêu cầu cấp quyền thực thi').count(), 0, 'F1 FAIL: Permission should resolve after reject')

  // 2. F3: Monitor AI (/monitor) Desktop 1440x900
  await page.goto(`${BASE_URL}/monitor`, { waitUntil: 'networkidle' })
  await page.waitForSelector('text=NVIDIA GeForce RTX 2070 SUPER', { timeout: 10000 })
  const monBody = await page.locator('body').innerText()
  assert.ok(monBody.includes('Quadro P5000'), 'F3 FAIL: Missing Quadro P5000')
  assert.ok(monBody.includes('Strata Inference GPU'), 'F3 FAIL: Missing Strata Inference GPU placement')
  assert.ok(monBody.includes('Không nằm trong cấu hình inference'), 'F3 FAIL: Missing non-inference GPU placement label')
  assert.ok(monBody.includes('Không có dữ liệu'), 'F3 FAIL: Missing fields must display Không có dữ liệu')
  assert.ok(monBody.includes('Conversation Cache & Tích lũy'), 'F3 FAIL: Missing Conversation Cache section')
  assert.ok(monBody.includes('Chi tiết mẫu đo thực trong phiên'), 'F3 FAIL: Missing in-session sample table')
  await page.screenshot({ path: path.join(SCREENSHOT_DIR, 'f3-monitor-desktop.png') })

  // 3. F3: Monitor AI Mobile 390x844
  await page.setViewportSize({ width: 390, height: 844 })
  await wait(300)
  const monOverflow = await page.evaluate(() => document.documentElement.scrollWidth > window.innerWidth + 2)
  assert.equal(monOverflow, false, 'F3 Mobile FAIL: Horizontal overflow detected')
  await page.screenshot({ path: path.join(SCREENSHOT_DIR, 'f3-monitor-mobile.png') })

  assert.equal(pageErrors.length, 0, `Unexpected pageErrors: ${JSON.stringify(pageErrors)}`)
  assert.equal(consoleErrors.length, 0, `Unexpected consoleErrors: ${JSON.stringify(consoleErrors)}`)

  console.log('F1_F2_F3_QA_SUITE: PASS', {
    pageErrors: pageErrors.length,
    consoleErrors: consoleErrors.length,
    monOverflow,
  })
  await browser.close()
} catch (err) {
  console.error('TEST_ERROR:', err)
  console.error('PAGE_ERRORS:', pageErrors)
  console.error('CONSOLE_ERRORS:', consoleErrors)
  process.exitCode = 1
} finally {
  server.kill('SIGKILL')
}
process.exit(process.exitCode ?? 0)
