import type {
  Message,
  Part,
  PermissionRequest,
  QuestionRequest,
  Session,
  SessionStatus,
} from '@opencode-ai/sdk/v2/client'

export type MockMessageWithParts = {
  info: Message
  parts: Part[]
}

const now = Date.now()

export const MOCK_SESSIONS: Session[] = [
  {
    id: 'ses_demo_lab_01',
    slug: 'kiem-tra-dich-vu-lab-01',
    projectID: 'proj_aiops_qwen4',
    directory: '/data/aiops-qwen4/workspace',
    title: 'Kiểm tra dịch vụ & dung lượng Lab-01',
    version: '1.14.18',
    time: {
      created: now - 3600_000,
      updated: now - 120_000,
    },
    summary: {
      additions: 14,
      deletions: 3,
      files: 1,
    },
  },
  {
    id: 'ses_demo_sql_02',
    slug: 'chan-doan-deadlock-sql-lab',
    projectID: 'proj_aiops_qwen4',
    directory: '/data/aiops-qwen4/workspace',
    title: 'Chẩn đoán hiệu năng SQL Server Lab',
    version: '1.14.18',
    time: {
      created: now - 7200_000,
      updated: now - 3600_000,
    },
  },
  ...Array.from({ length: 28 }, (_, idx): Session => {
    const n = idx + 3
    const isToday = idx < 6
    const offsetMs = isToday
      ? (idx + 3) * 1800_000
      : (idx - 4) * 86400_000 * 0.25
    const titles = [
      'Kiểm tra Nginx reverse proxy Lab-01',
      'Đọc log PostgreSQL 16 chậm truy vấn',
      'Xác minh chứng chỉ SSL nội bộ :8443',
      'Kiểm tra dung lượng /data/benh_an',
      'Theo dõi RAM & swap trên Lab PG',
      'Đối soát tiến trình systemd-journald',
    ]
    return {
      id: `ses_demo_${String(n).padStart(2, '0')}`,
      slug: `phien-kiem-tra-${n}`,
      projectID: 'proj_aiops_qwen4',
      directory: '/data/aiops-qwen4/workspace',
      title: `${titles[idx % titles.length]} (#${n})`,
      version: '1.14.18',
      time: {
        created: now - offsetMs - 600_000,
        updated: now - offsetMs,
      },
    }
  }),
]

