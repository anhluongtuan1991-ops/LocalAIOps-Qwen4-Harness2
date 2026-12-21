import { createFileRoute } from '@tanstack/react-router'
import { AiopsMonitorPage } from '@/features/aiops-monitor'

export const Route = createFileRoute('/_authenticated/monitor/')({
  component: AiopsMonitorPage,
})
