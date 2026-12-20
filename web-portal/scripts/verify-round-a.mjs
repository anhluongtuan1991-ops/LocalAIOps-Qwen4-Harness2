import { spawn } from 'node:child_process'
import fs from 'node:fs'
import path from 'node:path'
import { chromium } from 'playwright'

const PORT = 4173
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

const consoleErrors = []
const pageErrors = []

try {
  await waitForServer(BASE_URL)
  const browser = await chromium.launch({
    headless: true,
    channel: 'msedge',
  })

  // 1. Desktop (1440x900)
  const desktopCtx = await browser.newContext({
    viewport: { width: 1440, height: 900 },
  })
  const page = await desktopCtx.newPage()
  page.on('console', (msg) => {
    if (msg.type() === 'error') consoleErrors.push(msg.text())
  })
  page.on('pageerror', (err) => pageErrors.push(String(err)))

  const routes = [
    { path: '/chat', name: 'chat', heading: 'Trợ lý AIOps' },
    { path: '/inventory', name: 'inventory', heading: 'Danh mục Hệ thống' },
    { path: '/ppc', name: 'ppc', heading: 'Tối ưu Harness (PPC)' },
    { path: '/trajectories', name: 'trajectories', heading: 'Lịch sử thực thi' },
  ]

  for (const r of routes) {
    await page.goto(`${BASE_URL}${r.path}`, { waitUntil: 'networkidle' })
    await page.getByRole('heading', { name: r.heading }).waitFor({ timeout: 10000 })
    const check = await page.evaluate(() => ({
      lang: document.documentElement.lang,
      hasLight: document.documentElement.classList.contains('light'),
      hasDark: document.documentElement.classList.contains('dark'),
      scrollWidth: document.documentElement.scrollWidth,
      innerWidth: window.innerWidth,
    }))
    if (check.lang !== 'vi' || !check.hasLight || check.hasDark) {
      throw new Error(`Theme/lang check failed on ${r.path}: ${JSON.stringify(check)}`)
    }
    if (check.scrollWidth > check.innerWidth + 2) {
      throw new Error(`Horizontal overflow on desktop ${r.path}: ${check.scrollWidth} > ${check.innerWidth}`)
    }
    await page.screenshot({
      path: path.join(SCREENSHOT_DIR, `desktop-${r.name}.png`),
      fullPage: false,
    })
  }

  // Verify 30 sessions in sidebar: click "Xem thêm" and verify no crushed item heights + top nav stays visible
  await page.goto(`${BASE_URL}/chat`, { waitUntil: 'networkidle' })
  await page.getByText('Đã chạy 3 lệnh ssh_exec · Hoàn tất').first().waitFor({ timeout: 10000 })
  await page.getByRole('button', { name: /Xem thêm \(20 phiên\)/ }).click()
  const sidebarCheck = await page.evaluate(() => {
    const navVisible = !!document.querySelector('a[href="/trajectories"]')?.getBoundingClientRect().height
    const items = Array.from(document.querySelectorAll('[data-sidebar="group"] .min-h-8'))
    const minHeight = items.reduce((min, el) => Math.min(min, el.getBoundingClientRect().height), 999)
    return { navVisible, count: items.length, minHeight }
  })
  if (!sidebarCheck.navVisible || sidebarCheck.count < 30 || sidebarCheck.minHeight < 31) {
    throw new Error(`Sidebar 30-session height check failed: ${JSON.stringify(sidebarCheck)}`)
  }
  await page.screenshot({
    path: path.join(SCREENSHOT_DIR, 'desktop-chat.png'),
    fullPage: false,
  })

  // Capture desktop-chat-reasoning.png with "Quá trình suy luận" expanded
  await page.getByRole('button', { name: 'Quá trình suy luận' }).first().click()
  await page.screenshot({
    path: path.join(SCREENSHOT_DIR, 'desktop-chat-reasoning.png'),
    fullPage: false,
  })
  await page.getByRole('button', { name: 'Quá trình suy luận' }).first().click()

  // Target picker @
  await page.getByRole('button', { name: 'Chọn máy chủ hoặc nhóm mục tiêu' }).click()
  await page.getByText('Lab Linux 01 (lab-app-01.internal)').first().click()
  await page.keyboard.press('Escape')

  // Send message
  const textarea = page.getByLabel('Ô nhập nội dung hội thoại AIOps')
  await textarea.fill('Kiểm tra nhanh bộ nhớ')
  await page.getByRole('button', { name: 'Gửi' }).click()
  await page.getByText('Đã xử lý yêu cầu trong chế độ').waitFor({ timeout: 10000 })

  // Open Evidence Split Panel, add a 2nd tab, verify live command sync, capture desktop-chat-panel.png, then test Permission + Question + Busy lock
  await page.getByRole('button', { name: 'Mở bảng bằng chứng và tài nguyên' }).click()
  await page.getByText('Lab Linux 01 › ses_demo_lab_01 › health-report-lab-01.json').waitFor({ timeout: 5000 })
  await page.getByRole('button', { name: 'Mở thêm tab bằng chứng' }).click()
  await page.getByRole('menuitem', { name: 'Lệnh đã chạy' }).click()
  await page.getByText('Lab Linux 01 › ses_demo_lab_01 › Lệnh đã chạy').waitFor({ timeout: 5000 })
  await page.locator('[data-cmd-name="uptime && free -m"]').waitFor({ timeout: 5000 })
  await page.screenshot({
    path: path.join(SCREENSHOT_DIR, 'desktop-chat-panel.png'),
    fullPage: false,
  })
  await page.getByRole('button', { name: 'Mở thêm tab bằng chứng' }).click()
  await page.getByRole('menuitem', { name: 'Log kiểm toán (JSONL)' }).click()
  await page.getByRole('button', { name: 'Kích hoạt yêu cầu cấp quyền (Permission)' }).click()
  await page.getByText('Yêu cầu cấp quyền thực thi').waitFor({ timeout: 5000 })
  await page.getByRole('button', { name: 'Cho phép 1 lần' }).click()
  await page.getByText('Đã nhận phê duyệt').waitFor({ timeout: 5000 })

  await page.getByRole('button', { name: 'Kích hoạt câu hỏi (Question)' }).click()
  await page.getByText('Câu hỏi xác nhận từ tác nhân OpenCode').waitFor({ timeout: 5000 })
  await page.getByRole('button', { name: '15 phút gần nhất' }).click()
  await page.getByRole('button', { name: 'Gửi câu trả lời' }).click()
  await page.getByText('Đã ghi nhận phản hồi câu hỏi').waitFor({ timeout: 5000 })

  // Busy lock test
  await page.getByRole('button', { name: /Đổi khóa trạng thái/ }).click()
  await page.waitForFunction(() => {
    const el = document.querySelector('textarea[aria-label="Ô nhập nội dung hội thoại AIOps"]')
    return el && el.hasAttribute('disabled')
  })

  // Interactive Inventory check
  await page.goto(`${BASE_URL}/inventory`, { waitUntil: 'networkidle' })
  await page.getByRole('tab', { name: /Tài khoản dùng chung/ }).click()
  await page.getByText('fernet-k2-mock-01').first().waitFor({ timeout: 5000 })

  // 2. Mobile (390x844)
  const mobileCtx = await browser.newContext({
    viewport: { width: 390, height: 844 },
  })
  const mPage = await mobileCtx.newPage()
  mPage.on('console', (msg) => {
    if (msg.type() === 'error') consoleErrors.push(msg.text())
  })
  mPage.on('pageerror', (err) => pageErrors.push(String(err)))

  for (const r of routes) {
    await mPage.goto(`${BASE_URL}${r.path}`, { waitUntil: 'networkidle' })
    await mPage.getByRole('heading', { name: r.heading }).waitFor({ timeout: 10000 })
    const check = await mPage.evaluate(() => ({
      scrollWidth: document.documentElement.scrollWidth,
      innerWidth: window.innerWidth,
    }))
    if (check.scrollWidth > check.innerWidth + 2) {
      throw new Error(`Horizontal overflow on mobile ${r.path}: ${check.scrollWidth} > ${check.innerWidth}`)
    }
    await mPage.screenshot({
      path: path.join(SCREENSHOT_DIR, `mobile-${r.name}.png`),
      fullPage: false,
    })
  }

  // Capture mobile Evidence Sheet open
  await mPage.goto(`${BASE_URL}/chat`, { waitUntil: 'networkidle' })
  await mPage.getByRole('button', { name: 'Mở bảng bằng chứng và tài nguyên' }).click()
  await mPage.getByText('Lab Linux 01 › ses_demo_lab_01 › health-report-lab-01.json').waitFor({ timeout: 5000 })
  await wait(400)
  await mPage.screenshot({
    path: path.join(SCREENSHOT_DIR, 'mobile-chat-sheet.png'),
    fullPage: false,
  })

  await browser.close()

  if (consoleErrors.length > 0 || pageErrors.length > 0) {
    throw new Error(
      `Browser errors detected! console=${JSON.stringify(consoleErrors)} page=${JSON.stringify(pageErrors)}`
    )
  }

  console.log('ROUND_A_PLAYWRIGHT_VERIFICATION: PASS (8 screenshots, 4 routes Desktop+Mobile, interactive Chat+Inventory)')
} catch (err) {
  console.error('CONSOLE_ERRORS:', consoleErrors)
  console.error('PAGE_ERRORS:', pageErrors)
  throw err
} finally {
  if (process.platform === 'win32' && server.pid) {
    spawn('taskkill', ['/pid', String(server.pid), '/T', '/F'], {
      stdio: 'ignore',
    })
  } else {
    server.kill()
  }
}
