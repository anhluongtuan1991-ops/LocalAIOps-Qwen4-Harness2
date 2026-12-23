import assert from 'node:assert/strict'
import path from 'node:path'
import { chromium } from 'playwright'

const b = await chromium.launch({ headless: true, channel: 'msedge' })
const pageErrors = []
try {
  // 1440x900
  const ctx1440 = await b.newContext({
    viewport: { width: 1440, height: 900 },
    ignoreHTTPSErrors: true,
  })
  const p1 = await ctx1440.newPage()
  p1.on('pageerror', (e) => pageErrors.push(e.message))
  await p1.goto('https://10.176.69.41:8443/chat', { waitUntil: 'networkidle' })
  await p1.waitForSelector('text=Trợ lý AIOps', { timeout: 15000 })

  // Click the latest session with attached lab_note.txt
  const sessionItem = p1.locator('button:has-text("Trích xuất mã xác nhận")').first()
  await sessionItem.click()
  await p1.waitForSelector('text=lab_note.txt · 96 B', { timeout: 10000 })
  await p1.waitForSelector('text=Chi tiết thực thi / Tool logs', { timeout: 10000 })

  // Verify raw <content> / Called the Read tool is NOT visible while collapsed
  const rawVisible = await p1.locator('text=Called the Read tool with the following input').isVisible().catch(() => false)
  assert.equal(rawVisible, false, 'Raw Read tool dump must be collapsed by default')

  // Verify no id=file_ or workspace=.attachments pills are shown inline
  const noisyPill = await p1.locator('span:has-text("workspace=.attachments/")').count()
  assert.equal(noisyPill, 0, 'workspace=.attachments/ must be in tooltip, not inline pill')

  const overflow1440 = await p1.evaluate(
    () => document.documentElement.scrollWidth > window.innerWidth + 2
  )
  assert.equal(overflow1440, false, 'No horizontal overflow at 1440px')
  await p1.screenshot({
    path: path.resolve('evidence/screenshots/issue4/after-polish-1440.png'),
  })

  // 1280x800
  const ctx1280 = await b.newContext({
    viewport: { width: 1280, height: 800 },
    ignoreHTTPSErrors: true,
  })
  const p2 = await ctx1280.newPage()
  p2.on('pageerror', (e) => pageErrors.push(e.message))
  await p2.goto('https://10.176.69.41:8443/chat', { waitUntil: 'networkidle' })
  await p2.waitForSelector('text=Trợ lý AIOps', { timeout: 15000 })
  await p2.locator('button:has-text("Trích xuất mã xác nhận")').first().click()
  await p2.waitForSelector('text=lab_note.txt · 96 B', { timeout: 10000 })
  const overflow1280 = await p2.evaluate(
    () => document.documentElement.scrollWidth > window.innerWidth + 2
  )
  assert.equal(overflow1280, false, 'No horizontal overflow at 1280px')
  await p2.screenshot({
    path: path.resolve('evidence/screenshots/issue4/after-polish-1280.png'),
  })

  assert.equal(pageErrors.length, 0, `Page errors: ${pageErrors.join('; ')}`)
  console.log(JSON.stringify({ ok: true, overflow1440, overflow1280, rawVisible, noisyPill, pageErrors }))
} finally {
  await b.close()
}
