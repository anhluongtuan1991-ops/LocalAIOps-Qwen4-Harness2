import { AssistantRuntimeProvider } from '@assistant-ui/react'
import { useOpenCodeRuntime } from '@assistant-ui/react-opencode'
import { opencodeClient } from '@/lib/opencode-client'

export function OpenCodeProvider({
  children,
}: {
  children: React.ReactNode
}) {
  const runtime = useOpenCodeRuntime({
    client: opencodeClient,
    initialSessionId: 'ses_demo_lab_01',
  })

  return (
    <AssistantRuntimeProvider runtime={runtime}>
      {children}
    </AssistantRuntimeProvider>
  )
}
