import assert from 'node:assert/strict'
import fs from 'node:fs'
import path from 'node:path'

// 1. Verify source-level assertions on evidence-side-panel.tsx & admin-api.ts
const panelSrc = fs.readFileSync(
  path.resolve('src/features/aiops-chat/components/evidence-side-panel.tsx'),
  'utf8'
)
assert.ok(
  !panelSrc.includes('exitCode ?? 0') && !panelSrc.includes('exitCode ?? 1'),
  'QA #1 FAIL: Must not infer exitCode ?? 0 or exitCode ?? 1'
)
assert.ok(
  panelSrc.includes('Không có dữ liệu'),
  'QA #1 FAIL: Must display Không có dữ liệu when exitCode is missing'
)
assert.ok(
  !panelSrc.includes('c.stdout || c.stderr'),
  'QA #2 FAIL: Must not use stdout || stderr'
)
assert.ok(
  panelSrc.includes('[stdout]') && panelSrc.includes('[stderr]'),
  'QA #2 FAIL: Must preserve both [stdout] and [stderr]'
)
assert.ok(
  panelSrc.includes('Raw audit log chưa khả dụng'),
  'QA #3 FAIL: Must label OpenCode extraction vs raw server audit log'
)

const adminSrc = fs.readFileSync(path.resolve('src/lib/admin-api.ts'), 'utf8')
assert.ok(
  adminSrc.includes('assertMockWriteAllowed()') &&
    adminSrc.includes("lock_state: 'unknown'"),
  'QA #4 FAIL: Live mode must block writes and fail-closed on missing /api/status'
)

// 2. Verify live build (VITE_OPENCODE_MOCK=false) does NOT contain Staging-Mock strings in dist/
const distFiles = fs.readdirSync(path.resolve('dist/assets'))
const chatChunk = distFiles.find((f) => f.startsWith('aiops-chat-') && f.endsWith('.js'))
assert.ok(chatChunk, 'Expected aiops-chat chunk in dist/assets')
const chatCode = fs.readFileSync(path.resolve('dist/assets', chatChunk), 'utf8')
assert.ok(
  !chatCode.includes('Mock Vòng A'),
  'Live build must not include Round A mock labels'
)

console.log('QA_FIXES_ASSERTIONS: PASS (QA #1..#4 verified, live dist clean)')