export const MOCK_MESSAGES_BY_SESSION: Record<string, MockMessageWithParts[]> = {
  ses_demo_lab_01: [
    {
      info: {
        id: 'msg_u_01',
        sessionID: 'ses_demo_lab_01',
        role: 'user',
        time: { created: now - 3500_000 },
        agent: 'aiops',
        model: { providerID: 'strata', modelID: 'qwen4-harness2' },
      },
      parts: [
        {
          id: 'prt_u_01',
          sessionID: 'ses_demo_lab_01',
          messageID: 'msg_u_01',
          type: 'text',
          text: '[Target được chọn từ danh mục: Lab Linux 01 (lab-app-01.internal)] Kiểm tra tình trạng dịch vụ systemd, dung lượng đĩa và log lỗi gần nhất trên máy chủ này.',
        },
      ],
    },
    {
      info: {
        id: 'msg_a_01',
        sessionID: 'ses_demo_lab_01',
        role: 'assistant',
        parentID: 'msg_u_01',
        modelID: 'qwen4-harness2',
        providerID: 'strata',
        mode: 'aiops',
        agent: 'aiops',
        path: {
          cwd: '/data/aiops-qwen4/workspace',
          root: '/data/aiops-qwen4/workspace',
        },
        cost: 0,
        tokens: {
          input: 1840,
          output: 412,
          reasoning: 196,
          cache: { read: 1024, write: 0 },
        },
        time: { created: now - 3495_000, completed: now - 3470_000 },
        finish: 'stop',
      },
      parts: [
        {
          id: 'prt_a_01_reason',
          sessionID: 'ses_demo_lab_01',
          messageID: 'msg_a_01',
          type: 'reasoning',
          text: 'Thực hiện kiểm tra tuần tự trên Lab Linux 01 qua SSH: (1) df -h kiểm tra phân vùng đĩa, (2) systemctl --failed kiểm tra service lỗi, (3) journalctl -p err -n 10 xem log lỗi gần nhất.',
          time: { start: now - 3495_000, end: now - 3492_000 },
        },
        {
          id: 'prt_a_01_t1',
          sessionID: 'ses_demo_lab_01',
          messageID: 'msg_a_01',
          type: 'tool',
          callID: 'call_ssh_df_01',
          tool: 'ssh_exec',
          state: {
            status: 'completed',
            input: {
              host: 'lab-app-01.internal',
              command: 'df -h / /data',
            },
            output:
              'Filesystem      Size  Used Avail Use% Mounted on\n/dev/sda2        50G   18G   30G  38% /\n/dev/sdb1       500G  142G  358G  29% /data',
            title: 'Kiểm tra dung lượng đĩa (/ và /data)',
            metadata: { exitCode: 0, durationMs: 240 },
            time: { start: now - 3491_000, end: now - 3490_500 },
          },
        },
        {
          id: 'prt_a_01_t2',
          sessionID: 'ses_demo_lab_01',
          messageID: 'msg_a_01',
          type: 'tool',
          callID: 'call_ssh_sys_02',
          tool: 'ssh_exec',
          state: {
            status: 'completed',
            input: {
              host: 'lab-app-01.internal',
              command: 'systemctl --failed --no-pager',
            },
            output: '0 loaded units listed.',
            title: 'Kiểm tra dịch vụ systemd bị lỗi',
            metadata: { exitCode: 0, durationMs: 185 },
            time: { start: now - 3490_000, end: now - 3489_700 },
          },
        },
        {
          id: 'prt_a_01_t3',
          sessionID: 'ses_demo_lab_01',
          messageID: 'msg_a_01',
          type: 'tool',
          callID: 'call_ssh_log_03',
          tool: 'ssh_exec',
          state: {
            status: 'completed',
            input: {
              host: 'lab-app-01.internal',
              command: 'journalctl -p err -n 5 --no-pager',
            },
            output:
              '-- No entries --\nKhông ghi nhận lỗi mức ERR trong 24 giờ qua.',
            title: 'Đọc nhật ký lỗi kernel/systemd',
            metadata: { exitCode: 0, durationMs: 310 },
            time: { start: now - 3489_000, end: now - 3488_500 },
          },
        },
        {
          id: 'prt_a_01_text',
          sessionID: 'ses_demo_lab_01',
          messageID: 'msg_a_01',
          type: 'text',
          text: [
            '### Kết quả kiểm tra máy chủ `lab-app-01.internal`',
            '',
            '| Hạng mục | Trạng thái | Chi tiết |',
            '|---|---|---|',
            '| Phân vùng `/` | Bình thường | Đã dùng `18G / 50G` (**38%**) |',
            '| Phân vùng `/data` | Bình thường | Đã dùng `142G / 500G` (**29%**) |',
            '| Dịch vụ `systemd` | Ổn định | `0` unit bị lỗi |',
            '| Nhật ký `journalctl -p err` | Sạch | Không có bản ghi lỗi mới |',
            '',
            '> **Lưu ý Vòng A:** Đây là dữ liệu fixture giả lập theo schema OpenCode `v1.14.18`.',
          ].join('\n'),
        },
        {
          id: 'prt_a_01_file',
          sessionID: 'ses_demo_lab_01',
          messageID: 'msg_a_01',
          type: 'file',
          mime: 'application/json',
          filename: 'health-report-lab-01.json',
          url: 'data:application/json;charset=utf-8,%7B%22host%22%3A%22lab-app-01.internal%22%2C%22status%22%3A%22healthy%22%7D',
        },
      ],
    },
  ],
  ses_demo_sql_02: [
    {
      info: {
        id: 'msg_u_02',
        sessionID: 'ses_demo_sql_02',
        role: 'user',
        time: { created: now - 7100_000 },
        agent: 'aiops',
        model: { providerID: 'strata', modelID: 'qwen4-harness2' },
      },
      parts: [
        {
          id: 'prt_u_02',
          sessionID: 'ses_demo_sql_02',
          messageID: 'msg_u_02',
          type: 'text',
          text: '[Target được chọn từ danh mục: Lab SQL Server (lab-sql-01.internal)] Kiểm tra phiên đang bị chặn (blocked requests) và xuất báo cáo XML nếu có.',
        },
      ],
    },
    {
      info: {
        id: 'msg_a_02',
        sessionID: 'ses_demo_sql_02',
        role: 'assistant',
        parentID: 'msg_u_02',
        modelID: 'qwen4-harness2',
        providerID: 'strata',
        mode: 'aiops',
        agent: 'aiops',
        path: {
          cwd: '/data/aiops-qwen4/workspace',
          root: '/data/aiops-qwen4/workspace',
        },
        cost: 0,
        tokens: {
          input: 1420,
          output: 280,
          reasoning: 0,
          cache: { read: 512, write: 0 },
        },
        time: { created: now - 7095_000, completed: now - 7080_000 },
        finish: 'stop',
      },
      parts: [
        {
          id: 'prt_a_02_t1',
          sessionID: 'ses_demo_sql_02',
          messageID: 'msg_a_02',
          type: 'tool',
          callID: 'call_sql_01',
          tool: 'sql_query_readonly',
          state: {
            status: 'error',
            input: {
              host: 'lab-sql-01.internal',
              query: 'SELECT session_id, blocking_session_id FROM sys.dm_exec_requests WHERE blocking_session_id > 0',
            },
            error: 'Mock timeout: Kết nối SQL Lab đang ở chế độ giả lập ngoại tuyến (Vòng A).',
            time: { start: now - 7094_000, end: now - 7092_000 },
          },
        },
        {
          id: 'prt_a_02_text',
          sessionID: 'ses_demo_sql_02',
          messageID: 'msg_a_02',
          type: 'text',
          text: 'Truy vấn `sql_query_readonly` gặp lỗi kết nối trong môi trường giả lập Vòng A. Vui lòng kiểm tra lại cấu hình endpoint hoặc thử lại khi kết nối Lab được bật ở Vòng B.',
        },
      ],
    },
  ],
}

