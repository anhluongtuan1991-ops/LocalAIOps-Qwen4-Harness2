import { createFileRoute } from '@tanstack/react-router'
import { AiopsFilesPage } from '@/features/aiops-files'

export const Route = createFileRoute('/_authenticated/files')({
  component: AiopsFilesPage,
})
