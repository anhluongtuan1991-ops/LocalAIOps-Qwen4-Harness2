import { createFileRoute } from '@tanstack/react-router'
import { AiopsTrajectoriesPage } from '@/features/aiops-trajectories'

export const Route = createFileRoute('/_authenticated/trajectories/')({
  component: AiopsTrajectoriesPage,
})
