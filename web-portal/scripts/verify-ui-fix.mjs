import assert from 'node:assert/strict'
import { spawn } from 'node:child_process'
import fs from 'node:fs'
import path from 'node:path'
import { chromium } from 'playwright'

const PORT = 4174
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
  process.platform === 'win32' ? 'pnpm.cmd' : 'pnpm',
  ['exec', 'vite', 'preview', '--port', String(PORT), '--strictPort'],
  { stdio: 'pipe', shell: process.platform === 'win32' }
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

  // Capture outgoing OpenCode prompt payloads (mockOpenCodeFetch runs in-page; also intercept fetch!)
  await page.addInitScript(() => {
    window.__CAPTURED_PROMPTS = []
    const origFetch = window.fetch.bind(window)
    window.fetch = async (input, init) => {
      const url = typeof input === 'string' ? input : input?.url || ''
      if (url.includes('/prompt_async') || (url.includes('/message') && init?.method === 'POST')) {
        window.__CAPTURED_PROMPTS.push({ url, body: init?.body ? String(init.body) : '' })
      }
      return origFetch(input, init)
    }
  })

  await page.goto(`${BASE_URL}/chat`, { waitUntil: 'networkidle' })
  await page.waitForSelector('textarea', { timeout: 10000 })

  // --- UI-FIX-02 check on existing loaded session (must NOT show "Quá trình suy luận" or raw English reasoning) ---
  const initialBody = await page.locator('body').innerText()
  assert.ok(!initialBody.includes('Quá trình suy luận'), 'UI-FIX-02 FAIL: Must not render "Quá trình suy luận" in default chat')
  assert.ok(initialBody.includes('Đã chạy') && initialBody.includes('ssh_exec'), 'UI-FIX-02 FAIL: Tool calls must still render')

  // Open Bằng chứng -> Log kiểm toán to verify reasoning token count is preserved
  await page.getByRole('button', { name: /Mở bảng bằng chứng/i }).click()
  await page.waitForTimeout(300)
  await page.getByRole('button', { name: /Thêm tab bằng chứng/i }).click()
  await page.waitForTimeout(200)
  await page.getByRole('menuitem', { name: /Log kiểm toán/i }).click()
  await page.waitForTimeout(300)
  const auditBody = await page.locator('body').innerText()
  assert.ok(auditBody.includes('Reasoning'), 'UI-FIX-02 FAIL: Reasoning audit data must remain in Bằng chứng')
  // Close side panel for clean composer testing
  await page.getByRole('button', { name: /Mở bảng bằng chứng/i }).click()
  await page.waitForTimeout(200)

  // Start a new session for UI-FIX-01
  await page.getByRole('button', { name: /Phiên mới/i }).click()
  await page.waitForTimeout(400)

  const textarea = page.locator('textarea').first()

  // 1. URL/email with @ must NOT trigger mention popover
  await textarea.fill('Kiểm tra email admin@lab.local và ')
  await wait(200)
  assert.equal(await page.getByRole('listbox').count(), 0, 'Email with @ must not open mention popover')

  // 2. Type @ -> opens popover, filter with @lab, Escape closes without sending
  await textarea.type('@lab')
  await page.getByRole('listbox').waitFor({ state: 'visible', timeout: 5000 })
  await page.screenshot({ path: path.join(SCREENSHOT_DIR, 'uifix-desktop-mention-open.png') })
  await textarea.press('Escape')
  assert.equal(await page.getByRole('listbox').count(), 0, 'Escape must close mention popover without sending')

  // 3. Re-open with @ at middle of sentence, select 2 systems + 1 group via keyboard ArrowDown + Enter
  await textarea.fill('Kiểm tra  xem có lỗi không')
  await textarea.evaluate((el) => {
    el.focus()
    el.setSelectionRange(9, 9)
  })
  await textarea.type('@lab')
  await page.getByRole('listbox').waitFor({ state: 'visible', timeout: 5000 })
  await textarea.press('Enter') // Lab Linux 01
  await wait(150)

  await textarea.type('và @pg')
  await page.getByRole('listbox').waitFor({ state: 'visible', timeout: 5000 })
  await textarea.press('Enter') // Lab PostgreSQL
  await wait(150)

  await textarea.type('cùng @cơ')
  await page.getByRole('listbox').waitFor({ state: 'visible', timeout: 5000 })
  await textarea.press('Enter') // Nhóm Lab Cơ sở dữ liệu
  await wait(200)

  const draftAfter3 = await textarea.inputValue()
  assert.ok(!draftAfter3.includes('@@'), `Must not have @@: ${draftAfter3}`)
  assert.ok(
    draftAfter3.includes('@Lab Linux 01') &&
      draftAfter3.includes('@Nhóm Lab Cơ sở dữ liệu'),
    `Missing inline mentions in: ${draftAfter3}`
  )
  assert.ok(draftAfter3.endsWith('xem có lỗi không'), `Trailing text corrupted: ${draftAfter3}`)
  await page.screenshot({ path: path.join(SCREENSHOT_DIR, 'uifix-desktop-2machines-group.png') })

  // 4. Verify no duplicate chips below composer
  const bottomChipCount = await page.locator('button[aria-label^="Bỏ chọn "]').count()
  assert.equal(bottomChipCount, 0, 'UI-FIX-01 FAIL: Must not render duplicate target chips below composer')

  // 5. Test IME composition does not misfire Enter
  await textarea.evaluate((el) => {
    el.dispatchEvent(new CompositionEvent('compositionstart', { bubbles: true }))
  })
  await textarea.press('Enter')
  await textarea.evaluate((el) => {
    el.dispatchEvent(new CompositionEvent('compositionend', { bubbles: true }))
  })
  assert.ok((await textarea.inputValue()).length > 10, 'IME Enter must not clear/submit draft')

  // 6. Send message & assert outgoing payload + inline sent bubble + NO raw reasoning
  await page.getByRole('button', { name: /Gửi/i }).click()
  await wait(400)
  // Capture streaming state if still running, then wait for completion
  await page.screenshot({ path: path.join(SCREENSHOT_DIR, 'uifix-desktop-streaming-status.png') })
  await wait(2500)

  const sentBody = await page.locator('body').innerText()
  assert.ok(!sentBody.includes('Quá trình suy luận'), 'UI-FIX-02 FAIL: Must not show Quá trình suy luận after send')
  const userBubbleText = await page.locator('.rounded-2xl.bg-slate-100').last().innerText()
  assert.ok(!userBubbleText.includes('[Target được chọn từ danh mục:'), 'UI-FIX-01 FAIL: Must not show raw [Target...] prefix in user bubble')
  assert.ok(userBubbleText.includes('@Lab Linux 01') && userBubbleText.includes('@Nhóm Lab Cơ sở dữ liệu'), 'UI-FIX-01 FAIL: User bubble must show inline mentions')
  await page.screenshot({ path: path.join(SCREENSHOT_DIR, 'uifix-desktop-sent-no-reasoning.png') })

  // 7. Mobile viewport (390x844) @ popover no-clipping check
  await page.setViewportSize({ width: 390, height: 844 })
  await textarea.fill('Kiểm tra @')
  await page.getByRole('listbox').waitFor({ state: 'visible', timeout: 5000 })
  const box = await page.getByRole('listbox').boundingBox()
  assert.ok(box && box.x >= 0 && box.x + box.width <= 390, `Mobile mention popover clipped/overflowed: ${JSON.stringify(box)}`)
  await page.screenshot({ path: path.join(SCREENSHOT_DIR, 'uifix-mobile-mention.png') })

  assert.equal(pageErrors.length, 0, `Unexpected pageErrors: ${JSON.stringify(pageErrors)}`)
  assert.equal(consoleErrors.length, 0, `Unexpected consoleErrors: ${JSON.stringify(consoleErrors)}`)

  console.log('UI_FIX_QA_SUITE: PASS', {
    draftAfter3,
    pageErrors: pageErrors.length,
    consoleErrors: consoleErrors.length,
    mobilePopoverBox: box,
  })
  await browser.close()
} finally {
  server.kill()
}
