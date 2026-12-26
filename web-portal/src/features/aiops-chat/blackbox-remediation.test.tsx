import { describe, expect, it, vi, beforeEach, afterEach } from 'vitest'
import { render } from 'vitest-browser-react'
import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import {
  AssistantRuntimeProvider,
  ThreadPrimitive,
  useExternalStoreRuntime,
  type ThreadMessageLike,
} from '@assistant-ui/react'
import { adminApi } from '@/lib/admin-api'
import { opencodeClient } from '@/lib/opencode-client'
import { resolveAiStateBadge } from './index'

const mockState = {
  sessionId: 'ses_A',
  permissions: [] as Array<Record<string, unknown>>,
  replyMock: vi.fn(),
  messagesById: {} as Record<string, unknown>,
  messageOrder: [] as string[],
}

vi.mock('@assistant-ui/react-opencode', () => ({
  useOpenCodePermissions: () => ({
    pending: mockState.permissions,
    reply: mockState.replyMock,
  }),
  useOpenCodeQuestions: () => [],
  useOpenCodeRuntimeExtras: () => ({}),
  useOpenCodeSession: () => ({ id: mockState.sessionId }),
  useOpenCodeThreadState: () => ({
    messagesById: mockState.messagesById,
    messageOrder: mockState.messageOrder,
  }),
}))

import { OpenCodeInteractionsBar } from './components/opencode-interactions'
import {
  AssistantMessageView,
  isCompactionMessageInfo,
} from './components/message-parts'

