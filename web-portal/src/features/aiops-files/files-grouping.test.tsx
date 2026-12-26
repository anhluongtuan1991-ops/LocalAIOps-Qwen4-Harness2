import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import { describe, expect, it, vi } from 'vitest'
import { render } from 'vitest-browser-react'
import { SidebarProvider } from '@/components/ui/sidebar'
import { fileLibraryApi } from '@/lib/file-library-api'
import { AiopsFilesPage } from './index'

vi.mock('@tanstack/react-router', () => ({
  useNavigate: () => vi.fn(),
}))

describe('AiopsFilesPage V3 same-name different-content grouping', () => {
  it('groups same-name files with distinct SHA-256 hashes, allows expanding, and preserves individual IDs/hashes/sessions', async () => {
    vi.spyOn(fileLibraryApi, 'listFiles').mockResolvedValue({
      contract_version: 'v1',
      core_contract_ready: true,
      is_mock: false,
      items: [
        {
          id: 'file_aaa111',
          session_id: 'ses_111',
          session_title: 'Session One',
          message_id: null,
          filename: 'canary_utf8.txt',
          mime_type: 'text/plain',
          extension: '.txt',
          size_bytes: 120,
          sha256: '1111111111111111111111111111111111111111111111111111111111111111',
          direction: 'input',
          source: 'owner_upload',
          status: 'ready',
          created_at: '2026-12-26T01:00:00Z',
          preview_kind: 'text',
          download_url: '/api/library/files/file_aaa111/download',
        },
        {
          id: 'file_bbb222',
          session_id: 'ses_222',
          session_title: 'Session Two',
          message_id: null,
          filename: 'canary_utf8.txt',
          mime_type: 'text/plain',
          extension: '.txt',
          size_bytes: 240,
          sha256: '2222222222222222222222222222222222222222222222222222222222222222',
          direction: 'input',
          source: 'owner_upload',
          status: 'ready',
          created_at: '2026-12-26T02:00:00Z',
          preview_kind: 'text',
          download_url: '/api/library/files/file_bbb222/download',
        },
      ],
    })

    const qc = new QueryClient({ defaultOptions: { queries: { retry: false } } })
    const screen = await render(
      <QueryClientProvider client={qc}>
        <SidebarProvider>
          <AiopsFilesPage />
        </SidebarProvider>
      </QueryClientProvider>
    )

    await expect.element(screen.getByText('×2')).toBeVisible()
    await expect.element(screen.getByText('2 nội dung khác nhau')).toBeVisible()

    await screen.getByRole('button', { name: 'Mở rộng', exact: true }).click()
    await expect.element(screen.getByText('file_aaa111')).toBeVisible()
    await expect.element(screen.getByText('file_bbb222')).toBeVisible()
    await expect.element(screen.getByText(/111111111111/)).toBeVisible()
    await expect.element(screen.getByText(/222222222222/)).toBeVisible()
    await expect.element(screen.getByText('ses_111')).toBeVisible()
    await expect.element(screen.getByText('ses_222')).toBeVisible()
  })

  it('marks missing SHA-256 as unknown content identity instead of distinct content', async () => {
    vi.spyOn(fileLibraryApi, 'listFiles').mockResolvedValue({
      contract_version: 'v1',
      core_contract_ready: true,
      is_mock: false,
      items: [
        {
          id: 'file_nohash_1',
          session_id: 'ses_1',
          session_title: 'Session 1',
          message_id: null,
          filename: 'nohash.log',
          mime_type: 'text/plain',
          extension: '.log',
          size_bytes: 50,
          sha256: null,
          direction: 'input',
          source: 'owner_upload',
          status: 'ready',
          created_at: '2026-12-26T01:00:00Z',
          preview_kind: 'text',
        },
        {
          id: 'file_nohash_2',
          session_id: 'ses_2',
          session_title: 'Session 2',
          message_id: null,
          filename: 'nohash.log',
          mime_type: 'text/plain',
          extension: '.log',
          size_bytes: 50,
          sha256: '',
          direction: 'input',
          source: 'owner_upload',
          status: 'ready',
          created_at: '2026-12-26T02:00:00Z',
          preview_kind: 'text',
        },
      ],
    })

    const qc = new QueryClient({ defaultOptions: { queries: { retry: false } } })
    const screen = await render(
      <QueryClientProvider client={qc}>
        <SidebarProvider>
          <AiopsFilesPage />
        </SidebarProvider>
      </QueryClientProvider>
    )

    await expect.element(screen.getByText('×2')).toBeVisible()
    await expect
      .element(screen.getByText('Chưa xác định nội dung (thiếu SHA-256)'))
      .toBeVisible()
    expect(screen.container.textContent).not.toContain('nội dung khác nhau')
  })
})
