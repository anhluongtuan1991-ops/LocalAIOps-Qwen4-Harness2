import { createFileRoute } from '@tanstack/react-router'
import { AiopsPpcPage } from '@/features/aiops-ppc'

export const Route = createFileRoute('/_authenticated/ppc/')({
  component: AiopsPpcPage,
})