describe('BLACKBOX-20261223-UI Workstream A & B: OpenCodeInteractionsBar', () => {
  beforeEach(() => {
    vi.restoreAllMocks()
    mockState.sessionId = 'ses_A'
    mockState.permissions = []
    mockState.replyMock = vi.fn().mockResolvedValue(undefined)
  })

  afterEach(() => {
    vi.restoreAllMocks()
  })

  it('Workstream A: exact positional SSH command (ep_42d07b7a) skips /api/admin/sql/inspect, avoids duplicate [bash], and renders toolInput.description + SSH target', async () => {
    vi.spyOn(adminApi, 'listInventory').mockResolvedValue({
      groups: [],
      systems: [
        {
          id: 'sys_lab_01',
          display_name: 'Lab Linux 01',
          hostname: '172.16.10.5',
          group_id: 'grp_1',
          os_type: 'Ubuntu 22.04',
          tags: [],
          notes: '',
          enabled: true,
          created_at: 0,
          endpoints: [
            {
              id: 'ep_42d07b7a',
              system_id: 'sys_lab_01',
              display_name: 'SSH Lab 01',
              protocol: 'SSH',
              address: '172.16.10.5',
              port: 22,
              database_name: '',
              default_path: '',
              credential_id: null,
              enabled: true,
              last_check_status: 'OK',
              last_check_at: 0,
              last_check_detail: '',
            },
          ],
        },
      ],
      credentials: [],
    })
    vi.spyOn(opencodeClient.permission, 'list').mockResolvedValue({
      data: [],
    } as never)
    vi.spyOn(opencodeClient.question, 'list').mockResolvedValue({
      data: [],
    } as never)

    const fetchSpy = vi.spyOn(globalThis, 'fetch')

    mockState.permissions = [
      {
        id: 'perm_ssh_pos_1',
        sessionId: 'ses_A',
        permission: 'bash',
        toolName: 'bash',
        patterns: ['python3 -m runtime.inventory exec ep_42d07b7a "echo CONNECTIVITY_OK; uname -a"'],
        metadata: {},
        always: [],
        toolInput: {
          command: 'python3 -m runtime.inventory exec ep_42d07b7a "echo CONNECTIVITY_OK; uname -a"',
          description: 'Kiểm tra kết nối SSH và thông tin kernel trên Lab Linux 01',
        },
      },
      {
        id: 'perm_other_session',
        sessionId: 'ses_B',
        permission: 'bash',
        toolName: 'bash',
        patterns: ['ls'],
        metadata: {},
        always: [],
      },
    ]

    const qc = new QueryClient({ defaultOptions: { queries: { retry: false } } })
    const screen = await render(
      <QueryClientProvider client={qc}>
        <OpenCodeInteractionsBar activeSessionId='ses_A' />
      </QueryClientProvider>
    )

    await expect
      .element(screen.getByText(/Lab Linux 01 \/ SSH Lab 01 \(172\.16\.10\.5:22\)/))
      .toBeVisible()
    await expect
      .element(
        screen.getByText(/Lý do: Kiểm tra kết nối SSH và thông tin kernel trên Lab Linux 01/)
      )
      .toBeVisible()
    await expect.element(screen.getByText('SSH', { exact: true })).toBeVisible()

    // No duplicate [bash] badge
    const bashBadges = screen.getByText('bash', { exact: true }).all()
    expect(bashBadges).toHaveLength(1)

    // No cross-session ses_B permission shown
    expect(screen.container.textContent).not.toContain('ses_B')

    // Never calls /api/admin/sql/inspect for SSH endpoint
    const sqlInspectCalls = fetchSpy.mock.calls.filter((c) =>
      String(c[0]).includes('/api/admin/sql/inspect')
    )
    expect(sqlInspectCalls).toHaveLength(0)

    // Never shows Unsupported SQL protocol
    expect(screen.container.textContent).not.toContain('Unsupported SQL protocol')
    expect(screen.container.textContent).not.toContain('UNSAFE_OR_UNKNOWN')
  })

  it('Workstream B: surfaces Vietnamese error and keeps permission visible when reply fails as expired', async () => {
    vi.spyOn(adminApi, 'listInventory').mockResolvedValue({
      groups: [],
      systems: [],
      credentials: [],
    })
    vi.spyOn(opencodeClient.permission, 'list').mockResolvedValue({
      data: [],
    } as never)
    vi.spyOn(opencodeClient.question, 'list').mockResolvedValue({
      data: [],
    } as never)
    vi.spyOn(opencodeClient.permission, 'reply').mockRejectedValue(
      new Error('Permission request expired')
    )
    mockState.replyMock = vi
      .fn()
      .mockRejectedValue(new Error('Permission request expired'))

    mockState.permissions = [
      {
        id: 'perm_exp_1',
        sessionId: 'ses_A',
        permission: 'bash',
        toolName: 'bash',
        patterns: ['echo test'],
        metadata: {},
        always: [],
        toolInput: {
          command: 'echo test',
          description: 'Chạy thử lệnh',
        },
      },
    ]

    const qc = new QueryClient({ defaultOptions: { queries: { retry: false } } })
    const screen = await render(
      <QueryClientProvider client={qc}>
        <OpenCodeInteractionsBar activeSessionId='ses_A' />
      </QueryClientProvider>
    )

    await screen.getByRole('button', { name: 'Cho phép một lần' }).click()

    await expect
      .element(
        screen.getByText('Yêu cầu phê duyệt đã hết hạn trên máy chủ.')
      )
      .toBeVisible()
    await expect
      .element(screen.getByRole('button', { name: 'Cho phép một lần' }))
      .toBeVisible()
  })

  it('Workstream C: isCompactionMessageInfo isolates compaction summaries by metadata only without filtering normal ## Goal reports', () => {
    expect(isCompactionMessageInfo({ summary: true, role: 'assistant' })).toBe(true)
    expect(isCompactionMessageInfo({ mode: 'compaction', role: 'assistant' })).toBe(true)
    expect(isCompactionMessageInfo({ agent: 'compaction', role: 'assistant' })).toBe(true)
    expect(isCompactionMessageInfo({ role: 'assistant', mode: 'build', agent: 'aiops' })).toBe(false)
    expect(isCompactionMessageInfo(null)).toBe(false)
  })

  it('F01 E2E: renders real AssistantMessageView collapsing V2 compaction summary while preserving merged normal ## Goal report', async () => {
    mockState.messagesById = {
      msg_comp_1: {
        info: {
          id: 'msg_comp_1',
          role: 'assistant',
          summary: true,
          mode: 'compaction',
          agent: 'compaction',
        },
        parts: [],
      },
      msg_final_1: {
        info: {
          id: 'msg_final_1',
          role: 'assistant',
          mode: 'build',
          agent: 'aiops',
        },
        parts: [],
      },
    }

    const threadMessages: ThreadMessageLike[] = [
      {
        id: 'msg_comp_1',
        role: 'assistant',
        content: [
          {
            type: 'text',
            text: '## Goal\nInternal compaction goal text\n## Discoveries\nInternal compaction discovery',
          },
        ],
        metadata: {
          custom: {
            opencode: {
              originalMessage: {
                id: 'msg_comp_1',
                role: 'assistant',
                summary: true,
                mode: 'compaction',
                agent: 'compaction',
              },
              parts: [
                {
                  id: 'prt_comp_1',
                  messageID: 'msg_comp_1',
                  type: 'text',
                  text: '## Goal\nInternal compaction goal text\n## Discoveries\nInternal compaction discovery',
                },
              ],
            },
          },
        },
      },
      {
        id: 'msg_final_1',
        role: 'assistant',
        content: [
          {
            type: 'text',
            text: '## Goal\nBáo cáo chính thức cho người dùng: hệ thống hoạt động ổn định.',
          },
        ],
        metadata: {
          custom: {
            opencode: {
              originalMessage: {
                id: 'msg_final_1',
                role: 'assistant',
                mode: 'build',
                agent: 'aiops',
              },
              parts: [
                {
                  id: 'prt_final_1',
                  messageID: 'msg_final_1',
                  type: 'text',
                  text: '## Goal\nBáo cáo chính thức cho người dùng: hệ thống hoạt động ổn định.',
                },
              ],
            },
          },
        },
      },
    ]

    function CompactionHarness() {
      const runtime = useExternalStoreRuntime({
        messages: threadMessages,
        convertMessage: (m) => m,
        onNew: async () => {},
      })
      return (
        <AssistantRuntimeProvider runtime={runtime}>
          <ThreadPrimitive.Root>
            <ThreadPrimitive.Messages
              components={{
                UserMessage: () => null,
                AssistantMessage: AssistantMessageView,
              }}
            />
          </ThreadPrimitive.Root>
        </AssistantRuntimeProvider>
      )
    }

    const screen = await render(<CompactionHarness />)

    // Compaction banner is visible and collapsed by default
    await expect
      .element(
        screen.getByText('Đã nén ngữ cảnh hội thoại (Compaction nội bộ)')
      )
      .toBeVisible()
    expect(screen.container.textContent).not.toContain(
      'Internal compaction goal text'
    )

    // Legitimate final assistant report WITH ## Goal is preserved
    await expect
      .element(
        screen.getByText(/Báo cáo chính thức cho người dùng: hệ thống hoạt động ổn định\./)
      )
      .toBeVisible()

    // Clicking "Xem tóm tắt nội bộ" expands the internal compaction summary for audit
    await screen.getByRole('button', { name: 'Xem tóm tắt nội bộ' }).click()
    await expect
      .element(screen.getByText(/Internal compaction goal text/))
      .toBeVisible()
  })

  it('resolveAiStateBadge distinguishes preamble+tool-only stop, length, runtime error, pending permission/question, reasoning, running tool, and true completion', () => {
    // 1. Preamble text BEFORE tool call without final text after tool -> NOT Hoàn tất
    expect(
      resolveAiStateBadge({
        activePermissionsCount: 0,
        activeQuestionsCount: 0,
        isStreaming: false,
        isSessionBusyOnServer: false,
        messageOrderLength: 2,
        lastMsg: {
          info: { role: 'assistant', finish: 'stop', time: { completed: 1234 } },
          parts: [
            { type: 'text', text: 'Tôi sẽ kiểm tra hệ thống ngay.' },
            { type: 'tool', state: { status: 'completed' } },
          ],
        },
      })?.label
    ).toBe('Đã chạy công cụ (chưa có báo cáo cuối)')

    // 2. finish === 'tool-calls' even with text
    expect(
      resolveAiStateBadge({
        activePermissionsCount: 0,
        activeQuestionsCount: 0,
        isStreaming: false,
        isSessionBusyOnServer: false,
        messageOrderLength: 2,
        lastMsg: {
          info: { role: 'assistant', finish: 'tool-calls', time: { completed: 1234 } },
          parts: [{ type: 'text', text: 'Đang gọi...' }],
        },
      })?.label
    ).toBe('Đã chạy công cụ (chưa có báo cáo cuối)')

    // 3. True completion: final text AFTER tool call
    expect(
      resolveAiStateBadge({
        activePermissionsCount: 0,
        activeQuestionsCount: 0,
        isStreaming: false,
        isSessionBusyOnServer: false,
        messageOrderLength: 2,
        lastMsg: {
          info: { role: 'assistant', finish: 'stop', time: { completed: 1234 } },
          parts: [
            { type: 'text', text: 'Đang kiểm tra...' },
            { type: 'tool', state: { status: 'completed' } },
            { type: 'text', text: 'Kết quả cuối cùng: hệ thống ổn định.' },
          ],
        },
      })?.label
    ).toBe('Hoàn tất')

    // 4. Output truncated (length)
    expect(
      resolveAiStateBadge({
        activePermissionsCount: 0,
        activeQuestionsCount: 0,
        isStreaming: false,
        isSessionBusyOnServer: false,
        messageOrderLength: 2,
        lastMsg: {
          info: { role: 'assistant', finish: 'length', time: { completed: 1234 } },
          parts: [{ type: 'text', text: 'Báo cáo dở...' }],
        },
      })?.label
    ).toBe('Chưa hoàn thành (length)')

    // 5. Runtime error
    expect(
      resolveAiStateBadge({
        activePermissionsCount: 0,
        activeQuestionsCount: 0,
        isStreaming: false,
        isSessionBusyOnServer: false,
        messageOrderLength: 2,
        lastMsg: {
          info: { role: 'assistant', error: { name: 'ProviderError' } },
          parts: [],
        },
      })?.label
    ).toBe('Lỗi runtime')

    // 6. Pending permission & question
    expect(
      resolveAiStateBadge({
        activePermissionsCount: 1,
        activeQuestionsCount: 0,
        isStreaming: false,
        isSessionBusyOnServer: false,
        messageOrderLength: 2,
      })?.label
    ).toBe('Chờ phê duyệt')

    expect(
      resolveAiStateBadge({
        activePermissionsCount: 0,
        activeQuestionsCount: 1,
        isStreaming: false,
        isSessionBusyOnServer: false,
        messageOrderLength: 2,
      })?.label
    ).toBe('Chờ trả lời câu hỏi')

    // 7. Streaming reasoning vs running tool
    expect(
      resolveAiStateBadge({
        activePermissionsCount: 0,
        activeQuestionsCount: 0,
        isStreaming: true,
        isSessionBusyOnServer: true,
        messageOrderLength: 2,
        lastMsg: {
          info: { role: 'assistant' },
          parts: [{ type: 'reasoning', text: 'Suy nghĩ...' }],
        },
      })?.label
    ).toBe('Đang suy luận')

    expect(
      resolveAiStateBadge({
        activePermissionsCount: 0,
        activeQuestionsCount: 0,
        isStreaming: true,
        isSessionBusyOnServer: true,
        messageOrderLength: 2,
        lastMsg: {
          info: { role: 'assistant' },
          parts: [{ type: 'tool', state: { status: 'running' } }],
        },
      })?.label
    ).toBe('Đang thực thi công cụ')
  })
})
