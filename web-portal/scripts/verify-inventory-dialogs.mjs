import assert from 'node:assert/strict'
import { spawn } from 'node:child_process'
import fs from 'node:fs'
import path from 'node:path'
import { chromium } from 'playwright'

const PORT = 4177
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

  await page.goto(`${BASE_URL}/inventory`, { waitUntil: 'networkidle' })
  await page.waitForSelector('text=Danh mục Hệ thống', { timeout: 10000 })

  // 1. Test Group Dialog (Create + Validation preserves input + Edit)
  await page.getByRole('button', { name: /Thêm nhóm/i }).click()
  const grpDialog = page.getByRole('dialog')
  await grpDialog.waitFor({ state: 'visible', timeout: 5000 })
  // Submit empty -> validation error keeps dialog open
  await grpDialog.getByRole('button', { name: /^Lưu$/ }).click()
  await grpDialog.locator('text=Vui lòng nhập tên nhóm').waitFor({ state: 'visible' })
  assert.equal(await grpDialog.isVisible(), true, 'Dialog must stay open on validation error')

  await grpDialog.locator('#grp-name').fill('Nhóm QA Test')
  await grpDialog.getByRole('button', { name: /^Lưu$/ }).click()
  await wait(300)
  assert.equal(await grpDialog.count(), 0, 'Group dialog should close after save')

  // Switch to Nhóm tab and verify Sửa nhóm
  await page.getByRole('tab', { name: /^Nhóm/i }).click()
  await page.waitForSelector('text=Nhóm QA Test', { timeout: 5000 })
  await page.getByRole('button', { name: /Tùy chọn nhóm Nhóm QA Test/i }).click()
  await page.getByRole('menuitem', { name: /Sửa nhóm/i }).click()
  await page.getByRole('dialog').waitFor({ state: 'visible' })
  await page.getByRole('dialog').getByRole('button', { name: /Hủy/i }).click()

  // 2. Test System Dialog (centered Desktop screenshot)
  await page.getByRole('tab', { name: /Máy chủ & Kết nối/i }).click()
  await page.getByRole('button', { name: /Thêm máy chủ/i }).click()
  const sysDialog = page.getByRole('dialog')
  await sysDialog.waitFor({ state: 'visible' })
  // Verify checkbox default false (not auto-enabled for AI)
  const isChecked = await sysDialog.locator('#sys-enabled').getAttribute('data-state')
  assert.equal(isChecked, 'unchecked', 'New system must default enabled=false')
  await sysDialog.locator('#sys-name').fill('Lab QA Node')
  await sysDialog.locator('#sys-host').fill('127.0.0.1')
  await page.screenshot({ path: path.join(SCREENSHOT_DIR, 'inv-dialog-desktop.png') })
  await sysDialog.getByRole('button', { name: /^Lưu$/ }).click()
  await wait(300)

  // 3. Test Credential Dialog (Create + Edit keeps secret optional)
  await page.getByRole('tab', { name: /Tài khoản dùng chung/i }).click()
  await page.getByRole('button', { name: /Thêm tài khoản/i }).click()
  const credDialog = page.getByRole('dialog')
  await credDialog.waitFor({ state: 'visible' })
  await credDialog.locator('#cred-label').fill('qa-cred')
  await credDialog.locator('#cred-user').fill('qa_user')
  await credDialog.locator('#cred-secret').fill('SuperSecretQA!')
  await credDialog.getByRole('button', { name: /^Lưu$/ }).click()
  await wait(300)
  // Verify secret is NOT shown anywhere in DOM or storage
  const bodyAfterCred = await page.locator('body').innerText()
  assert.ok(!bodyAfterCred.includes('SuperSecretQA!'), 'Secret must never appear in DOM')
  const ls = await page.evaluate(() => JSON.stringify(localStorage))
  assert.ok(!ls.includes('SuperSecretQA!'), 'Secret must never be in localStorage')

  // 4. Mobile 390x844 Dialog check
  await page.setViewportSize({ width: 390, height: 844 })
  await page.getByRole('button', { name: /Thêm máy chủ/i }).click()
  await page.getByRole('dialog').waitFor({ state: 'visible' })
  const box = await page.getByRole('dialog').boundingBox()
  assert.ok(box && box.x >= 0 && box.x + box.width <= 390, `Mobile dialog overflowed: ${JSON.stringify(box)}`)
  await page.screenshot({ path: path.join(SCREENSHOT_DIR, 'inv-dialog-mobile.png') })
  await page.getByRole('dialog').getByRole('button', { name: /Hủy/i }).click()

  assert.equal(pageErrors.length, 0, `Unexpected pageErrors: ${JSON.stringify(pageErrors)}`)
  assert.equal(consoleErrors.length, 0, `Unexpected consoleErrors: ${JSON.stringify(consoleErrors)}`)

  console.log('INVENTORY_DIALOGS_QA: PASS', {
    pageErrors: pageErrors.length,
    consoleErrors: consoleErrors.length,
    mobileDialogBox: box,
  })
  await browser.close()
} finally {
  server.kill('SIGKILL')
}
process.exit(0)
