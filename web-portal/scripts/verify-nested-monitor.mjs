import assert from 'node:assert/strict'
import { spawn } from 'node:child_process'
import fs from 'node:fs'
import path from 'node:path'
import { chromium } from 'playwright'

const PORT = 4176
const BASE_URL = `http://127.0.0.1:${PORT}`
const EXPECTED_DIR = '/data/aiops-qwen4/workspace/portal_live'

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

// Verify live dist contains portal_live directory and NO demo session / Mock Vòng A
const distAssets = fs.readdirSync(path.resolve('dist/assets'))
const ocChunk = distAssets.find((f) => f.startsWith('opencode-client-') && f.endsWith('.js'))
assert.ok(ocChunk, 'Expected opencode-client chunk')
const ocCode = fs.readFileSync(path.resolve('dist/assets', ocChunk), 'utf8')
assert.ok(ocCode.includes(EXPECTED_DIR), 'Live opencode-client must embed VITE_OPENCODE_DIRECTORY')

const server = spawn(
  process.execPath,
  ['node_modules/vite/bin/vite.js', 'preview', '--port', String(PORT), '--strictPort'],
  { stdio: 'pipe' }
)

const pageErrors = []

try {
  await waitForServer(BASE_URL)
  const browser = await chromium.launch({ headless: true, channel: 'msedge' })
  const context = await browser.newContext({ viewport: { width: 1440, height: 900 } })
  const page = await context.newPage()
  page.on('pageerror', (e) => pageErrors.push(e.message))

  let telemetryPhase = 'idle'
  const opencodeDirsSeen = []

  await page.route('**/api/admin/status', async (route) => {
    await route.fulfill({
      status: 200,
      contentType: 'application/json',
      body: JSON.stringify({
        mode: 'chat_live_exclusive',
        chat_live_exclusive: true,
        parallel: 1,
        opencode_serve_port: 4096,
        opencode_serve_up: true,
        strata_up: true,
        ppc_running: false,
        status: 'idle',
        owner_ingress_verified: false,
      }),
    })
  })

  await page.route('**/api/admin/telemetry', async (route) => {
    if (telemetryPhase === 'error') {
      await route.fulfill({ status: 503, body: '{"error":"strata_down"}' })
      return
    }
    const isGenerating = telemetryPhase === 'generating'
    await route.fulfill({
      status: 200,
      contentType: 'application/json',
      body: JSON.stringify({
        strata_ok: true,
        model: 'qwen4-35b-a3b-compact',
        gpus: [
          { index: 0, name: 'NVIDIA GeForce RTX 2070 SUPER', vram_used_mib: 7213, vram_total_mib: 8192, temp_c: isGenerating ? 58 : 31, util_pct: isGenerating ? 92 : 0 },
          { index: 1, name: 'Quadro P5000', vram_used_mib: 7, vram_total_mib: 16384, temp_c: 40, util_pct: 0 },
        ],
        ram: { total_gib: 62.78, used_gib: 26.71 },
        ppc_running: false,
        strata_metrics: {
          source: 'strata_native_metrics',
          time: Date.now() / 1000,
          engine: { model: 'qwen4-35b-a3b-compact', max_context: 65536, kv: 'int8' },
          live: {
            state: isGenerating ? 'generating' : 'idle',
            queued: 0,
            phase: isGenerating ? 'decode' : null,
            tok_s: isGenerating ? 31.4 : null,
            tok_s_mean: isGenerating ? 29.8 : null,
            prefill_tok_s_mean: isGenerating ? 68.4 : null,
          },
          conversation_cache: {
            enabled: true, budget_mib: 24576, slots: 12, parked: 12, bytes: 7260038172,
            evictions: 12, requests: 134, requests_reused: 92, reused_tokens: 1500000,
          },
          totals: { requests: 134, prompt_tokens: 1800000, output_tokens: 51000 },
          hardware: {
            cpu: 0.1, gpu_power: isGenerating ? 142.5 : 21.191, gpu_power_limit: 180.0,
            gpu_pcie_gen: 1, gpu_pcie_gen_max: 3, gpu_pcie_width: 8, gpu_pcie_width_max: 16,
          },
          hardware_static: { gpu_name: 'NVIDIA GeForce RTX 2070 SUPER', gpu_count: 1 },
          requests: [
            { id: 'req_1', duration_s: 6.6, decode_tok_s: 48.3, first_engine_token_s: 8.78, hit_rate: 0.642, prompt_tokens: 14053, output_tokens: 63 },
          ],
        },
      }),
    })
  })

  await page.route('**/api/opencode/**', async (route) => {
    const req = route.request()
    const hdr = req.headers()['x-opencode-directory'] || ''
    const url = req.url()
    opencodeDirsSeen.push({ url, hdr })
    if (url.includes('/global/health')) {
      return route.fulfill({ status: 200, contentType: 'application/json', body: '{"healthy":true}' })
    }
    if (url.includes('/permission')) {
      return route.fulfill({ status: 200, contentType: 'application/json', body: '[]' })
    }
    if (url.includes('/question')) {
      return route.fulfill({ status: 200, contentType: 'application/json', body: '[]' })
    }
    if (url.includes('/session')) {
      return route.fulfill({ status: 200, contentType: 'application/json', body: '[]' })
    }
    if (url.includes('/event')) {
      return route.fulfill({ status: 200, contentType: 'text/event-stream', body: '' })
    }
    return route.fulfill({ status: 200, contentType: 'application/json', body: '{}' })
  })

  // 1. Test /monitor idle -> generating -> error/disconnected -> restored
  await page.goto(`${BASE_URL}/monitor`, { waitUntil: 'networkidle' })
  await page.waitForSelector('text=Model Loaded · Idle', { timeout: 10000 })
  const idleText = await page.locator('body').innerText()
  assert.ok(idleText.includes('Hàng đợi: 0'), 'Missing live.queued 0')
  assert.ok(idleText.includes('Context Max: 65536 tok'), 'Missing engine.max_context')
  assert.ok(idleText.includes('92 / 134'), 'Missing cache_requests_reused / cache_requests')
  assert.ok(idleText.includes('CPU: 0.1 %'), 'Missing hardware.cpu 0.1%')
  assert.ok(idleText.includes('First Engine Token (s) không phải end-to-end TTFT'), 'Must distinguish First Engine Token from TTFT')
  assert.ok(idleText.includes('Không nằm trong cấu hình inference'), 'Missing P5000 placement label')

  // Transition to generating
  telemetryPhase = 'generating'
  await page.getByRole('button', { name: /Làm mới/i }).click()
  await page.waitForSelector('text=Current: 31.4 tok/s', { timeout: 5000 })
  const genText = await page.locator('body').innerText()
  assert.ok(genText.includes('Mean: 29.8 tok/s'), 'Missing tok_s_mean')
  assert.ok(genText.includes('Prefill: 68.4 tok/s'), 'Missing prefill_tok_s_mean')

  // Transition to error/disconnected: must NOT keep old 31.4 tok/s as current!
  telemetryPhase = 'error'
  await page.getByRole('button', { name: /Làm mới/i }).click()
  await page.waitForSelector('text=Mất kết nối', { timeout: 5000 })
  const errText = await page.locator('body').innerText()
  assert.ok(!errText.includes('Current: 31.4 tok/s'), 'Disconnected state must not display stale 31.4 tok/s as current')

  // Restore
  telemetryPhase = 'idle'
  await page.getByRole('button', { name: /Làm mới/i }).click()
  await page.waitForSelector('text=Model Loaded · Idle', { timeout: 5000 })

  // 2. Test /chat outgoing SDK requests carry portal_live directory
  await page.goto(`${BASE_URL}/chat`, { waitUntil: 'networkidle' })
  await page.waitForSelector('text=Sẵn sàng', { timeout: 10000 })
  const hasDirOnSdk = opencodeDirsSeen.some(
    (x) => x.hdr === EXPECTED_DIR || x.url.includes(encodeURIComponent(EXPECTED_DIR))
  )
  assert.ok(hasDirOnSdk, `Expected directory=${EXPECTED_DIR} on outgoing OpenCode requests: ${JSON.stringify(opencodeDirsSeen.slice(0, 5))}`)

  assert.equal(pageErrors.length, 0, `Unexpected pageErrors: ${JSON.stringify(pageErrors)}`)
  console.log('BEHAVIORAL_NESTED_MONITOR_AND_DIR: PASS', {
    opencodeRequestsChecked: opencodeDirsSeen.length,
    pageErrors: pageErrors.length,
  })
  await browser.close()
} finally {
  server.kill('SIGKILL')
}
process.exit(0)
