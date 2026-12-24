import { AssistantRuntimeProvider } from '@assistant-ui/react'
import { useOpenCodeRuntime } from '@assistant-ui/react-opencode'
import { IS_ROUND_A_MOCK, opencodeClient } from '@/lib/opencode-client'

function resolveInitialSessionId(): string | undefined {
  if (IS_ROUND_A_MOCK) return 'ses_demo_lab_01'
  if (typeof window === 'undefined') return undefined
  try {
    const urlSid = new URLSearchParams(window.location.search).get('session')?.trim()
    if (urlSid && !urlSid.startsWith('__')) return urlSid
    const storedSid = window.sessionStorage?.getItem('aiops_active_session_id')?.trim()
    if (storedSid && !storedSid.startsWith('__')) return storedSid
  } catch {
    // ignore storage/url access errors
  }
  return undefined
}

export function OpenCodeProvider({
  children,
}: {
  children: React.ReactNode
}) {
  const initialSessionId = resolveInitialSessionId()
  const runtime = useOpenCodeRuntime({
    client: opencodeClient,
    ...(initialSessionId ? { initialSessionId } : {}),
  })

  return (
    <AssistantRuntimeProvider runtime={runtime}>
      {children}
    </AssistantRuntimeProvider>
  )
}
