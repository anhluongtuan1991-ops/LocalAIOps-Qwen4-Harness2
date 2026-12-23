import assert from 'node:assert/strict'
import crypto from 'node:crypto'
import fs from 'node:fs'
import path from 'node:path'
import { chromium } from 'playwright'

const BASE_URL = 'https://10.176.69.41:8443'
const SCREENSHOT_DIR = path.resolve('evidence/screenshots/issue4')
fs.mkdirSync(SCREENSHOT_DIR, { recursive: true })

const CANARY = `UAT_CANARY_${crypto.randomBytes(4).toString('hex')}`
const TXT_CONTENT = `Bao cao kiem tra he thong Lab.\nMa xac nhan noi bo: ${CANARY}\nTrang thai: binh thuong.\n`
const SQL_CONTENT = `-- Truy van mau khong co PHI\nSELECT TOP 10 name, database_id FROM sys.databases;\n`
const TXT_SHA = crypto.createHash('sha256').update(Buffer.from(TXT_CONTENT, 'utf8')).digest('hex')

const pageErrors = []
const consoleErrors = []
const results = []

const browser = await chromium.launch({ headless: true, channel: 'msedge' })
try {
  const context = await browser.newContext({
    viewport: { width: 1440, height: 900 },
    ignoreHTTPSErrors: true,
    acceptDownloads: true,
  })
  const page = await context.newPage()
  page.on('pageerror', (e) => pageErrors.push(e.message))
  page.on('console', (msg) => {
    if (msg.type() === 'error') consoleErrors.push(msg.text())
  })

  // 1. Open live /chat
  await page.goto(`${BASE_URL}/chat`, { waitUntil: 'networkidle' })
  await page.waitForSelector('text=Trợ lý AIOps', { timeout: 15000 })
  await page.waitForSelector('text=Sẵn sàng', { timeout: 15000 })
  const hasMockBadge = await page.locator('text=Staging-Mock').count()
  assert.equal(hasMockBadge, 0, 'Live UI must NOT show Staging-Mock badge')
  results.push('Live /chat loaded (no Staging-Mock, status Sẵn sàng): PASS')

  // 2. Start new session & upload 2 files (TXT with hidden canary + SQL)
  await page.locator('button:has-text("Phiên mới")').click()
  await page.waitForTimeout(500)

  const fileInput = page.locator('input[type="file"]')
  await fileInput.setInputFiles([
    { name: 'lab_note.txt', mimeType: 'text/plain', buffer: Buffer.from(TXT_CONTENT, 'utf8') },
    { name: 'lab_query.sql', mimeType: 'text/plain', buffer: Buffer.from(SQL_CONTENT, 'utf8') },
  ])
  await page.waitForSelector('text=lab_note.txt', { timeout: 5000 })
  await page.waitForSelector('text=lab_query.sql', { timeout: 5000 })

  const uploadPromise = page.waitForResponse(
    (res) => res.url().includes('/api/admin/upload') && res.request().method() === 'POST',
    { timeout: 15000 }
  )

  await page.locator('textarea').fill(
    'Hãy đọc 2 tệp đính kèm, trích xuất chính xác mã xác nhận nằm trong tệp văn bản và trả lời ngắn gọn.'
  )
  await page.locator('button:has-text("Gửi")').click()

  const uploadRes = await uploadPromise
  assert.equal(uploadRes.status(), 200, 'POST /api/admin/upload must return 200')
  const uploadJson = await uploadRes.json()
  assert.equal(uploadJson.ok, true, 'Upload response ok=true')
  results.push(`POST /api/admin/upload 200 OK (id=${uploadJson.items?.[0]?.id}): PASS`)

  // Wait for AI response citing the hidden canary (up to 90s for single sequential inference)
  await page.waitForSelector(`text=${CANARY}`, { timeout: 90000 })
  results.push(`AI read native file and cited canary ${CANARY}: PASS`)

  // Wait for streaming to finish (button Gửi or Hoàn tất badge)
  await page.waitForSelector('text=Hoàn tất', { timeout: 30000 }).catch(() => {})
  await page.waitForTimeout(1000)

  // Open Bằng chứng -> Tệp hội thoại and verify uploaded file & download SHA-256
  await page.locator('button:has-text("Bằng chứng")').click()
  await page.locator('button[aria-label="Mở thêm tab bằng chứng"]').click()
  await page.getByRole('menuitem', { name: 'Tệp hội thoại' }).click()
  try {
    await page.waitForSelector('button[aria-label="Tải lab_note.txt"]', { timeout: 10000 })
  } catch (err) {
    await page.screenshot({
      path: path.join(SCREENSHOT_DIR, 'live-8443-debug-files-tab.png'),
      fullPage: false,
    })
    throw err
  }

  page.on('response', (r) => {
    if (r.url().includes('/download')) {
      console.log('NET_DOWNLOAD:', r.status(), r.url())
    }
  })
  await page.screenshot({
    path: path.join(SCREENSHOT_DIR, 'live-8443-before-dl.png'),
    fullPage: false,
  })
  const [download] = await Promise.all([
    page.waitForEvent('download', { timeout: 10000 }),
    page.locator('button[aria-label="Tải lab_note.txt"]').first().click(),
  ])
  const dlPath = await download.path()
  const dlBytes = fs.readFileSync(dlPath)
  const dlSha = crypto.createHash('sha256').update(dlBytes).digest('hex')
  assert.equal(dlSha, TXT_SHA, 'Downloaded bytes SHA-256 must match original TXT_SHA')
  results.push(`Download lab_note.txt SHA-256 verified (${dlSha.slice(0, 12)}...): PASS`)

  await page.screenshot({
    path: path.join(SCREENSHOT_DIR, 'live-8443-chat-upload-artifact.png'),
    fullPage: false,
  })

  // 3. Verify /files Library + Reuse
  await page.goto(`${BASE_URL}/files`, { waitUntil: 'networkidle' })
  await page.waitForSelector('text=Thư viện tệp', { timeout: 10000 })
  await page.waitForSelector('text=lab_note.txt', { timeout: 10000 })
  await page.screenshot({
    path: path.join(SCREENSHOT_DIR, 'live-8443-files-library.png'),
    fullPage: false,
  })

  // Reuse lab_note.txt into /chat
  await page
    .locator('tr', { hasText: 'lab_note.txt' })
    .first()
    .locator('button:has-text("Dùng lại")')
    .click()
  await page.waitForURL('**/chat', { timeout: 10000 })
  await page.waitForSelector('text=lab_note.txt', { timeout: 10000 })
  results.push('Live /files Library + Reuse to /chat: PASS')

  // 4. Mobile 390x844 check
  const mobileCtx = await browser.newContext({
    viewport: { width: 390, height: 844 },
    ignoreHTTPSErrors: true,
  })
  const mobilePage = await mobileCtx.newPage()
  mobilePage.on('pageerror', (e) => pageErrors.push(e.message))
  await mobilePage.goto(`${BASE_URL}/chat`, { waitUntil: 'networkidle' })
  await mobilePage.waitForSelector('text=Trợ lý AIOps', { timeout: 15000 })
  const overflow = await mobilePage.evaluate(
    () => document.documentElement.scrollWidth > window.innerWidth + 2
  )
  assert.equal(overflow, false, 'Mobile live /chat must not overflow horizontally')
  await mobilePage.screenshot({
    path: path.join(SCREENSHOT_DIR, 'live-8443-mobile-chat.png'),
    fullPage: false,
  })
  results.push('Mobile 390x844 live /chat no horizontal overflow: PASS')

  assert.equal(pageErrors.length, 0, `Page errors: ${pageErrors.join('; ')}`)
  console.log(JSON.stringify({ ok: true, canary: CANARY, txtSha: TXT_SHA, results, pageErrors, consoleErrors }, null, 2))
} finally {
  await browser.close()
}
