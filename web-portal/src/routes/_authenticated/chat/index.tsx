import { createFileRoute } from '@tanstack/react-router'
import { AiopsChatPage } from '@/features/aiops-chat'

export const Route = createFileRoute('/_authenticated/chat/')({
  component: AiopsChatPage,
})
