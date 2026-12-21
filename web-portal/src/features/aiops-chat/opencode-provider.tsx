import { AssistantRuntimeProvider } from '@assistant-ui/react'
import { useOpenCodeRuntime } from '@assistant-ui/react-opencode'
import { IS_ROUND_A_MOCK, opencodeClient } from '@/lib/opencode-client'

export function OpenCodeProvider({
  children,
}: {
  children: React.ReactNode
}) {
  const runtime = useOpenCodeRuntime({
    client: opencodeClient,
    ...(IS_ROUND_A_MOCK ? { initialSessionId: 'ses_demo_lab_01' } : {}),
  })

  return (
    <AssistantRuntimeProvider runtime={runtime}>
      {children}
    </AssistantRuntimeProvider>
  )
}