export const INITIAL_SESSION_STATUS: Record<string, SessionStatus> = {
  ses_demo_lab_01: { type: 'idle' },
  ses_demo_sql_02: { type: 'idle' },
}

export const DEMO_PERMISSION_FIXTURE: PermissionRequest = {
  id: 'perm_demo_01',
  sessionID: 'ses_demo_lab_01',
  permission: 'ssh.restart_service',
  patterns: ['systemctl restart nginx.service'],
  metadata: {
    target: 'lab-app-01.internal',
    reason: 'Khởi động lại dịch vụ sau khi kiểm tra cấu hình',
  },
  always: ['systemctl status *'],
  tool: {
    messageID: 'msg_a_perm',
    callID: 'call_perm_01',
  },
}

export const DEMO_QUESTION_FIXTURE: QuestionRequest = {
  id: 'qst_demo_01',
  sessionID: 'ses_demo_lab_01',
  questions: [
    {
      question: 'Bạn muốn thu thập log trong khoảng thời gian nào trên lab-app-01.internal?',
      header: 'Phạm vi thời gian log',
      options: [
        {
          label: '15 phút gần nhất',
          description: 'Nhanh, phù hợp kiểm tra sự cố tức thời',
        },
        {
          label: '24 giờ qua',
          description: 'Đầy đủ hơn, dung lượng tệp lớn hơn',
        },
      ],
      multiple: false,
      custom: true,
    },
  ],
  tool: {
    messageID: 'msg_a_qst',
    callID: 'call_qst_01',
  },
}
