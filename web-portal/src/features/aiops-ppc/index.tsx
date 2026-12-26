import { useEffect, useMemo, useState, type ReactNode } from 'react'
import { useQuery, useQueryClient } from '@tanstack/react-query'
import {
  AlertCircle,
  BookOpen,
  Brain,
  Check,
  ChevronDown,
  ChevronRight,
  Copy,
  Cpu,
  Database,
  FileCode2,
  FlaskConical,
  FolderOpen,
  Layers,
  Loader2,
  Play,
  Search,
  Sparkles,
  Wrench,
  X,
} from 'lucide-react'
import { toast } from 'sonner'
import { Badge } from '@/components/ui/badge'
import { Button } from '@/components/ui/button'
import {
  Dialog,
  DialogContent,
  DialogDescription,
  DialogFooter,
  DialogHeader,
  DialogTitle,
} from '@/components/ui/dialog'
import { Input } from '@/components/ui/input'
import { Tabs, TabsContent, TabsList, TabsTrigger } from '@/components/ui/tabs'
import { Textarea } from '@/components/ui/textarea'
import { Header } from '@/components/layout/header'
import { Main } from '@/components/layout/main'
import { adminApi, type LearningCandidateEntry } from '@/lib/admin-api'
import { WatcherProgressBar } from '@/components/watcher-progress-bar'
import type {
  ExperienceEntry,
  PpcCandidateEntry,
} from '@/mocks/admin-fixtures'

function renderInlineMarkdown(text: string): ReactNode[] {
  const parts = text.split(/(`[^`]+`|\*\*[^*]+\*\*)/g)
  return parts.map((part, idx) => {
    if (part.startsWith('`') && part.endsWith('`') && part.length >= 2) {
      return (
        <code
          key={idx}
          className='rounded bg-slate-100 px-1 py-0.5 font-mono text-[11px] text-slate-800'
        >
          {part.slice(1, -1)}
        </code>
      )
    }
    if (part.startsWith('**') && part.endsWith('**') && part.length >= 4) {
      return (
        <strong key={idx} className='font-semibold text-slate-900'>
          {part.slice(2, -2)}
        </strong>
      )
    }
    return <span key={idx}>{part}</span>
  })
}

function SafeMarkdownView({ markdown }: { markdown: string }) {
  const lines = markdown.replace(/\r\n/g, '\n').split('\n')
  const blocks: ReactNode[] = []
  let i = 0

  while (i < lines.length) {
    const line = lines[i]
    if (line.trim().startsWith('```')) {
      const codeLines: string[] = []
      i += 1
      while (i < lines.length && !lines[i].trim().startsWith('```')) {
        codeLines.push(lines[i])
        i += 1
      }
      i += 1
      blocks.push(
        <pre
          key={blocks.length}
          className='overflow-x-auto rounded-md border border-slate-200 bg-slate-900 p-3 font-mono text-xs text-slate-100'
        >
          <code>{codeLines.join('\n')}</code>
        </pre>
      )
      continue
    }

    if (
      line.includes('|') &&
      i + 1 < lines.length &&
      /^\s*\|?[\s:-]+\|/.test(lines[i + 1])
    ) {
      const parseRow = (r: string) =>
        r
          .trim()
          .replace(/^\|/, '')
          .replace(/\|$/, '')
          .split('|')
          .map((c) => c.trim())
      const headers = parseRow(line)
      i += 2
      const rows: string[][] = []
      while (i < lines.length && lines[i].includes('|') && lines[i].trim()) {
        rows.push(parseRow(lines[i]))
        i += 1
      }
      blocks.push(
        <div
          key={blocks.length}
          className='overflow-x-auto rounded-md border border-slate-200 bg-white'
        >
          <table className='w-full border-collapse text-left text-xs'>
            <thead className='bg-slate-50 text-slate-600'>
              <tr>
                {headers.map((h, idx) => (
                  <th
                    key={idx}
                    className='border-b border-slate-200 px-3 py-1.5 font-medium whitespace-nowrap'
                  >
                    {renderInlineMarkdown(h)}
                  </th>
                ))}
              </tr>
            </thead>
            <tbody className='divide-y divide-slate-100'>
              {rows.map((r, rIdx) => (
                <tr key={rIdx}>
                  {headers.map((_, cIdx) => (
                    <td
                      key={cIdx}
                      className='px-3 py-1.5 align-top text-slate-700'
                    >
                      {renderInlineMarkdown(r[cIdx] ?? '')}
                    </td>
                  ))}
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )
      continue
    }

    const headingMatch = line.match(/^(#{1,4})\s+(.*)$/)
    if (headingMatch) {
      const level = headingMatch[1].length
      const cls =
        level === 1
          ? 'text-sm font-semibold text-slate-900'
          : level === 2
            ? 'text-xs font-semibold text-slate-900'
            : 'text-xs font-medium text-slate-800'
      blocks.push(
        <div key={blocks.length} className={cls}>
          {renderInlineMarkdown(headingMatch[2])}
        </div>
      )
      i += 1
      continue
    }

    if (/^\s*[-*]\s+/.test(line)) {
      const items: string[] = []
      while (i < lines.length && /^\s*[-*]\s+/.test(lines[i])) {
        items.push(lines[i].replace(/^\s*[-*]\s+/, ''))
        i += 1
      }
      blocks.push(
        <ul
          key={blocks.length}
          className='list-disc space-y-1 pl-5 text-xs text-slate-700'
        >
          {items.map((it, idx) => (
            <li key={idx}>{renderInlineMarkdown(it)}</li>
          ))}
        </ul>
      )
      continue
    }

    if (!line.trim()) {
      i += 1
      continue
    }

    blocks.push(
      <p key={blocks.length} className='text-xs leading-relaxed text-slate-700'>
        {renderInlineMarkdown(line)}
      </p>
    )
    i += 1
  }

  return <div className='space-y-2'>{blocks}</div>
}

function HarnessFileMarkdownPanel({
  relPath,
  label,
  onLoaded,
}: {
  relPath: string
  label?: string
  onLoaded?: (info: { content: string; sha256?: string }) => void
}) {
  const [copied, setCopied] = useState(false)
  const { data, isLoading, error } = useQuery({
    queryKey: ['harness-file', relPath],
    queryFn: () => adminApi.getHarnessFile({ relPath }),
    retry: false,
  })
  const content = data?.content || ''

  useEffect(() => {
    if (data?.content) {
      onLoaded?.({ content: data.content, sha256: data.sha256 })
    }
  }, [data?.content, data?.sha256, onLoaded])

  return (
    <div className='mt-2 rounded-md border border-slate-200 bg-slate-50 p-3 text-xs text-slate-700'>
      <div className='mb-2 flex items-center justify-between gap-2 border-b border-slate-200 pb-1.5'>
        <span className='truncate font-mono text-[11px] text-slate-500'>
          {data?.path || label || relPath}
        </span>
        {content && (
          <button
            type='button'
            className='inline-flex shrink-0 items-center gap-1 rounded border border-slate-200 bg-white px-2 py-0.5 text-[11px] text-slate-700 hover:bg-slate-100'
            onClick={() => {
              void navigator.clipboard?.writeText(content)
              setCopied(true)
              setTimeout(() => setCopied(false), 1500)
            }}
          >
            {copied ? (
              <Check className='size-3 text-emerald-600' />
            ) : (
              <Copy className='size-3' />
            )}
            <span>{copied ? 'Đã chép' : 'Copy'}</span>
          </button>
        )}
      </div>
      {content ? (
        <SafeMarkdownView markdown={content} />
      ) : isLoading ? (
        <span className='text-slate-500'>Đang tải nội dung tài liệu...</span>
      ) : (
        <span className='text-amber-800'>
          {error instanceof Error
            ? error.message
            : 'Chưa có dữ liệu kiểm chứng từ Core /api/harness/file.'}
        </span>
      )}
    </div>
  )
}

function ExperienceDetailPanel({
  exp,
}: {
  exp: ExperienceEntry
}) {
  const [copied, setCopied] = useState(false)
  const { data, isLoading, error } = useQuery({
    queryKey: ['harness-experience', exp.id],
    queryFn: () => adminApi.getExperienceMarkdown(exp.id),
    enabled: !exp.content,
    retry: false,
  })
  const content = exp.content || data?.content || ''

  return (
    <div className='mt-2 rounded-md border border-slate-200 bg-slate-50 p-3 text-xs text-slate-700'>
      <div className='mb-2 flex items-center justify-between gap-2 border-b border-slate-200 pb-1.5'>
        <span className='font-mono text-[11px] text-slate-500'>
          {data?.path || exp.why_path || `harnesses/${exp.id}/EXPERIENCE.md`}
        </span>
        {content && (
          <button
            type='button'
            className='inline-flex items-center gap-1 rounded border border-slate-200 bg-white px-2 py-0.5 text-[11px] text-slate-700 hover:bg-slate-100'
            onClick={() => {
              void navigator.clipboard?.writeText(content)
              setCopied(true)
              setTimeout(() => setCopied(false), 1500)
            }}
          >
            {copied ? (
              <Check className='size-3 text-emerald-600' />
            ) : (
              <Copy className='size-3' />
            )}
            <span>{copied ? 'Đã chép' : 'Copy'}</span>
          </button>
        )}
      </div>
      {content ? (
        <SafeMarkdownView markdown={content} />
      ) : isLoading ? (
        <span className='text-slate-500'>Đang tải nội dung EXPERIENCE.md...</span>
      ) : (
        <span className='text-amber-800'>
          {error instanceof Error
            ? error.message
            : `Chưa có nội dung tệp ${exp.why_path ?? 'EXPERIENCE.md'} từ Core.`}
        </span>
      )}
    </div>
  )
}

function PpcModeBadge({ mode }: { mode: ExperienceEntry['mode'] }) {
  const cls =
    mode === 'SEQ'
      ? 'border-sky-200 bg-sky-50 text-sky-700'
      : mode === 'AGG'
        ? 'border-violet-200 bg-violet-50 text-violet-700'
        : 'border-teal-200 bg-teal-50 text-teal-700'
  return (
    <Badge variant='outline' className={`text-[11px] font-medium ${cls}`}>
      {mode}
    </Badge>
  )
}

const LIFECYCLE_BADGE_MAP: Record<
  string,
  { label: string; className: string }
> = {
  CANDIDATE_PENDING: {
    label: 'Chờ xử lý (CANDIDATE_PENDING)',
    className: 'border-amber-200 bg-amber-50 text-amber-800',
  },
  SCHEMA_VALID: {
    label: 'Hợp lệ schema (SCHEMA_VALID)',
    className: 'border-sky-200 bg-sky-50 text-sky-700',
  },
  KNOWLEDGE_VERIFIED: {
    label: 'Đã kiểm chứng tri thức (KNOWLEDGE_VERIFIED)',
    className: 'border-teal-200 bg-teal-50 text-teal-700',
  },
  ADMITTED: {
    label: 'Đã tiếp nhận (ADMITTED)',
    className: 'border-emerald-200 bg-emerald-50 text-emerald-700',
  },
  STALE: {
    label: 'Lỗi thời (STALE)',
    className: 'border-amber-200 bg-amber-50 text-amber-800',
  },
  REJECTED: {
    label: 'Đã từ chối (REJECTED)',
    className: 'border-rose-200 bg-rose-50 text-rose-700',
  },
  FAILED_UNKNOWN: {
    label: 'Lỗi / Chưa rõ (FAILED_UNKNOWN)',
    className: 'border-rose-200 bg-rose-50 text-rose-700',
  },
}

function getLifecycleBadge(state?: string) {
  const key = state?.trim() || 'UNKNOWN'
  return (
    LIFECYCLE_BADGE_MAP[key] ?? {
      label: key === 'UNKNOWN' ? 'Chưa rõ (UNKNOWN)' : key,
      className: 'border-slate-200 bg-slate-50 text-slate-600',
    }
  )
}

export function resolveSkillsDiscoveryDisplay(data: {
  skills?: {
    discovered_count?: number | null
    discovered?: unknown[]
    runtime_discovery?: {
      status?: string
      count?: number | null
    } | null
  } | null
  integrity?: {
    skills?: {
      status?: string
      runtime_discovered_count?: number | null
    } | null
  } | null
} | null | undefined): {
  text: string
  state: 'measured' | 'measured_zero' | 'stale' | 'unknown' | 'unavailable' | 'mismatch'
} {
  if (!data?.skills && !data?.integrity?.skills) {
    return { text: 'Không khả dụng', state: 'unavailable' }
  }
  const rd = data.skills?.runtime_discovery
  const intStatus = data.integrity?.skills?.status?.toUpperCase()
  const intCount = data.integrity?.skills?.runtime_discovered_count

  if (rd?.status === 'unavailable') {
    return { text: 'Không khả dụng', state: 'unavailable' }
  }
  if (rd?.status === 'unknown') {
    return { text: 'Chưa đo (UNKNOWN)', state: 'unknown' }
  }
  if (rd?.status === 'stale') {
    const staleCount =
      typeof rd.count === 'number'
        ? rd.count
        : typeof data.skills?.discovered_count === 'number'
          ? data.skills.discovered_count
          : null
    return {
      text: staleCount !== null ? `${staleCount} (dữ liệu cũ)` : 'Dữ liệu cũ (STALE)',
      state: 'stale',
    }
  }
  if (intStatus === 'MISMATCH') {
    const mismatchCount =
      typeof rd?.count === 'number'
        ? rd.count
        : typeof intCount === 'number'
          ? intCount
          : null
    return {
      text:
        mismatchCount !== null
          ? `${mismatchCount} (lệch đối soát)`
          : 'Lệch đối soát (MISMATCH)',
      state: 'mismatch',
    }
  }
  if (rd?.status === 'measured' && typeof rd.count === 'number') {
    return rd.count === 0
      ? { text: '0 (đã đo)', state: 'measured_zero' }
      : { text: String(rd.count), state: 'measured' }
  }
  if (typeof intCount === 'number' && intStatus === 'MATCH') {
    return intCount === 0
      ? { text: '0 (đã đo)', state: 'measured_zero' }
      : { text: String(intCount), state: 'measured' }
  }
  if (typeof data.skills?.discovered_count === 'number') {
    return { text: `${data.skills.discovered_count} (dữ liệu cũ)`, state: 'stale' }
  }
  return { text: 'Không khả dụng', state: 'unavailable' }
}

function getIntegrityBadgeClass(status?: string | null) {
  const s = (status ?? 'UNKNOWN').toUpperCase()
  if (s === 'MATCH') return 'border-emerald-200 bg-emerald-50 text-emerald-700'
  if (s === 'MISMATCH' || s === 'MISSING')
    return 'border-amber-200 bg-amber-50 text-amber-800'
  if (s === 'ERROR') return 'border-rose-200 bg-rose-50 text-rose-700'
  return 'border-slate-200 bg-slate-100 text-slate-600'
}

function getProvenanceScopeBadge(
  scope?: string | null,
  evaluationScope?: string | null
): { label: string; className: string } {
  const normalized = (scope ?? 'unknown').toLowerCase()
  if (normalized === 'operational') {
    return {
      label: 'Vận hành (operational)',
      className: 'border-emerald-200 bg-emerald-50 text-emerald-700',
    }
  }
  if (normalized === 'evaluation') {
    return {
      label: evaluationScope
        ? `Thử nghiệm/QA (evaluation:${evaluationScope})`
        : 'Thử nghiệm/QA (evaluation)',
      className: 'border-sky-200 bg-sky-50 text-sky-700',
    }
  }
  return {
    label: 'Chưa xác định nguồn (unknown)',
    className: 'border-amber-200 bg-amber-50 text-amber-800',
  }
}

export function AiopsPpcPage() {
  const queryClient = useQueryClient()
  const [modeFilter, setModeFilter] = useState<
    'ALL' | 'SEQ' | 'AGG' | 'Selector'
  >('ALL')
  const [archiveTypeFilter, setArchiveTypeFilter] = useState<
    'all' | 'candidates' | 'scripts' | 'research'
  >('all')
  const [archiveScopeFilter, setArchiveScopeFilter] = useState<
    'all' | 'evaluation' | 'unknown'
  >('all')
  const [expandedExpId, setExpandedExpId] = useState<string | null>(null)
  const [expandedCandidateId, setExpandedCandidateId] = useState<string | null>(
    null
  )
  const [reviewTarget, setReviewTarget] = useState<{
    candidate: PpcCandidateEntry
    decision: 'accept' | 'reject'
  } | null>(null)
  const [reviewBusy, setReviewBusy] = useState(false)
  const [reviewError, setReviewError] = useState<string | null>(null)
  const [viewedSnapshots, setViewedSnapshots] = useState<
    Record<string, { content: string; sha256: string }>
  >({})
  const [snapshotLoading, setSnapshotLoading] = useState(false)
  const [snapshotError, setSnapshotError] = useState<string | null>(null)

  const [ppcTaskId, setPpcTaskId] = useState('')
  const [ppcPrompt, setPpcPrompt] = useState('')
  const [ppcSubmitting, setPpcSubmitting] = useState(false)
  const [ppcRunError, setPpcRunError] = useState<string | null>(null)
  const [ppcRunNotice, setPpcRunNotice] = useState<string | null>(null)
  const [trackedTaskId, setTrackedTaskId] = useState<string>(() => {
    try {
      return window.sessionStorage?.getItem('k4_manual_ppc_task_id') || ''
    } catch {
      return ''
    }
  })

  const [skillSearch, setSkillSearch] = useState('')
  const [expandedSkillPath, setExpandedSkillPath] = useState<string | null>(null)
  const [expandedMemoryMod, setExpandedMemoryMod] = useState<string | null>(null)
  const [expandedPrimaryMemory, setExpandedPrimaryMemory] = useState(false)
  const [teacherSearch, setTeacherSearch] = useState('')
  const [teacherDomain, setTeacherDomain] = useState<string>('ALL')
  const [teacherLimit, setTeacherLimit] = useState(12)
  const [expandedTeacherId, setExpandedTeacherId] = useState<string | null>(null)

  const {
    data,
    isLoading,
    error: harnessError,
    refetch: refetchHarness,
  } = useQuery({
    queryKey: ['admin-harness'],
    queryFn: () => adminApi.getHarnessState(),
    retry: false,
    refetchInterval: (q) => (q.state.data?.ppc_state?.running ? 3000 : false),
  })

  const {
    data: learningStatus,
    isLoading: isLearningStatusLoading,
    refetch: refetchLearningStatus,
  } = useQuery({
    queryKey: ['learning-status'],
    queryFn: () => adminApi.getLearningStatus(),
    retry: false,
    refetchInterval: (q) => {
      const st = q.state.data?.watcher_progress?.state
      return st && st !== 'idle' && st !== 'error' ? 5000 : false
    },
  })

  const {
    data: learningCandidatesResp,
    isLoading: isLearningCandidatesLoading,
    refetch: refetchLearningCandidates,
  } = useQuery({
    queryKey: ['learning-candidates'],
    queryFn: () => adminApi.getLearningCandidates(),
    retry: false,
  })

  const {
    data: learningRetrievalResp,
    refetch: refetchLearningRetrieval,
  } = useQuery({
    queryKey: ['learning-retrieval-evidence-ppc'],
    queryFn: () => adminApi.getLearningRetrievalEvidence(),
    retry: false,
  })

  const {
    data: learningScriptsResp,
    isLoading: isLearningScriptsLoading,
    refetch: refetchLearningScripts,
  } = useQuery({
    queryKey: ['learning-scripts'],
    queryFn: () => adminApi.getLearningScripts(),
    retry: false,
  })

  const {
    data: learningResearchResp,
    isLoading: isLearningResearchLoading,
    refetch: refetchLearningResearch,
  } = useQuery({
    queryKey: ['learning-research'],
    queryFn: () => adminApi.getLearningResearch(),
    retry: false,
  })

  const {
    data: learningArchiveResp,
    isLoading: isLearningArchiveLoading,
    refetch: refetchLearningArchive,
  } = useQuery({
    queryKey: ['learning-archive'],
    queryFn: () => adminApi.getLearningArchive(),
    retry: false,
  })

  const {
    data: versionData,
  } = useQuery({
    queryKey: ['admin-version-ppc'],
    queryFn: () => adminApi.getVersion(),
    retry: false,
  })

  const [expandedLearningCandidateId, setExpandedLearningCandidateId] =
    useState<string | null>(null)
  const [techDiagnosticsOpen, setTechDiagnosticsOpen] = useState(false)
  const [integrityFilter, setIntegrityFilter] = useState<'all' | 'issues' | 'match'>('all')
  const [selectedIntegrityFile, setSelectedIntegrityFile] = useState<{
    label: string
    relPath: string
  } | null>(null)

  const candidateList = data?.candidate_experiences ?? null
  const isPpcRunning = data?.ppc_state?.running === true || ppcSubmitting

  const loadCandidateSnapshot = async (cand: PpcCandidateEntry) => {
    setSnapshotLoading(true)
    setSnapshotError(null)
    try {
      const file = await adminApi.getHarnessFile({ relPath: cand.rel_path })
      if (!file.sha256) {
        throw new Error(
          'Máy chủ không trả về mã kiểm tra SHA-256 khi đọc EXPERIENCE.md.'
        )
      }
      setViewedSnapshots((prev) => ({
        ...prev,
        [cand.task_id]: { content: file.content, sha256: file.sha256! },
      }))
    } catch (err) {
      setSnapshotError(
        err instanceof Error
          ? err.message
          : 'Không đọc được nội dung EXPERIENCE.md để xác minh SHA-256.'
      )
    } finally {
      setSnapshotLoading(false)
    }
  }

  const openReviewDialog = (
    cand: PpcCandidateEntry,
    decision: 'accept' | 'reject'
  ) => {
    setReviewError(null)
    setSnapshotError(null)
    setReviewTarget({ candidate: cand, decision })
    if (!viewedSnapshots[cand.task_id]) {
      void loadCandidateSnapshot(cand)
    }
  }

  const handleRunManualPpc = async () => {
    const taskId = ppcTaskId.trim()
    const prompt = ppcPrompt.trim()
    if (!taskId || !prompt || isPpcRunning) return
    setPpcSubmitting(true)
    setPpcRunError(null)
    setPpcRunNotice(null)
    setTrackedTaskId(taskId)
    try {
      window.sessionStorage?.setItem('k4_manual_ppc_task_id', taskId)
    } catch {
      // ignore storage failure
    }
    try {
      const res = await adminApi.runManualPpc({
        task_id: taskId,
        prompt,
        k: 1,
      })
      setPpcRunNotice(
        `PPC "${res.task_id}" — ${res.status}${res.rel_path ? ` (${res.rel_path})` : ''}.`
      )
      await queryClient.invalidateQueries({ queryKey: ['admin-harness'] })
    } catch (err) {
      setPpcRunError(
        err instanceof Error
          ? err.message
          : 'Không thể khởi chạy PPC thủ công.'
      )
      await queryClient.invalidateQueries({ queryKey: ['admin-harness'] })
    } finally {
      setPpcSubmitting(false)
    }
  }

  const activeViewedSnapshot = reviewTarget
    ? viewedSnapshots[reviewTarget.candidate.task_id]
    : undefined
  const latestReviewCandidate = reviewTarget
    ? candidateList?.find((c) => c.task_id === reviewTarget.candidate.task_id)
    : undefined
  const serverCandidateSha =
    latestReviewCandidate?.sha256 ?? reviewTarget?.candidate.sha256 ?? null
  const isStaleChecksum = Boolean(
    reviewTarget &&
      activeViewedSnapshot?.sha256 &&
      serverCandidateSha &&
      activeViewedSnapshot.sha256 !== serverCandidateSha
  )

  const handleConfirmReview = async () => {
    if (!reviewTarget || reviewBusy || isStaleChecksum) return
    if (reviewTarget.candidate.review_status !== 'pending_review') return
    const viewedSha = activeViewedSnapshot?.sha256
    if (!viewedSha) {
      setReviewError(
        'Chưa có mã SHA-256 của nội dung đã xem. Vui lòng đọc EXPERIENCE.md trước khi xác nhận.'
      )
      return
    }
    setReviewBusy(true)
    setReviewError(null)
    try {
      const res = await adminApi.reviewPpcCandidate({
        task_id: reviewTarget.candidate.task_id,
        decision: reviewTarget.decision,
        version: reviewTarget.candidate.version,
        sha256: viewedSha,
      })
      toast.success(
        reviewTarget.decision === 'accept'
          ? `Đã tiếp nhận "${res.task_id}" (${res.status})`
          : `Đã từ chối "${res.task_id}" (${res.status})`
      )
      setReviewTarget(null)
      await queryClient.invalidateQueries({ queryKey: ['admin-harness'] })
    } catch (err) {
      setReviewError(
        err instanceof Error
          ? err.message
          : 'Thao tác xem xét ứng viên thất bại.'
      )
      await queryClient.invalidateQueries({ queryKey: ['admin-harness'] })
    } finally {
      setReviewBusy(false)
    }
  }

  const filteredExp = (data?.experiences ?? []).filter(
    (e) => modeFilter === 'ALL' || e.mode === modeFilter
  )

  const teacherEntries = useMemo(
    () => data?.teacher_experiences?.entries ?? [],
    [data?.teacher_experiences?.entries]
  )
  const teacherDomains = useMemo(() => {
    const set = new Set<string>()
    for (const e of teacherEntries) {
      if (e.domain) set.add(e.domain)
    }
    return Array.from(set).sort()
  }, [teacherEntries])
  const filteredTeacher = useMemo(() => {
    const q = teacherSearch.trim().toLowerCase()
    return teacherEntries.filter((e) => {
      if (teacherDomain !== 'ALL' && e.domain !== teacherDomain) return false
      if (!q) return true
      return (
        e.id.toLowerCase().includes(q) ||
        (e.title ?? '').toLowerCase().includes(q) ||
        (e.cue ?? '').toLowerCase().includes(q) ||
        e.rel_path.toLowerCase().includes(q)
      )
    })
  }, [teacherDomain, teacherEntries, teacherSearch])

  const filteredInstalledSkills = useMemo(() => {
    const q = skillSearch.trim().toLowerCase()
    const items = data?.skills?.installed ?? []
    if (!q) return items
    return items.filter(
      (s) =>
        s.name.toLowerCase().includes(q) ||
        (s.description ?? '').toLowerCase().includes(q)
    )
  }, [data?.skills?.installed, skillSearch])

  const filteredDiscoveredSkills = useMemo(() => {
    const q = skillSearch.trim().toLowerCase()
    const items = data?.skills?.discovered ?? []
    if (!q) return items
    return items.filter(
      (s) =>
        s.name.toLowerCase().includes(q) ||
        (s.description ?? '').toLowerCase().includes(q)
    )
  }, [data?.skills?.discovered, skillSearch])

  const engineMode = data?.ppc_state?.mode ?? 'IDLE'
  const hasHarness2Count =
    typeof data?.harness2_count === 'number' &&
    typeof data?.harness2_total === 'number'
  const headerBadgeText = hasHarness2Count
    ? `Harness² ${data.harness2_count}/${data.harness2_total} tệp`
    : `Harness Active: ${data?.files.length ?? 0} tệp`
  const workspacePreview = (data?.workspace_files ?? []).slice(0, 50)

  return (
    <>
      <Header fixed className='border-b border-slate-200 bg-white'>
        <div className='flex w-full items-center justify-between gap-2'>
          <h1 className='text-sm font-semibold text-slate-900 sm:text-base'>
            Tối ưu Harness (PPC)
          </h1>
          <Badge
            variant='outline'
            className='border-slate-200 bg-slate-50 text-xs text-slate-700'
          >
            {headerBadgeText}
          </Badge>
        </div>
      </Header>

      <Main fluid className='min-w-0 space-y-4 overflow-x-hidden bg-slate-50'>
        {/* 4 thẻ tổng quan dành cho người vận hành */}
        <div className='grid grid-cols-1 gap-3 md:grid-cols-2 lg:grid-cols-4'>
          <div className='flex flex-col justify-between gap-2 rounded-lg border border-slate-200 bg-white px-4 py-3'>
            <div className='flex items-center justify-between gap-2'>
              <div className='flex items-center gap-2'>
                <div className='flex size-7 shrink-0 items-center justify-center rounded-md bg-emerald-50 text-emerald-600'>
                  <Brain className='size-4' />
                </div>
                <span className='text-xs font-medium text-slate-600'>
                  Automatic Learning
                </span>
              </div>
              <Badge
                variant='outline'
                className={
                  learningStatus?.ok
                    ? learningStatus.auto_reflection_enabled
                      ? 'border-emerald-200 bg-emerald-50 text-[10px] text-emerald-700'
                      : 'border-slate-200 bg-slate-50 text-[10px] text-slate-600'
                    : 'border-amber-200 bg-amber-50 text-[10px] text-amber-800'
                }
              >
                {learningStatus?.ok
                  ? learningStatus.auto_reflection_enabled
                    ? 'Đang bật'
                    : 'Đang tắt'
                  : 'Chưa rõ'}
              </Badge>
            </div>
            <div className='space-y-0.5 text-[11px] text-slate-600'>
              <div>
                Reflection:{' '}
                <strong>
                  {learningStatus?.ok
                    ? learningStatus.auto_reflection_enabled
                      ? 'Bật'
                      : 'Tắt'
                    : 'Chưa rõ'}
                </strong>
                {' · '}Admission:{' '}
                <strong>
                  {learningStatus?.ok
                    ? learningStatus.auto_admit_enabled
                      ? 'Bật'
                      : 'Tắt'
                    : 'Chưa rõ'}
                </strong>
              </div>
              <div>
                Teacher MCP:{' '}
                <strong>
                  {learningStatus?.ok
                    ? learningStatus.teacher_mcp_enabled
                      ? 'Bật'
                      : 'Tắt'
                    : 'Chưa rõ'}
                </strong>
                {learningStatus?.ok &&
                  typeof learningStatus.reflected_sessions_count === 'number' && (
                    <> · Reflected: <strong>{learningStatus.reflected_sessions_count}</strong></>
                  )}
              </div>
            </div>
          </div>

          <div className='flex flex-col justify-between gap-2 rounded-lg border border-slate-200 bg-white px-4 py-3'>
            <div className='flex items-center gap-2'>
              <div className='flex size-7 shrink-0 items-center justify-center rounded-md bg-violet-50 text-violet-600'>
                <BookOpen className='size-4' />
              </div>
              <span className='text-xs font-medium text-slate-600'>
                Tri thức &amp; Ứng viên
              </span>
            </div>
            <div className='space-y-0.5 text-[11px] text-slate-600'>
              {(() => {
                const provCounts =
                  data?.automatic_learning?.provenance_counts ??
                  learningStatus?.provenance_counts
                const teacherCount =
                  typeof provCounts?.teacher_experiences === 'number'
                    ? provCounts.teacher_experiences
                    : typeof data?.teacher_experiences?.count === 'number'
                      ? data.teacher_experiences.count
                      : null
                const localTotal =
                  typeof provCounts?.total_stored_candidates === 'number'
                    ? provCounts.total_stored_candidates
                    : typeof learningStatus?.total_candidates === 'number'
                      ? learningStatus.total_candidates
                      : null
                const operationalUsable =
                  typeof provCounts?.operational_usable === 'number'
                    ? provCounts.operational_usable
                    : null
                const evalArchived =
                  typeof provCounts?.evaluation_archived === 'number'
                    ? provCounts.evaluation_archived
                    : null
                const unknownProv =
                  typeof provCounts?.unknown_provenance === 'number'
                    ? provCounts.unknown_provenance
                    : null
                return (
                  <>
                    <div>
                      Teacher Experience:{' '}
                      <strong>
                        {teacherCount !== null ? teacherCount : 'Chưa xác định'}
                      </strong>
                      {' · '}Local tổng lưu trữ:{' '}
                      <strong>
                        {localTotal !== null ? localTotal : 'Chưa xác định'}
                      </strong>
                    </div>
                    <div>
                      Local đủ ĐK vận hành:{' '}
                      <strong className='text-emerald-700'>
                        {operationalUsable !== null
                          ? operationalUsable
                          : 'Chưa xác định'}
                      </strong>
                      {' · '}PPC: <strong>{candidateList ? candidateList.length : '—'}</strong>
                    </div>
                    <div>
                      Thử nghiệm/QA lưu trữ:{' '}
                      <strong>
                        {evalArchived !== null ? evalArchived : 'Chưa xác định'}
                      </strong>
                      {' · '}Chưa XĐ nguồn:{' '}
                      <strong>
                        {unknownProv !== null ? unknownProv : 'Chưa xác định'}
                      </strong>
                    </div>
                  </>
                )
              })()}
            </div>
          </div>

          <div className='flex flex-col justify-between gap-2 rounded-lg border border-slate-200 bg-white px-4 py-3'>
            <div className='flex items-center justify-between gap-2'>
              <div className='flex items-center gap-2'>
                <div className='flex size-7 shrink-0 items-center justify-center rounded-md bg-teal-50 text-teal-600'>
                  <Layers className='size-4' />
                </div>
                <span className='text-xs font-medium text-slate-600'>
                  Skills &amp; Bộ nhớ
                </span>
              </div>
              <Badge
                variant='outline'
                className={
                  data?.memory?.in_sync_with_live === true
                    ? 'border-emerald-200 bg-emerald-50 text-[10px] text-emerald-700'
                    : data?.memory?.in_sync_with_live === false
                      ? 'border-amber-200 bg-amber-50 text-[10px] text-amber-800'
                      : 'border-slate-200 bg-slate-50 text-[10px] text-slate-600'
                }
              >
                {data?.memory?.in_sync_with_live === true
                  ? 'Memory khớp Live'
                  : data?.memory?.in_sync_with_live === false
                    ? 'Memory lệch Live'
                    : 'Đồng bộ: Chưa xác minh'}
              </Badge>
            </div>
            <div className='space-y-0.5 text-[11px] text-slate-600'>
              <div>
                Skills:{' '}
                <strong>
                  {typeof data?.skills?.installed_count === 'number'
                    ? `${data.skills.installed_count} đã cài`
                    : 'Chưa rõ'}
                </strong>
                {' · '}Discovery:{' '}
                <strong>{resolveSkillsDiscoveryDisplay(data).text}</strong>
              </div>
              <div>
                Bộ nhớ dài hạn:{' '}
                <strong>
                  {data?.memory ? `${data.memory.on_demand_modules.length} module` : '—'}
                </strong>
              </div>
            </div>
          </div>

          <div className='flex flex-col justify-between gap-2 rounded-lg border border-slate-200 bg-white px-4 py-3'>
            <div className='flex items-center justify-between gap-2'>
              <div className='flex items-center gap-2'>
                <div className='flex size-7 shrink-0 items-center justify-center rounded-md bg-sky-50 text-sky-600'>
                  <Cpu className='size-4' />
                </div>
                <span className='text-xs font-medium text-slate-600'>
                  Native Harness² PPC
                </span>
              </div>
              <Badge
                variant='outline'
                className={
                  engineMode === 'IDLE'
                    ? 'shrink-0 border-amber-200 bg-amber-50 font-mono text-[10px] text-amber-700'
                    : 'shrink-0 border-emerald-200 bg-emerald-50 font-mono text-[10px] text-emerald-700'
                }
              >
                {engineMode}
              </Badge>
            </div>
            <div className='space-y-0.5 text-[11px] text-slate-600'>
              <div>
                Chế độ: <strong>Task-scoped (k=1)</strong>
              </div>
              <div>
                Strata Slots:{' '}
                <strong>
                  {data?.strata_slots && data.strata_slots.status !== 'unknown'
                    ? `${data.strata_slots.available ?? '?'}/${data.strata_slots.parallel ?? '?'} trống`
                    : 'Chưa đo'}
                </strong>
                {' · '}Active: <strong>{data ? data.files.length : '—'}</strong> tệp
              </div>
            </div>
          </div>
        </div>

        {/* U02: Tổng quan Harness Integrity (harness_integrity_v1) */}
        <div className='rounded-lg border border-slate-200 bg-white px-4 py-3'>
          <div className='flex flex-wrap items-center justify-between gap-2'>
            <div className='flex flex-wrap items-center gap-2'>
              <span className='text-xs font-semibold text-slate-900'>
                Đối soát toàn vẹn Harness (Harness Integrity)
              </span>
              <Badge
                variant='outline'
                className={`text-[10px] font-semibold ${getIntegrityBadgeClass(data?.integrity?.overall_status)}`}
              >
                {data?.integrity?.overall_status ?? 'UNKNOWN'}
              </Badge>
              {data?.integrity?.verified_at && (
                <span className='text-[11px] text-slate-500'>
                  Kiểm tra lúc: <code className='font-mono'>{data.integrity.verified_at}</code>
                </span>
              )}
            </div>
            {data?.integrity?.scope && (
              <span className='font-mono text-[10px] text-slate-500'>
                {data.integrity.scope}
              </span>
            )}
          </div>

          {!data?.integrity ? (
            <div className='mt-2 text-xs text-amber-800'>
              Chưa có dữ liệu <code className='font-mono'>integrity</code> từ Core{' '}
              <code className='font-mono'>/api/admin/harness</code> (UNKNOWN).
            </div>
          ) : (
            <div className='mt-2.5 grid grid-cols-1 gap-2 text-[11px] sm:grid-cols-2 lg:grid-cols-5'>
              <div className='rounded border border-slate-200 bg-slate-50 px-2.5 py-1.5'>
                <div className='flex items-center justify-between gap-1'>
                  <span className='font-medium text-slate-700'>Upstream Harness²</span>
                  <Badge variant='outline' className={`text-[9px] ${getIntegrityBadgeClass(data.integrity.upstream_harness2?.status)}`}>
                    {data.integrity.upstream_harness2?.status ?? 'UNKNOWN'}
                  </Badge>
                </div>
                <div className='mt-0.5 text-slate-600'>
                  {typeof data.integrity.upstream_harness2?.verified_count === 'number' &&
                  typeof data.integrity.upstream_harness2?.expected_count === 'number'
                    ? `${data.integrity.upstream_harness2.verified_count}/${data.integrity.upstream_harness2.expected_count} tệp xác minh`
                    : 'Chưa đo'}
                </div>
              </div>

              <div className='rounded border border-slate-200 bg-slate-50 px-2.5 py-1.5'>
                <div className='flex items-center justify-between gap-1'>
                  <span className='font-medium text-slate-700'>Skills Đồng bộ</span>
                  <Badge variant='outline' className={`text-[9px] ${getIntegrityBadgeClass(data.integrity.skills?.status)}`}>
                    {data.integrity.skills?.status ?? 'UNKNOWN'}
                  </Badge>
                </div>
                <div className='mt-0.5 text-slate-600'>
                  {typeof data.integrity.skills?.verified_count === 'number' &&
                  typeof data.integrity.skills?.expected_count === 'number'
                    ? `${data.integrity.skills.verified_count}/${data.integrity.skills.expected_count} SKILL.md · Runtime: ${data.integrity.skills.runtime_discovered_count ?? '?'}`
                    : 'Chưa đo'}
                </div>
              </div>

              <div className='rounded border border-slate-200 bg-slate-50 px-2.5 py-1.5'>
                <div className='flex items-center justify-between gap-1'>
                  <span className='font-medium text-slate-700'>Long-term Memory</span>
                  <Badge variant='outline' className={`text-[9px] ${getIntegrityBadgeClass(data.integrity.memory?.status)}`}>
                    {data.integrity.memory?.status ?? 'UNKNOWN'}
                  </Badge>
                </div>
                <div className='mt-0.5 text-slate-600'>
                  {data.integrity.memory?.on_demand_modules
                    ? `Modules: ${data.integrity.memory.on_demand_modules.verified_count ?? '?'}/${data.integrity.memory.on_demand_modules.target_count ?? '?'}`
                    : 'Chưa đo'}
                  {data.integrity.memory?.runtime_accessible === true ? ' · Runtime OK' : ''}
                </div>
              </div>

              <div className='rounded border border-slate-200 bg-slate-50 px-2.5 py-1.5'>
                <div className='flex items-center justify-between gap-1'>
                  <span className='font-medium text-slate-700'>Experience Library</span>
                  <Badge variant='outline' className={`text-[9px] ${getIntegrityBadgeClass(data.integrity.experience_library?.status)}`}>
                    {data.integrity.experience_library?.status ?? 'UNKNOWN'}
                  </Badge>
                </div>
                <div className='mt-0.5 text-slate-600'>
                  {typeof data.integrity.experience_library?.verified_count === 'number' &&
                  typeof data.integrity.experience_library?.artifact_count === 'number'
                    ? `${data.integrity.experience_library.verified_count}/${data.integrity.experience_library.artifact_count} khớp INDEX (${data.integrity.experience_library.index_entry_count ?? '?'})`
                    : 'Chưa đo'}
                </div>
              </div>

              <div className='rounded border border-slate-200 bg-slate-50 px-2.5 py-1.5'>
                <div className='flex items-center justify-between gap-1'>
                  <span className='font-medium text-slate-700'>Runtime Knowledge</span>
                  <Badge
                    variant='outline'
                    className={`text-[9px] ${
                      data.integrity.experience_library?.portal_live_accessible === true &&
                      data.integrity.experience_library?.agents_pointer_present === true
                        ? 'border-emerald-200 bg-emerald-50 text-emerald-700'
                        : 'border-amber-200 bg-amber-50 text-amber-800'
                    }`}
                  >
                    {data.integrity.experience_library?.portal_live_accessible === true &&
                    data.integrity.experience_library?.agents_pointer_present === true
                      ? 'Sẵn sàng'
                      : 'Chưa đầy đủ'}
                  </Badge>
                </div>
                <div className='mt-0.5 text-slate-600'>
                  portal_live: {String(data.integrity.experience_library?.portal_live_accessible ?? 'UNKNOWN')} · AGENTS:{' '}
                  {String(data.integrity.experience_library?.agents_pointer_present ?? 'UNKNOWN')}
                </div>
              </div>
            </div>
          )}
        </div>

        <Tabs defaultValue='library' className='w-full'>
          <TabsList className='h-auto w-fit max-w-full flex-wrap justify-start'>
            <TabsTrigger value='library' className='max-w-full whitespace-normal text-left'>
              Experience Library (
              {data ? `${data.experiences.length} Local` : '—'}
              {data
                ? ` · ${candidateList ? `${candidateList.length} Ứng viên` : 'Ứng viên: ?'}`
                : ''}
              {typeof data?.teacher_experiences?.count === 'number'
                ? ` · ${data.teacher_experiences.count} Teacher`
                : ''}
              )
            </TabsTrigger>
            <TabsTrigger value='integrity'>
              Đối soát Integrity ({data?.integrity?.overall_status ?? 'UNKNOWN'})
            </TabsTrigger>
            <TabsTrigger value='skills'>
              Skills (
              {typeof data?.skills?.installed_count === 'number'
                ? data.skills.installed_count
                : typeof data?.skills_count === 'number'
                  ? data.skills_count
                  : '—'}
              )
            </TabsTrigger>
            <TabsTrigger value='memory'>
              Bộ nhớ dài hạn (
              {data?.memory ? data.memory.on_demand_modules.length : '—'})
            </TabsTrigger>
            <TabsTrigger value='harness'>Tệp Harness</TabsTrigger>
          </TabsList>

          {harnessError && (
            <div className='mt-3 flex items-center justify-between gap-2 rounded-md border border-rose-200 bg-rose-50 px-3 py-2 text-xs text-rose-700'>
              <span>
                Không thể tải dữ liệu Harness/Knowledge từ Core:{' '}
                {harnessError instanceof Error
                  ? harnessError.message
                  : 'Lỗi kết nối'}
              </span>
              <button
                type='button'
                onClick={() => void refetchHarness()}
                className='shrink-0 rounded border border-rose-200 bg-white px-2.5 py-1 text-[11px] font-medium text-rose-700 hover:bg-rose-100'
              >
                Thử lại
              </button>
            </div>
          )}

          <TabsContent value='library' className='mt-4 space-y-3'>
            <div className='flex flex-wrap gap-1.5'>
              {(['ALL', 'SEQ', 'AGG', 'Selector'] as const).map((m) => (
                <button
                  key={m}
                  type='button'
                  onClick={() => setModeFilter(m)}
                  className={`rounded-md border px-3 py-1 text-xs font-medium transition-colors ${
                    modeFilter === m
                      ? 'border-slate-900 bg-slate-900 text-white'
                      : 'border-slate-200 bg-white text-slate-700 hover:bg-slate-100'
                  }`}
                >
                  {m === 'ALL' ? 'Tất cả' : m}
                </button>
              ))}
            </div>

            {isLoading ? (
              <div className='rounded-lg border border-slate-200 bg-white p-6 text-sm text-slate-500'>
                Đang tải dữ liệu Experience Library...
              </div>
            ) : filteredExp.length === 0 ? (
              <div className='rounded-lg border border-slate-200 bg-white p-6 text-sm text-slate-500'>
                Không có bài học nào khớp bộ lọc hiện tại.
              </div>
            ) : (
              <div className='divide-y divide-slate-200 rounded-lg border border-slate-200 bg-white'>
                {filteredExp.map((exp) => {
                  const isOpen = expandedExpId === exp.id
                  return (
                    <div key={exp.id} className='px-4 py-3'>
                      <div className='flex flex-col gap-2 sm:flex-row sm:items-start sm:justify-between'>
                        <div className='min-w-0 flex-1 space-y-1'>
                          <div className='flex flex-wrap items-center gap-2'>
                            <BookOpen className='size-4 shrink-0 text-slate-400' />
                            <span className='break-all font-mono text-sm font-medium text-slate-900'>
                              {exp.title}
                            </span>
                            {exp.admission_status && (
                              <Badge
                                variant='outline'
                                className={
                                  exp.admission_status === 'admitted'
                                    ? 'border-emerald-200 bg-emerald-50 text-[10px] text-emerald-700'
                                    : exp.admission_status === 'rejected'
                                      ? 'border-rose-200 bg-rose-50 text-[10px] text-rose-700'
                                      : 'border-amber-200 bg-amber-50 text-[10px] text-amber-800'
                                }
                              >
                                {exp.admission_status === 'admitted'
                                  ? 'Đã tiếp nhận'
                                  : exp.admission_status === 'pending_review'
                                    ? 'Chờ duyệt'
                                    : exp.admission_status === 'rejected'
                                      ? 'Từ chối'
                                      : 'Candidate'}
                              </Badge>
                            )}
                            {exp.confidence !== undefined && (
                              <Badge
                                variant='outline'
                                className='border-slate-200 bg-slate-50 text-[10px] text-slate-600'
                              >
                                Độ tin cậy: {String(exp.confidence)}
                              </Badge>
                            )}
                            {exp.always_on_chars && (
                              <span className='text-[11px] text-slate-500'>
                                · {exp.always_on_chars}
                              </span>
                            )}
                          </div>
                          <p className='text-xs leading-relaxed text-slate-700'>
                            {exp.summary}
                          </p>
                          {(exp.lesson ||
                            exp.evidence ||
                            exp.applicable_conditions) && (
                            <div className='space-y-0.5 rounded border border-slate-100 bg-slate-50/80 px-2.5 py-1.5 text-[11px] text-slate-600'>
                              {exp.lesson && (
                                <div>
                                  <strong>Bài học:</strong> {exp.lesson}
                                </div>
                              )}
                              {exp.applicable_conditions && (
                                <div>
                                  <strong>Điều kiện áp dụng:</strong>{' '}
                                  {exp.applicable_conditions}
                                </div>
                              )}
                              {exp.evidence && (
                                <div>
                                  <strong>Bằng chứng:</strong> {exp.evidence}
                                </div>
                              )}
                            </div>
                          )}
                          <div className='flex flex-wrap gap-x-3 gap-y-1 text-[11px] text-slate-500'>
                            <span>Nhóm: {exp.category}</span>
                            {exp.source_task_id && (
                              <span>
                                Task:{' '}
                                <code className='break-all font-mono'>
                                  {exp.source_task_id}
                                </code>
                              </span>
                            )}
                            {exp.run_id && (
                              <span>
                                Run:{' '}
                                <code className='break-all font-mono'>
                                  {exp.run_id}
                                </code>
                              </span>
                            )}
                            {exp.updated_at && (
                              <span>Cập nhật: {exp.updated_at}</span>
                            )}
                            {exp.harness_path && (
                              <span>
                                Harness:{' '}
                                <code className='break-all font-mono'>
                                  {exp.harness_path}
                                </code>
                              </span>
                            )}
                            {exp.why_path && (
                              <span>
                                Chi tiết:{' '}
                                <code className='break-all font-mono'>
                                  {exp.why_path}
                                </code>
                              </span>
                            )}
                          </div>
                        </div>
                        <div className='flex shrink-0 items-center gap-1.5'>
                          <PpcModeBadge mode={exp.mode} />
                          <Badge
                            variant='outline'
                            className='border-emerald-200 bg-emerald-50 text-[11px] text-emerald-700'
                          >
                            INDEX.md
                          </Badge>
                          <button
                            type='button'
                            onClick={() =>
                              setExpandedExpId(isOpen ? null : exp.id)
                            }
                            className='inline-flex items-center gap-1 rounded border border-slate-200 bg-slate-50 px-2 py-0.5 text-[11px] text-slate-700 hover:bg-slate-100'
                          >
                            {isOpen ? (
                              <ChevronDown className='size-3' />
                            ) : (
                              <ChevronRight className='size-3' />
                            )}
                            <span>EXPERIENCE.md</span>
                          </button>
                        </div>
                      </div>
                      {isOpen && <ExperienceDetailPanel exp={exp} />}
                    </div>
                  )
                })}
              </div>
            )}

            {/* Kiến thức ứng viên AI mới tạo (PPC Candidates) & Chạy PPC thủ công */}
            <div className='mt-4 space-y-3 rounded-lg border border-slate-200 bg-white p-4'>
              <div className='flex flex-wrap items-center justify-between gap-2'>
                <div className='flex items-center gap-2'>
                  <FlaskConical className='size-4 shrink-0 text-amber-600' />
                  <h2 className='text-sm font-semibold text-slate-900'>
                    Kiến thức ứng viên AI mới tạo (PPC Candidates)
                  </h2>
                  <Badge
                    variant='outline'
                    className='border-amber-200 bg-amber-50 text-[11px] text-amber-800'
                  >
                    provenance: ppc_candidate
                  </Badge>
                </div>
                <span className='text-xs text-slate-500'>
                  Số lượng:{' '}
                  <strong>
                    {candidateList !== null
                      ? candidateList.length
                      : 'Chưa có dữ liệu kiểm chứng'}
                  </strong>
                </span>
              </div>

              <div className='rounded-md border border-slate-200 bg-slate-50 px-3 py-1.5 text-[11px] text-slate-600'>
                Ứng viên do tác vụ PPC riêng tạo ra (chưa cộng vào kho Local đã
                tiếp nhận). Chỉ được đưa vào kho sử dụng sau khi Owner đọc{' '}
                <code className='font-mono'>EXPERIENCE.md</code> và xác nhận đúng
                SHA-256.
              </div>

              {isLoading ? (
                <div className='rounded-md border border-slate-200 px-3 py-3 text-center text-xs text-slate-500'>
                  Đang tải danh sách ứng viên PPC...
                </div>
              ) : candidateList === null ? (
                <div className='rounded-md border border-amber-200 bg-amber-50/70 px-3 py-2 text-xs text-amber-900'>
                  Chưa có dữ liệu kiểm chứng{' '}
                  <code className='font-mono'>candidate_experience_entries</code>{' '}
                  từ Core <code className='font-mono'>/api/admin/harness</code>.
                </div>
              ) : candidateList.length === 0 ? (
                <div className='rounded-md border border-dashed border-slate-200 px-3 py-3 text-center text-xs text-slate-500'>
                  Chưa có ứng viên PPC nào (0).
                </div>
              ) : (
                <div className='divide-y divide-slate-200 rounded-md border border-slate-200'>
                  {candidateList.map((cand) => {
                    const isOpen = expandedCandidateId === cand.task_id
                    const isLowConf =
                      typeof cand.confidence === 'string' &&
                      cand.confidence.toLowerCase().startsWith('low')
                    const st = cand.review_status
                    const canAccept = st === 'pending_review'
                    const canReject = st === 'pending_review'
                    const condDisplay =
                      cand.conditions ?? cand.applicable_conditions ?? null
                    return (
                      <div key={cand.task_id} className='px-3 py-3'>
                        <div className='flex flex-col gap-2 sm:flex-row sm:items-start sm:justify-between'>
                          <div className='min-w-0 flex-1 space-y-1'>
                            <div className='flex flex-wrap items-center gap-1.5'>
                              <span className='break-all font-mono text-xs font-semibold text-slate-900'>
                                {cand.task_id}
                              </span>
                              <Badge
                                variant='outline'
                                className={
                                  st === 'accepted' || st === 'admitted'
                                    ? 'border-emerald-200 bg-emerald-50 text-[10px] text-emerald-700'
                                    : st === 'rejected'
                                      ? 'border-rose-200 bg-rose-50 text-[10px] text-rose-700'
                                      : st === 'pending_review'
                                        ? 'border-amber-200 bg-amber-50 text-[10px] text-amber-800'
                                        : 'border-slate-200 bg-slate-50 text-[10px] text-slate-600'
                                }
                              >
                                {st === 'accepted' || st === 'admitted'
                                  ? 'Đã tiếp nhận'
                                  : st === 'rejected'
                                    ? 'Đã từ chối'
                                    : st === 'pending_review'
                                      ? 'Chờ duyệt'
                                      : st === 'incomplete'
                                        ? 'Chưa hoàn chỉnh'
                                        : 'Chưa có dữ liệu kiểm chứng'}
                              </Badge>
                              {cand.confidence !== null &&
                                cand.confidence !== undefined && (
                                  <Badge
                                    variant='outline'
                                    className={
                                      isLowConf
                                        ? 'border-rose-200 bg-rose-50 text-[10px] text-rose-700'
                                        : 'border-slate-200 bg-slate-50 text-[10px] text-slate-600'
                                    }
                                  >
                                    Độ tin cậy: {String(cand.confidence)}
                                  </Badge>
                                )}
                              {typeof cand.bytes === 'number' && (
                                <span className='text-[11px] text-slate-400'>
                                  {cand.bytes.toLocaleString('vi-VN')} B
                                </span>
                              )}
                            </div>

                            {cand.cue && (
                              <p className='text-xs text-slate-700'>
                                <strong>Cue:</strong> {cand.cue}
                              </p>
                            )}
                            {cand.lesson && (
                              <p className='text-xs text-slate-700'>
                                <strong>Bài học:</strong> {cand.lesson}
                              </p>
                            )}
                            <p className='text-[11px] text-slate-600'>
                              <strong>Điều kiện áp dụng:</strong>{' '}
                              {condDisplay ?? 'Chưa có dữ liệu kiểm chứng'}
                            </p>
                            {cand.limitations && (
                              <p className='text-[11px] text-slate-600'>
                                <strong>Hạn chế:</strong> {cand.limitations}
                              </p>
                            )}
                            {cand.evidence && (
                              <p className='text-[11px] text-slate-600'>
                                <strong>Bằng chứng:</strong> {cand.evidence}
                              </p>
                            )}

                            <div className='flex flex-wrap gap-x-3 gap-y-0.5 font-mono text-[11px] text-slate-400'>
                              <span className='break-all'>{cand.rel_path}</span>
                              {cand.sha256 && (
                                <span>sha256: {cand.sha256.slice(0, 12)}</span>
                              )}
                              {cand.version && <span>v: {cand.version}</span>}
                              {cand.run_id && <span>run: {cand.run_id}</span>}
                            </div>
                          </div>

                          <div className='flex shrink-0 flex-wrap items-center gap-1.5'>
                            <button
                              type='button'
                              onClick={() =>
                                setExpandedCandidateId(
                                  isOpen ? null : cand.task_id
                                )
                              }
                              className='inline-flex items-center gap-1 rounded border border-slate-200 bg-slate-50 px-2 py-1 text-[11px] text-slate-700 hover:bg-slate-100'
                            >
                              {isOpen ? (
                                <ChevronDown className='size-3' />
                              ) : (
                                <ChevronRight className='size-3' />
                              )}
                              <span>EXPERIENCE.md</span>
                            </button>
                            <Button
                              type='button'
                              size='sm'
                              variant='outline'
                              className='h-7 border-emerald-200 bg-emerald-50 px-2 text-[11px] text-emerald-700 hover:bg-emerald-100'
                              disabled={!canAccept || reviewBusy}
                              onClick={() => openReviewDialog(cand, 'accept')}
                            >
                              <Check className='mr-1 size-3' />
                              Tiếp nhận
                            </Button>
                            <Button
                              type='button'
                              size='sm'
                              variant='outline'
                              className='h-7 border-rose-200 bg-rose-50 px-2 text-[11px] text-rose-700 hover:bg-rose-100'
                              disabled={!canReject || reviewBusy}
                              onClick={() => openReviewDialog(cand, 'reject')}
                            >
                              <X className='mr-1 size-3' />
                              Từ chối
                            </Button>
                          </div>
                        </div>

                        {isOpen && (
                          <HarnessFileMarkdownPanel
                            relPath={cand.rel_path}
                            label={cand.rel_path}
                            onLoaded={(info) => {
                              if (info.sha256) {
                                setViewedSnapshots((prev) => {
                                  const existing = prev[cand.task_id]
                                  if (existing?.sha256 === info.sha256)
                                    return prev
                                  return {
                                    ...prev,
                                    [cand.task_id]: {
                                      content: info.content,
                                      sha256: info.sha256!,
                                    },
                                  }
                                })
                              }
                            }}
                          />
                        )}
                      </div>
                    )
                  })}
                </div>
              )}

              {/* Chạy PPC thủ công theo task riêng (candidate_only, không replay chat) */}
              <div className='mt-3 space-y-2 rounded-md border border-slate-200 bg-slate-50/70 p-3'>
                <div className='flex flex-wrap items-center justify-between gap-2'>
                  <div className='flex items-center gap-1.5 text-xs font-semibold text-slate-800'>
                    <Play className='size-3.5 text-sky-600' />
                    <span>Chạy PPC thủ công theo tác vụ riêng (Candidate-only · k=1)</span>
                  </div>
                  <div className='flex flex-wrap items-center gap-1.5'>
                    <span className='text-[11px] text-slate-500'>
                      Slots:{' '}
                      {data?.strata_slots && data.strata_slots.status !== 'unknown'
                        ? `running ${data.strata_slots.running ?? '?'} / queued ${data.strata_slots.queued ?? '?'} / available ${data.strata_slots.available ?? '?'}${data.strata_slots.parallel !== null && data.strata_slots.parallel !== undefined ? ` (P=${data.strata_slots.parallel})` : ''}`
                        : 'Chưa có dữ liệu kiểm chứng'}
                    </span>
                    <Badge
                      variant='outline'
                      className={
                        data?.ppc_state?.running
                          ? 'border-sky-200 bg-sky-50 text-[10px] text-sky-700'
                          : data?.ppc_state?.status === 'queued'
                            ? 'border-amber-200 bg-amber-50 text-[10px] text-amber-800'
                            : data?.ppc_state?.status === 'SLOTS_BUSY' ||
                                data?.ppc_state?.status === 'HOLD' ||
                                data?.ppc_state?.status === 'deferred'
                              ? 'border-amber-200 bg-amber-50 text-[10px] text-amber-800'
                              : 'border-slate-200 bg-white text-[10px] text-slate-600'
                      }
                    >
                      {data?.ppc_state?.running
                        ? `Đang chạy${data.ppc_state.active_task_id ? `: ${data.ppc_state.active_task_id}` : ''}`
                        : data?.ppc_state?.status === 'queued'
                          ? 'Đang chờ hàng đợi'
                          : data?.ppc_state?.status === 'SLOTS_BUSY' ||
                              data?.ppc_state?.status === 'HOLD' ||
                              data?.ppc_state?.status === 'deferred'
                            ? `Tạm hoãn (${data.ppc_state.status})`
                            : engineMode}
                    </Badge>
                  </div>
                </div>

                {trackedTaskId && (
                  <div className='flex flex-wrap items-center justify-between gap-2 rounded border border-slate-200 bg-white px-2.5 py-1.5 text-[11px] text-slate-700'>
                    <span>
                      Theo dõi Task ID: <code className='font-mono font-semibold'>{trackedTaskId}</code>
                      {' · '}
                      {data?.ppc_state?.running && data.ppc_state.active_task_id === trackedTaskId
                        ? 'Đang chạy trên máy chủ'
                        : candidateList?.some((c) => c.task_id === trackedTaskId)
                          ? 'Đã có ứng viên trong danh sách'
                          : data?.ppc_state?.last_result?.task_id === trackedTaskId
                            ? `Trạng thái: ${data.ppc_state.last_result.status ?? (data.ppc_state.last_result.ok ? 'Thành công' : 'Thất bại')}`
                            : 'Chưa có kết quả mới (không tự gửi lại)'}
                    </span>
                    <button
                      type='button'
                      onClick={() => void refetchHarness()}
                      className='rounded border border-slate-200 bg-slate-50 px-2 py-0.5 text-[10px] font-medium text-slate-700 hover:bg-slate-100'
                    >
                      Kiểm tra lại trạng thái
                    </button>
                  </div>
                )}

                <p className='text-[11px] text-slate-500'>
                  {data?.reflection_status?.live_session_reflect === 'unavailable'
                    ? 'Lưu ý Native Harness²: PPC chạy tác vụ Lab độc lập (k=1) để sinh ứng viên, không replay hội thoại cũ. (Automatic Reflection từ phiên chat được quản lý riêng bên dưới).'
                    : 'Manual PPC chạy tác vụ Lab độc lập để sinh ứng viên, không tự động tiếp nhận vào kho Live.'}
                </p>

                {data?.ppc_state?.last_result && (
                  <div
                    className={`rounded border px-2.5 py-1.5 text-[11px] ${
                      data.ppc_state.last_result.ok
                        ? 'border-emerald-200 bg-emerald-50 text-emerald-800'
                        : 'border-amber-200 bg-amber-50 text-amber-900'
                    }`}
                  >
                    <div className='font-medium'>
                      Kết quả PPC gần nhất:{' '}
                      {data.ppc_state.last_result.status ||
                        (data.ppc_state.last_result.ok ? 'OK' : 'FAILED')}
                      {data.ppc_state.last_result.task_id
                        ? ` · ${data.ppc_state.last_result.task_id}`
                        : ''}
                      {data.ppc_state.last_result.error_code
                        ? ` (${data.ppc_state.last_result.error_code})`
                        : ''}
                    </div>
                    {(data.ppc_state.last_result.error ||
                      data.ppc_state.last_result.summary) && (
                      <div className='mt-0.5 font-mono text-[10px]'>
                        {data.ppc_state.last_result.error ||
                          data.ppc_state.last_result.summary}
                      </div>
                    )}
                  </div>
                )}

                <div className='grid grid-cols-1 gap-2 sm:grid-cols-[220px_1fr]'>
                  <Input
                    value={ppcTaskId}
                    onChange={(e) => setPpcTaskId(e.target.value)}
                    placeholder='Mã task (vd: lab_pg_check_01)'
                    disabled={isPpcRunning}
                    className='h-8 bg-white font-mono text-xs'
                  />
                  <Textarea
                    value={ppcPrompt}
                    onChange={(e) => setPpcPrompt(e.target.value)}
                    placeholder='Mô tả nhiệm vụ Lab mới cho PPC tạo ứng viên...'
                    disabled={isPpcRunning}
                    rows={2}
                    className='min-h-8 bg-white text-xs'
                  />
                </div>

                {ppcRunError && (
                  <div className='flex items-start gap-1.5 rounded border border-rose-200 bg-rose-50 px-2.5 py-1.5 text-[11px] text-rose-700'>
                    <AlertCircle className='mt-0.5 size-3.5 shrink-0' />
                    <span>{ppcRunError}</span>
                  </div>
                )}
                {ppcRunNotice && (
                  <div className='rounded border border-sky-200 bg-sky-50 px-2.5 py-1.5 text-[11px] text-sky-800'>
                    {ppcRunNotice}
                  </div>
                )}

                <div className='flex justify-end'>
                  <Button
                    type='button'
                    size='sm'
                    disabled={
                      isPpcRunning || !ppcTaskId.trim() || !ppcPrompt.trim()
                    }
                    onClick={() => void handleRunManualPpc()}
                    className='h-8 text-xs'
                  >
                    {isPpcRunning ? (
                      <>
                        <Loader2 className='mr-1.5 size-3.5 animate-spin' />
                        Đang chạy PPC...
                      </>
                    ) : (
                      <>
                        <Play className='mr-1.5 size-3.5' />
                        Chạy PPC tạo ứng viên
                      </>
                    )}
                  </Button>
                </div>
              </div>
            </div>

            {/* Trạng thái & Ứng viên Auto-Learning (Core /api/learning/status & /candidates) */}
            <div className='mt-4 space-y-3 rounded-lg border border-slate-200 bg-white p-4'>
              <div className='flex flex-wrap items-center justify-between gap-2'>
                <div>
                  <h3 className='text-sm font-semibold text-slate-900'>
                    Trạng thái Auto-Learning &amp; Vòng đời Ứng viên (Core)
                  </h3>
                  <p className='text-xs text-slate-500'>
                    Dữ liệu trực tiếp từ{' '}
                    <code className='font-mono'>/api/learning/status</code> và{' '}
                    <code className='font-mono'>/api/learning/candidates</code>.{' '}
                    Phân biệt rõ hợp lệ schema (<code className='font-mono'>SCHEMA_VALID</code>) với đã kiểm chứng tri thức (<code className='font-mono'>KNOWLEDGE_VERIFIED</code>).
                  </p>
                </div>
                <Button
                  type='button'
                  variant='outline'
                  size='sm'
                  className='h-7 text-xs'
                  onClick={() => {
                    void refetchLearningStatus()
                    void refetchLearningCandidates()
                  }}
                >
                  Làm mới Learning
                </Button>
              </div>

              {isLearningStatusLoading ? (
                <div className='rounded-md border border-slate-200 px-3 py-2 text-xs text-slate-500'>
                  Đang tải trạng thái Auto-Learning từ Core...
                </div>
              ) : !learningStatus ? (
                <div className='rounded-md border border-slate-200 bg-slate-50 px-3 py-2 text-xs text-slate-600'>
                  Chưa có dữ liệu từ <code className='font-mono'>/api/learning/status</code> (chế độ Mock hoặc chưa kết nối Core).
                </div>
              ) : !learningStatus.ok ? (
                <div className='rounded-md border border-rose-200 bg-rose-50 px-3 py-2 text-xs text-rose-700'>
                  Không thể đọc <code className='font-mono'>/api/learning/status</code>
                  {learningStatus.http_status ? ` (HTTP ${learningStatus.http_status})` : ''}
                  {learningStatus.error ? `: ${learningStatus.error}` : ''}
                </div>
              ) : (
                <div className='space-y-2.5'>
                  <div className='flex flex-wrap gap-1.5 text-[11px]'>
                    <Badge
                      variant='outline'
                      className={
                        learningStatus.auto_reflection_enabled === true
                          ? 'border-emerald-200 bg-emerald-50 text-emerald-700'
                          : 'border-slate-200 bg-slate-50 text-slate-700'
                      }
                    >
                      Automatic Reflection:{' '}
                      <span className='ml-1 font-mono font-semibold'>
                        {learningStatus.auto_reflection_enabled === undefined
                          ? 'UNKNOWN'
                          : String(learningStatus.auto_reflection_enabled)}
                      </span>
                    </Badge>
                    <Badge
                      variant='outline'
                      className={
                        learningStatus.auto_admit_enabled === true
                          ? 'border-emerald-200 bg-emerald-50 text-emerald-700'
                          : 'border-slate-200 bg-slate-50 text-slate-700'
                      }
                    >
                      Automatic Admission:{' '}
                      <span className='ml-1 font-mono font-semibold'>
                        {learningStatus.auto_admit_enabled === undefined
                          ? 'UNKNOWN'
                          : String(learningStatus.auto_admit_enabled)}
                      </span>
                    </Badge>
                    <Badge variant='outline' className='border-slate-200 bg-slate-50 text-slate-700'>
                      Teacher MCP:{' '}
                      <span className='ml-1 font-mono font-semibold'>
                        {learningStatus.teacher_mcp_enabled === undefined
                          ? 'UNKNOWN'
                          : String(learningStatus.teacher_mcp_enabled)}
                      </span>
                    </Badge>
                    <Badge variant='outline' className='border-slate-200 bg-slate-50 text-slate-700'>
                      model_driven:{' '}
                      <span className='ml-1 font-mono font-semibold'>
                        {String(learningStatus.model_driven ?? 'unknown')}
                      </span>
                    </Badge>
                    <Badge variant='outline' className='border-slate-200 bg-slate-50 text-slate-700'>
                      requires_owner_admission:{' '}
                      <span className='ml-1 font-mono font-semibold'>
                        {String(learningStatus.requires_owner_admission ?? 'unknown')}
                      </span>
                    </Badge>
                    {learningStatus.last_watcher_error ? (
                      <Badge variant='outline' className='border-rose-200 bg-rose-50 text-rose-700'>
                        watcher_error: {learningStatus.last_watcher_error}
                      </Badge>
                    ) : (
                      <Badge variant='outline' className='border-emerald-200 bg-emerald-50 text-emerald-700'>
                        last_watcher_error: null
                      </Badge>
                    )}
                  </div>

                  <WatcherProgressBar
                    wp={
                      learningStatus.watcher_progress ??
                      data?.automatic_learning?.watcher_progress
                    }
                    recoveryRequired={learningStatus.recovery_required}
                    recoveryError={learningStatus.recovery_error}
                    lastError={learningStatus.last_watcher_error}
                    lastRegistrySyncError={learningStatus.last_registry_sync_error}
                    perSessionErrors={learningStatus.per_session_errors}
                  />

                  {learningStatus.counts_by_lifecycle_state && (
                    <div className='flex flex-wrap items-center gap-1.5 rounded-md border border-slate-200 bg-slate-50/70 px-3 py-2 text-[11px]'>
                      <span className='font-medium text-slate-700'>
                        Phân bổ vòng đời ({learningStatus.total_candidates ?? 0} ứng viên):
                      </span>
                      {Object.entries(learningStatus.counts_by_lifecycle_state).map(
                        ([stateKey, count]) => {
                          const badge = getLifecycleBadge(stateKey)
                          return (
                            <Badge
                              key={stateKey}
                              variant='outline'
                              className={`text-[10px] ${badge.className}`}
                            >
                              {stateKey}: {count}
                            </Badge>
                          )
                        }
                      )}
                    </div>
                  )}

                  {/* Tóm tắt Retrieval & Application (/api/learning/retrieval-evidence) */}
                  <div className='space-y-1.5 rounded-md border border-slate-200 bg-slate-50/70 px-3 py-2 text-[11px]'>
                    <div className='flex flex-wrap items-center justify-between gap-2'>
                      <span className='font-medium text-slate-700'>
                        Truy xuất &amp; Vận dụng gần đây (/api/learning/retrieval-evidence):
                      </span>
                      <div className='flex items-center gap-2'>
                        <span className='text-[10px] text-slate-500'>
                          Assessments: {learningStatus.application_assessments_count ?? 'UNKNOWN'}
                        </span>
                        <button
                          type='button'
                          onClick={() => void refetchLearningRetrieval()}
                          className='rounded border border-slate-200 bg-white px-2 py-0.5 text-[10px] text-slate-600 hover:bg-slate-100'
                        >
                          Làm mới
                        </button>
                      </div>
                    </div>
                    {!learningRetrievalResp ? (
                      <div className='text-[10px] text-slate-500'>
                        Chưa có dữ liệu kiểm chứng từ /api/learning/retrieval-evidence.
                      </div>
                    ) : !learningRetrievalResp.ok ? (
                      <div className='text-[10px] text-rose-700'>
                        Lỗi đọc /api/learning/retrieval-evidence
                        {learningRetrievalResp.http_status
                          ? ` (HTTP ${learningRetrievalResp.http_status})`
                          : ''}
                      </div>
                    ) : learningRetrievalResp.items.length === 0 ? (
                      <div className='text-[10px] text-slate-500'>
                        Chưa ghi nhận lượt truy xuất/vận dụng nào (0).
                      </div>
                    ) : (
                      <div className='space-y-1'>
                        {learningRetrievalResp.items.slice(0, 3).map((item, idx) => (
                          <div
                            key={`${item.session_id}-${item.msg_id ?? idx}-${item.filePath}`}
                            className='flex flex-wrap items-center justify-between gap-2 rounded border border-slate-200 bg-white px-2 py-1 text-[10px]'
                          >
                            <span className='min-w-0 flex-1 truncate font-mono text-slate-700'>
                              {item.session_title || item.session_id} · {item.filePath}
                            </span>
                            <div className='flex flex-wrap items-center gap-1'>
                              <Badge variant='outline' className='border-sky-200 bg-sky-50 text-[9px] text-sky-700'>
                                Truy xuất: {item.retrieval_status || 'UNKNOWN'}
                              </Badge>
                              <Badge variant='outline' className='border-slate-200 bg-slate-100 text-[9px] text-slate-600'>
                                Vận dụng: {item.application_status || 'UNKNOWN'}
                              </Badge>
                            </div>
                          </div>
                        ))}
                      </div>
                    )}
                  </div>
                </div>
              )}

              {isLearningCandidatesLoading ? (
                <div className='rounded-md border border-slate-200 px-3 py-2 text-xs text-slate-500'>
                  Đang tải danh sách ứng viên Auto-Learning...
                </div>
              ) : learningCandidatesResp && !learningCandidatesResp.ok ? (
                <div className='rounded-md border border-rose-200 bg-rose-50 px-3 py-2 text-xs text-rose-700'>
                  Không thể đọc <code className='font-mono'>/api/learning/candidates</code>
                  {learningCandidatesResp.http_status
                    ? ` (HTTP ${learningCandidatesResp.http_status})`
                    : ''}
                  {learningCandidatesResp.error ? `: ${learningCandidatesResp.error}` : ''}
                </div>
              ) : learningCandidatesResp && learningCandidatesResp.candidates.length > 0 ? (
                <div className='divide-y divide-slate-200 rounded-md border border-slate-200'>
                  {learningCandidatesResp.candidates.map(
                    (cand: LearningCandidateEntry) => {
                      const badge = getLifecycleBadge(cand.lifecycle_state)
                      const isExpanded =
                        expandedLearningCandidateId === cand.candidate_id
                      return (
                        <div key={cand.candidate_id} className='px-3 py-2.5'>
                          <div className='flex flex-wrap items-start justify-between gap-2'>
                            <div className='min-w-0 flex-1 space-y-1'>
                              <div className='flex flex-wrap items-center gap-1.5'>
                                <span className='font-mono text-xs font-semibold text-slate-900'>
                                  {cand.candidate_id}
                                </span>
                                <Badge
                                  variant='outline'
                                  className={`text-[10px] ${badge.className}`}
                                >
                                  {badge.label}
                                </Badge>
                                {cand.knowledge_verified === true ? (
                                  <Badge
                                    variant='outline'
                                    className='border-emerald-200 bg-emerald-50 text-[10px] text-emerald-700'
                                  >
                                    knowledge_verified: true
                                  </Badge>
                                ) : (
                                  <Badge
                                    variant='outline'
                                    className='border-amber-200 bg-amber-50 text-[10px] text-amber-800'
                                  >
                                    knowledge_verified: {String(cand.knowledge_verified ?? false)}
                                  </Badge>
                                )}
                                <Badge
                                  variant='outline'
                                  className={
                                    cand.admission_status === 'ADMITTED' ||
                                    cand.admission_status === 'AUTO_ADMITTED'
                                      ? 'border-emerald-200 bg-emerald-50 text-[10px] text-emerald-700'
                                      : 'border-slate-200 bg-slate-50 text-[10px] text-slate-600'
                                  }
                                >
                                  admission_status: {cand.admission_status || 'UNKNOWN'}
                                </Badge>
                                {(() => {
                                  const provBadge = getProvenanceScopeBadge(
                                    cand.provenance_scope,
                                    cand.evaluation_scope
                                  )
                                  return (
                                    <Badge
                                      variant='outline'
                                      className={`text-[10px] ${provBadge.className}`}
                                    >
                                      {provBadge.label}
                                    </Badge>
                                  )
                                })()}
                                {cand.version !== undefined && (
                                  <span className='font-mono text-[10px] text-slate-500'>
                                    v{cand.version}
                                  </span>
                                )}
                              </div>
                              <div className='flex flex-wrap items-center gap-x-3 gap-y-0.5 text-[11px] text-slate-600'>
                                {cand.session_id && (
                                  <span>
                                    Nguồn:{' '}
                                    <code className='font-mono text-slate-800'>
                                      {cand.session_id}
                                    </code>
                                    {cand.session_title ? ` (${cand.session_title})` : ''}
                                  </span>
                                )}
                                {cand.provenance?.source_type && (
                                  <span>
                                    Provenance:{' '}
                                    <code className='font-mono'>
                                      {cand.provenance.source_type}
                                    </code>
                                  </span>
                                )}
                                {cand.sha256 && (
                                  <span title={cand.sha256}>
                                    SHA-256:{' '}
                                    <code className='font-mono'>
                                      {cand.sha256.slice(0, 12)}…
                                    </code>
                                  </span>
                                )}
                              </div>
                              {cand.cue && (
                                <p className='text-xs text-slate-700'>{cand.cue}</p>
                              )}
                            </div>
                            <Button
                              type='button'
                              variant='ghost'
                              size='sm'
                              className='h-7 shrink-0 text-[11px] text-slate-600'
                              onClick={() =>
                                setExpandedLearningCandidateId(
                                  isExpanded ? null : cand.candidate_id
                                )
                              }
                            >
                              {isExpanded ? 'Thu gọn' : 'Chi tiết'}
                            </Button>
                          </div>

                          {isExpanded && (
                            <div className='mt-2 space-y-2 rounded border border-slate-200 bg-slate-50 p-2.5 text-[11px] text-slate-700'>
                              {cand.generalized_lesson && (
                                <div>
                                  <span className='font-semibold text-slate-900'>
                                    Bài học tổng quát:{' '}
                                  </span>
                                  <span>{cand.generalized_lesson}</span>
                                </div>
                              )}
                              {cand.applicability_conditions &&
                                cand.applicability_conditions.length > 0 && (
                                  <div>
                                    <div className='font-semibold text-slate-900'>
                                      Điều kiện áp dụng:
                                    </div>
                                    <ul className='ml-4 list-disc space-y-0.5'>
                                      {cand.applicability_conditions.map((c, idx) => (
                                        <li key={idx}>{c}</li>
                                      ))}
                                    </ul>
                                  </div>
                                )}
                              {cand.evidence_citations &&
                                cand.evidence_citations.length > 0 && (
                                  <div>
                                    <div className='font-semibold text-slate-900'>
                                      Bằng chứng trích dẫn:
                                    </div>
                                    <ul className='ml-4 list-disc space-y-0.5 font-mono text-[10px]'>
                                      {cand.evidence_citations.map((ev, idx) => (
                                        <li key={idx}>{ev}</li>
                                      ))}
                                    </ul>
                                  </div>
                                )}
                              <div className='flex flex-wrap gap-x-4 gap-y-1 border-t border-slate-200 pt-1.5 text-[10px] text-slate-600'>
                                <span>
                                  schema_valid: <code>{String(cand.schema_valid ?? 'unknown')}</code>
                                </span>
                                {cand.validation_reason && (
                                  <span>validation_reason: {cand.validation_reason}</span>
                                )}
                                {cand.verification_reason && (
                                  <span>verification_reason: {cand.verification_reason}</span>
                                )}
                                {cand.stale_reason && (
                                  <span className='text-amber-800'>
                                    stale_reason: {cand.stale_reason}
                                  </span>
                                )}
                                {cand.provenance?.raw_trace_sha256 && (
                                  <span>
                                    raw_trace_sha256:{' '}
                                    <code>{cand.provenance.raw_trace_sha256.slice(0, 12)}…</code>
                                  </span>
                                )}
                              </div>
                            </div>
                          )}
                        </div>
                      )
                    }
                  )}
                </div>
              ) : null}
            </div>

            {/* Tách biệt rạch ròi Teacher Candidate Dossiers (K1) với Native Local Learned */}
            <div className='mt-4 space-y-3 rounded-lg border border-slate-200 bg-white p-4'>
              <div className='flex flex-wrap items-center justify-between gap-2'>
                <div className='flex items-center gap-2'>
                  <Sparkles className='size-4 shrink-0 text-sky-600' />
                  <h2 className='text-sm font-semibold text-slate-900'>
                    Hồ sơ ứng viên từ Teacher (Teacher Candidate Dossiers)
                  </h2>
                  <Badge
                    variant='outline'
                    className='border-sky-200 bg-sky-50 text-[11px] text-sky-700'
                  >
                    provenance: teacher_candidate
                  </Badge>
                </div>
                <span className='text-xs text-slate-500'>
                  Số lượng:{' '}
                  <strong>
                    {typeof data?.teacher_experiences?.count === 'number'
                      ? data.teacher_experiences.count
                      : 'Chưa có dữ liệu kiểm chứng'}
                  </strong>
                </span>
              </div>

              <div className='rounded-md border border-slate-200 bg-slate-50 px-3 py-1.5 text-[11px] text-slate-600'>
                Phân tách nguồn gốc: Đây là hồ sơ tham khảo từ Teacher (K1),{' '}
                <strong>không phải</strong> kinh nghiệm AI Local tự học (
                <code className='font-mono'>local_learned</code>). Tệp tồn tại ≠
                Đã truy xuất ≠ Đã vận dụng.
              </div>

              {!data?.teacher_experiences ? (
                <div className='rounded-md border border-amber-200 bg-amber-50/70 px-3 py-2 text-xs text-amber-900'>
                  Chưa có dữ liệu kiểm chứng{' '}
                  <code className='font-mono'>teacher_experiences</code> từ Core{' '}
                  <code className='font-mono'>/api/admin/harness</code>.
                </div>
              ) : (
                <>
                  <div className='flex flex-wrap items-center gap-2'>
                    <div className='relative min-w-[200px] flex-1'>
                      <Search className='pointer-events-none absolute top-2.5 left-2.5 size-3.5 text-slate-400' />
                      <Input
                        value={teacherSearch}
                        onChange={(e) => {
                          setTeacherSearch(e.target.value)
                          setTeacherLimit(12)
                        }}
                        placeholder='Tìm theo mã EXP, chủ đề, đường dẫn...'
                        className='h-8 pl-8 text-xs'
                      />
                    </div>
                    <div className='flex flex-wrap gap-1'>
                      {['ALL', ...teacherDomains].map((dom) => (
                        <button
                          key={dom}
                          type='button'
                          onClick={() => {
                            setTeacherDomain(dom)
                            setTeacherLimit(12)
                          }}
                          className={`rounded border px-2.5 py-1 text-[11px] font-medium ${
                            teacherDomain === dom
                              ? 'border-slate-900 bg-slate-900 text-white'
                              : 'border-slate-200 bg-white text-slate-700 hover:bg-slate-50'
                          }`}
                        >
                          {dom === 'ALL' ? 'Tất cả nhóm' : dom}
                        </button>
                      ))}
                    </div>
                  </div>

                  {filteredTeacher.length === 0 ? (
                    <div className='py-4 text-center text-xs text-slate-500'>
                      Không có hồ sơ Teacher nào khớp bộ lọc.
                    </div>
                  ) : (
                    <div className='divide-y divide-slate-200 rounded-md border border-slate-200'>
                      {filteredTeacher.slice(0, teacherLimit).map((entry) => {
                        const isOpen = expandedTeacherId === entry.id
                        return (
                          <div key={entry.id} className='px-3 py-2.5'>
                            <div className='flex flex-wrap items-center justify-between gap-2'>
                              <div className='min-w-0 flex-1 space-y-0.5'>
                                <div className='flex flex-wrap items-center gap-1.5'>
                                  <span className='font-mono text-xs font-medium text-slate-900'>
                                    {entry.title || entry.id}
                                  </span>
                                  {entry.domain && (
                                    <Badge
                                      variant='outline'
                                      className='border-slate-200 bg-slate-50 text-[10px] text-slate-600'
                                    >
                                      {entry.domain}
                                    </Badge>
                                  )}
                                  {typeof entry.bytes === 'number' && (
                                    <span className='text-[11px] text-slate-400'>
                                      {entry.bytes.toLocaleString('vi-VN')} B
                                    </span>
                                  )}
                                </div>
                                {entry.cue && (
                                  <p className='text-xs text-slate-600'>
                                    {entry.cue}
                                  </p>
                                )}
                                <div className='truncate font-mono text-[11px] text-slate-400'>
                                  {entry.rel_path}
                                </div>
                              </div>
                              <button
                                type='button'
                                onClick={() =>
                                  setExpandedTeacherId(isOpen ? null : entry.id)
                                }
                                className='inline-flex shrink-0 items-center gap-1 rounded border border-slate-200 bg-slate-50 px-2 py-0.5 text-[11px] text-slate-700 hover:bg-slate-100'
                              >
                                {isOpen ? (
                                  <ChevronDown className='size-3' />
                                ) : (
                                  <ChevronRight className='size-3' />
                                )}
                                <span>Xem Markdown</span>
                              </button>
                            </div>
                            {isOpen && (
                              <HarnessFileMarkdownPanel
                                relPath={entry.rel_path}
                                label={entry.rel_path}
                              />
                            )}
                          </div>
                        )
                      })}
                    </div>
                  )}

                  {filteredTeacher.length > teacherLimit && (
                    <button
                      type='button'
                      onClick={() => setTeacherLimit((n) => n + 12)}
                      className='w-full rounded-md border border-slate-200 bg-slate-50 py-1.5 text-xs font-medium text-slate-700 hover:bg-slate-100'
                    >
                      Xem thêm ({filteredTeacher.length - teacherLimit} hồ sơ
                      còn lại)
                    </button>
                  )}
                </>
              )}
            </div>

            {/* V5: Script Library (/api/learning/scripts) */}
            <div className='space-y-3 rounded-lg border border-slate-200 bg-white p-4'>
              <div className='flex flex-wrap items-center justify-between gap-2'>
                <div>
                  <h3 className='text-sm font-semibold text-slate-900'>
                    Kho Script đã xác minh (Script Library ·{' '}
                    {learningScriptsResp?.ok
                      ? learningScriptsResp.scripts.length
                      : learningStatus?.scripts_count ?? 'UNKNOWN'}
                    )
                  </h3>
                  <p className='text-xs text-slate-500'>
                    Dữ liệu read-only từ <code className='font-mono'>/api/learning/scripts</code> — phân biệt rõ VALIDATED với UNVERIFIED / STALE / MISSING.
                  </p>
                </div>
                <Button
                  type='button'
                  size='sm'
                  variant='outline'
                  onClick={() => void refetchLearningScripts()}
                >
                  Làm mới
                </Button>
              </div>

              {isLearningScriptsLoading ? (
                <div className='text-xs text-slate-500'>Đang tải danh sách Script...</div>
              ) : !learningScriptsResp || !learningScriptsResp.ok ? (
                <div className='rounded-md border border-amber-200 bg-amber-50 px-3 py-2 text-xs text-amber-800'>
                  Không khả dụng / lỗi tải <code className='font-mono'>/api/learning/scripts</code>:{' '}
                  {learningScriptsResp?.error ?? 'Chưa có dữ liệu từ Backend (UNKNOWN)'}
                </div>
              ) : learningScriptsResp.scripts.length === 0 ? (
                <div className='rounded-md border border-slate-200 bg-slate-50 px-3 py-2 text-xs text-slate-500'>
                  Chưa có script nào được ghi nhận trong Script Library (0 mục).
                </div>
              ) : (
                <div className='space-y-2'>
                  {learningScriptsResp.scripts.map((sc, idx) => {
                    const st = (sc.effective_status ?? sc.status ?? 'UNVERIFIED').toUpperCase()
                    const isValidated = st === 'VALIDATED'
                    const badgeCls = isValidated
                      ? 'border-emerald-200 bg-emerald-50 text-emerald-700'
                      : st === 'STALE_HASH_MISMATCH' || st === 'STALE' || st === 'MISSING'
                        ? 'border-amber-200 bg-amber-50 text-amber-800'
                        : 'border-slate-200 bg-slate-100 text-slate-700'
                    const testPassed = sc.test_evidence?.passed ?? sc.test_passed
                    const exitCode = sc.test_evidence?.exit_code ?? sc.exit_code
                    const evLinks = sc.evidence_links ?? sc.evidence_refs ?? []
                    const traceSession = sc.test_evidence?.trace_binding?.session_id ?? sc.provenance?.source_session_id
                    return (
                      <div
                        key={sc.id ?? sc.script_id ?? sc.path ?? idx}
                        className='space-y-1.5 rounded-md border border-slate-200 bg-slate-50/50 p-3 text-xs'
                      >
                        <div className='flex flex-wrap items-center justify-between gap-2'>
                          <div className='flex flex-wrap items-center gap-1.5'>
                            <span className='font-mono font-semibold text-slate-900'>
                              {sc.title || sc.name || sc.rel_path || sc.path || sc.script_id || sc.id || 'Script'}
                            </span>
                            <Badge variant='outline' className={`text-[10px] ${badgeCls}`}>
                              {st}
                            </Badge>
                            {sc.version !== undefined && sc.version !== null && (
                              <Badge variant='outline' className='border-slate-200 bg-white text-[10px] text-slate-600'>
                                v{String(sc.version)}
                              </Badge>
                            )}
                            {sc.freshness && (
                              <Badge variant='outline' className='border-slate-200 bg-white text-[10px] text-slate-600'>
                                {sc.freshness}
                              </Badge>
                            )}
                          </div>
                          <span className='font-mono text-[10px] text-slate-500'>
                            test_passed: {testPassed === true ? 'true' : testPassed === false ? 'false' : 'UNKNOWN'}
                            {typeof exitCode === 'number' ? ` · exit=${exitCode}` : ''}
                          </span>
                        </div>
                        {sc.description && <p className='text-slate-700'>{sc.description}</p>}
                        <div className='flex flex-wrap gap-x-3 gap-y-0.5 font-mono text-[10px] text-slate-500'>
                          {(sc.path || sc.rel_path) && <span>path: {sc.rel_path ?? sc.path}</span>}
                          {(sc.test_evidence?.executed_artifact_sha256 || sc.executed_sha256 || sc.sha256 || sc.revision) && (
                            <span>sha256: {(sc.test_evidence?.executed_artifact_sha256 ?? sc.executed_sha256 ?? sc.sha256 ?? sc.revision ?? '').slice(0, 16)}…</span>
                          )}
                          {traceSession && <span>session: {traceSession}</span>}
                          {sc.compatibility && (
                            <span>
                              compat:{' '}
                              {typeof sc.compatibility === 'string'
                                ? sc.compatibility
                                : JSON.stringify(sc.compatibility)}
                            </span>
                          )}
                        </div>
                        {evLinks.length > 0 && (
                          <div className='text-[10px] text-slate-600'>
                            Bằng chứng: <span className='font-mono'>{evLinks.join(', ')}</span>
                          </div>
                        )}
                      </div>
                    )
                  })}
                </div>
              )}
            </div>

            {/* V5: Research Library (/api/learning/research) */}
            <div className='space-y-3 rounded-lg border border-slate-200 bg-white p-4'>
              <div className='flex flex-wrap items-center justify-between gap-2'>
                <div>
                  <h3 className='text-sm font-semibold text-slate-900'>
                    Kho Nghiên cứu (Research Library ·{' '}
                    {learningResearchResp?.ok
                      ? learningResearchResp.research.length
                      : learningStatus?.research_notes_count ?? 'UNKNOWN'}
                    )
                  </h3>
                  <p className='text-xs text-slate-500'>
                    Dữ liệu read-only từ <code className='font-mono'>/api/learning/research</code> — nguồn, claims đã kiểm chứng, độ tươi (freshness) và mức độ không chắc chắn.
                  </p>
                </div>
                <Button
                  type='button'
                  size='sm'
                  variant='outline'
                  onClick={() => void refetchLearningResearch()}
                >
                  Làm mới
                </Button>
              </div>

              {isLearningResearchLoading ? (
                <div className='text-xs text-slate-500'>Đang tải danh sách Research...</div>
              ) : !learningResearchResp || !learningResearchResp.ok ? (
                <div className='rounded-md border border-amber-200 bg-amber-50 px-3 py-2 text-xs text-amber-800'>
                  Không khả dụng / lỗi tải <code className='font-mono'>/api/learning/research</code>:{' '}
                  {learningResearchResp?.error ?? 'Chưa có dữ liệu từ Backend (UNKNOWN)'}
                </div>
              ) : learningResearchResp.research.length === 0 ? (
                <div className='rounded-md border border-slate-200 bg-slate-50 px-3 py-2 text-xs text-slate-500'>
                  Chưa có ghi chú nghiên cứu nào trong Research Library (0 mục).
                </div>
              ) : (
                <div className='space-y-2'>
                  {learningResearchResp.research.map((rn, idx) => {
                    // Never infer VERIFIED from freshness_status or claim/source count.
                    const st = (
                      rn.effective_status ??
                      rn.verification_status ??
                      rn.status ??
                      'UNVERIFIED'
                    ).toUpperCase()
                    const isVerified = st === 'VALIDATED' || st === 'VERIFIED'
                    const badgeCls = isVerified
                      ? 'border-emerald-200 bg-emerald-50 text-emerald-700'
                      : st === 'NEEDS_REVALIDATION' || st === 'STALE' || st === 'MISSING'
                        ? 'border-amber-200 bg-amber-50 text-amber-800'
                        : 'border-rose-200 bg-rose-50 text-rose-700'
                    const freshnessLabel = (rn.freshness_status ?? rn.freshness ?? '').toUpperCase()
                    const sources = rn.sources ?? []
                    const claims = rn.verified_claims ?? rn.claims ?? []
                    const evLinks = rn.evidence_links ?? rn.evidence_refs ?? []
                    const traceSid = rn.trace_binding?.session_id ?? rn.source_session_id
                    return (
                      <div
                        key={rn.research_id ?? rn.id ?? rn.note_id ?? rn.title ?? idx}
                        className='space-y-1.5 rounded-md border border-slate-200 bg-slate-50/50 p-3 text-xs'
                      >
                        <div className='flex flex-wrap items-center justify-between gap-2'>
                          <div className='flex flex-wrap items-center gap-1.5'>
                            <span className='font-semibold text-slate-900'>
                              {rn.title || rn.topic || rn.research_id || rn.id || 'Research Note'}
                            </span>
                            <Badge variant='outline' className={`text-[10px] ${badgeCls}`}>
                              {st}
                            </Badge>
                            {freshnessLabel && (
                              <Badge variant='outline' className='border-slate-200 bg-white text-[10px] text-slate-600'>
                                freshness: {freshnessLabel}
                              </Badge>
                            )}
                            {rn.version !== undefined && rn.version !== null && (
                              <Badge variant='outline' className='border-slate-200 bg-white text-[10px] text-slate-600'>
                                v{String(rn.version)}
                              </Badge>
                            )}
                            {typeof rn.freshness_ttl_days === 'number' && (
                              <Badge variant='outline' className='border-slate-200 bg-white text-[10px] text-slate-600'>
                                TTL: {rn.freshness_ttl_days}d
                              </Badge>
                            )}
                          </div>
                          {(rn.sha256 || rn.revision || traceSid) && (
                            <span className='font-mono text-[10px] text-slate-500'>
                              {traceSid ? `${traceSid} · ` : ''}
                              {(rn.sha256 || rn.revision) ? `rev: ${(rn.sha256 ?? rn.revision ?? '').slice(0, 16)}…` : ''}
                            </span>
                          )}
                        </div>
                        {sources.length > 0 && (
                          <div className='text-[11px] text-slate-700'>
                            Nguồn ({sources.length}):{' '}
                            {sources
                              .map((s) => (typeof s === 'string' ? s : s.title || s.url || ''))
                              .filter(Boolean)
                              .join(' · ')}
                          </div>
                        )}
                        {claims.length > 0 && (
                          <div className='text-[11px] text-slate-700'>
                            Claims ({claims.length}):{' '}
                            {claims
                              .map((c) => (typeof c === 'string' ? c : c.claim || ''))
                              .filter(Boolean)
                              .join(' · ')}
                          </div>
                        )}
                        {rn.uncertainty && (
                          <div className='text-[11px] text-amber-800'>
                            Giới hạn / Uncertainty:{' '}
                            {Array.isArray(rn.uncertainty)
                              ? rn.uncertainty.join('; ')
                              : rn.uncertainty}
                          </div>
                        )}
                        {evLinks.length > 0 && (
                          <div className='text-[10px] text-slate-600'>
                            Bằng chứng: <span className='font-mono'>{evLinks.join(', ')}</span>
                          </div>
                        )}
                      </div>
                    )
                  })}
                </div>
              )}
            </div>

            {/* V5 Archive (/api/learning/archive): evaluation & unknown provenance */}
            <div className='space-y-3 rounded-lg border border-slate-200 bg-white p-4'>
              <div className='flex flex-wrap items-center justify-between gap-2'>
                <div>
                  <h3 className='text-sm font-semibold text-slate-900'>
                    Kho Lưu trữ &amp; Nguồn gốc (Archive ·{' '}
                    {learningArchiveResp?.ok
                      ? learningArchiveResp.candidates.length +
                        learningArchiveResp.scripts.length +
                        learningArchiveResp.research.length
                      : 'Chưa xác định'}
                    )
                  </h3>
                  <p className='text-xs text-slate-500'>
                    Dữ liệu quản trị read-only từ <code className='font-mono'>/api/learning/archive</code> (evaluation &amp; unknown) — tách biệt hoàn toàn khỏi ngữ cảnh vận hành, không xóa dữ liệu lịch sử.
                  </p>
                </div>
                <Button
                  type='button'
                  size='sm'
                  variant='outline'
                  onClick={() => void refetchLearningArchive()}
                >
                  Làm mới
                </Button>
              </div>

              <div className='flex flex-wrap items-center gap-2 text-xs'>
                <div className='flex flex-wrap items-center gap-1'>
                  {(
                    [
                      ['all', 'Tất cả loại'],
                      ['candidates', 'Candidates'],
                      ['scripts', 'Scripts'],
                      ['research', 'Research'],
                    ] as const
                  ).map(([val, lbl]) => (
                    <button
                      key={val}
                      type='button'
                      onClick={() => setArchiveTypeFilter(val)}
                      className={`rounded border px-2 py-0.5 text-[11px] ${
                        archiveTypeFilter === val
                          ? 'border-slate-900 bg-slate-900 text-white'
                          : 'border-slate-200 bg-white text-slate-600 hover:bg-slate-50'
                      }`}
                    >
                      {lbl}
                    </button>
                  ))}
                </div>
                <div className='flex flex-wrap items-center gap-1'>
                  {(
                    [
                      ['all', 'Tất cả nguồn'],
                      ['evaluation', 'Thử nghiệm/QA (evaluation)'],
                      ['unknown', 'Chưa xác định (unknown)'],
                    ] as const
                  ).map(([val, lbl]) => (
                    <button
                      key={val}
                      type='button'
                      onClick={() => setArchiveScopeFilter(val)}
                      className={`rounded border px-2 py-0.5 text-[11px] ${
                        archiveScopeFilter === val
                          ? 'border-sky-700 bg-sky-700 text-white'
                          : 'border-slate-200 bg-white text-slate-600 hover:bg-slate-50'
                      }`}
                    >
                      {lbl}
                    </button>
                  ))}
                </div>
              </div>

              {isLearningArchiveLoading ? (
                <div className='text-xs text-slate-500'>Đang tải dữ liệu Archive...</div>
              ) : !learningArchiveResp || !learningArchiveResp.ok ? (
                <div className='rounded-md border border-amber-200 bg-amber-50 px-3 py-2 text-xs text-amber-800'>
                  Không khả dụng / chưa có dữ liệu từ <code className='font-mono'>/api/learning/archive</code>:{' '}
                  {learningArchiveResp?.error ?? 'Chưa xác định (UNKNOWN)'}
                </div>
              ) : (() => {
                const matchScope = (sc?: string | null) => {
                  const norm = (sc ?? 'unknown').toLowerCase()
                  if (archiveScopeFilter === 'all') return true
                  return norm === archiveScopeFilter
                }
                const candItems =
                  archiveTypeFilter === 'all' || archiveTypeFilter === 'candidates'
                    ? learningArchiveResp.candidates.filter((c) => matchScope(c.provenance_scope))
                    : []
                const scriptItems =
                  archiveTypeFilter === 'all' || archiveTypeFilter === 'scripts'
                    ? learningArchiveResp.scripts.filter((s) => matchScope(s.provenance_scope))
                    : []
                const researchItems =
                  archiveTypeFilter === 'all' || archiveTypeFilter === 'research'
                    ? learningArchiveResp.research.filter((r) => matchScope(r.provenance_scope))
                    : []
                const totalShown = candItems.length + scriptItems.length + researchItems.length
                if (totalShown === 0) {
                  return (
                    <div className='rounded-md border border-slate-200 bg-slate-50 px-3 py-2 text-xs text-slate-500'>
                      Không có bản ghi lưu trữ khớp bộ lọc hiện tại (0).
                    </div>
                  )
                }
                return (
                  <div className='max-h-72 space-y-1.5 overflow-y-auto pr-1'>
                    {candItems.slice(0, 30).map((c) => {
                      const prov = getProvenanceScopeBadge(c.provenance_scope, c.evaluation_scope)
                      const lc = getLifecycleBadge(c.lifecycle_state)
                      return (
                        <div
                          key={`arch-cand-${c.candidate_id}`}
                          className='rounded border border-slate-200 bg-slate-50/60 px-2.5 py-2 text-xs'
                        >
                          <div className='flex flex-wrap items-center gap-1.5'>
                            <Badge variant='outline' className='border-slate-200 bg-white text-[10px]'>
                              Candidate
                            </Badge>
                            <span className='font-mono font-semibold text-slate-900'>
                              {c.candidate_id}
                            </span>
                            <Badge variant='outline' className={`text-[10px] ${prov.className}`}>
                              {prov.label}
                            </Badge>
                            <Badge variant='outline' className={`text-[10px] ${lc.className}`}>
                              {lc.label}
                            </Badge>
                            <span className='font-mono text-[10px] text-slate-500'>
                              verified: {String(c.knowledge_verified ?? false)} · admission:{' '}
                              {c.admission_status || 'UNKNOWN'}
                            </span>
                          </div>
                          {c.cue && (
                            <p className='mt-1 line-clamp-2 text-[11px] text-slate-600'>{c.cue}</p>
                          )}
                        </div>
                      )
                    })}
                    {scriptItems.map((s, idx) => {
                      const prov = getProvenanceScopeBadge(s.provenance_scope, s.evaluation_scope)
                      const st = (s.effective_status ?? s.status ?? 'UNVERIFIED').toUpperCase()
                      return (
                        <div
                          key={`arch-scr-${s.script_id ?? s.id ?? idx}`}
                          className='rounded border border-slate-200 bg-slate-50/60 px-2.5 py-2 text-xs'
                        >
                          <div className='flex flex-wrap items-center gap-1.5'>
                            <Badge variant='outline' className='border-slate-200 bg-white text-[10px]'>
                              Script
                            </Badge>
                            <span className='font-mono font-semibold text-slate-900'>
                              {s.name || s.title || s.script_id || s.id}
                            </span>
                            <Badge variant='outline' className={`text-[10px] ${prov.className}`}>
                              {prov.label}
                            </Badge>
                            <Badge variant='outline' className='border-slate-200 bg-white text-[10px]'>
                              {st}
                            </Badge>
                          </div>
                        </div>
                      )
                    })}
                    {researchItems.map((r, idx) => {
                      const prov = getProvenanceScopeBadge(r.provenance_scope, r.evaluation_scope)
                      const st = (
                        r.effective_status ??
                        r.verification_status ??
                        r.status ??
                        'UNVERIFIED'
                      ).toUpperCase()
                      return (
                        <div
                          key={`arch-res-${r.research_id ?? r.id ?? idx}`}
                          className='rounded border border-slate-200 bg-slate-50/60 px-2.5 py-2 text-xs'
                        >
                          <div className='flex flex-wrap items-center gap-1.5'>
                            <Badge variant='outline' className='border-slate-200 bg-white text-[10px]'>
                              Research
                            </Badge>
                            <span className='font-semibold text-slate-900'>
                              {r.title || r.topic || r.research_id || r.id}
                            </span>
                            <Badge variant='outline' className={`text-[10px] ${prov.className}`}>
                              {prov.label}
                            </Badge>
                            <Badge variant='outline' className='border-slate-200 bg-white text-[10px]'>
                              {st}
                            </Badge>
                          </div>
                        </div>
                      )
                    })}
                  </div>
                )
              })()}
            </div>
          </TabsContent>

          <TabsContent value='integrity' className='mt-4 space-y-4'>
            <div className='space-y-3 rounded-lg border border-slate-200 bg-white p-4'>
              <div className='flex flex-wrap items-center justify-between gap-2 border-b border-slate-100 pb-3'>
                <div>
                  <h2 className='text-sm font-semibold text-slate-900'>
                    Chi tiết đối soát SHA-256 &amp; Tính nhất quán (harness_integrity_v1)
                  </h2>
                  <p className='text-xs text-slate-500'>
                    Thời điểm kiểm tra:{' '}
                    <code className='font-mono'>
                      {data?.integrity?.verified_at ?? 'UNKNOWN'}
                    </code>{' '}
                    · Phạm vi:{' '}
                    <code className='font-mono'>
                      {data?.integrity?.scope ?? 'UNKNOWN'}
                    </code>
                  </p>
                </div>
                <div className='flex flex-wrap items-center gap-1'>
                  {(
                    [
                      ['all', 'Tất cả'],
                      ['issues', 'Chỉ lệch / thiếu'],
                      ['match', 'Khớp (MATCH)'],
                    ] as const
                  ).map(([val, label]) => (
                    <button
                      key={val}
                      type='button'
                      onClick={() => setIntegrityFilter(val)}
                      className={`rounded-md border px-2.5 py-1 text-[11px] font-medium ${
                        integrityFilter === val
                          ? 'border-slate-900 bg-slate-900 text-white'
                          : 'border-slate-200 bg-white text-slate-700 hover:bg-slate-50'
                      }`}
                    >
                      {label}
                    </button>
                  ))}
                </div>
              </div>

              {!data?.integrity ? (
                <div className='rounded-md border border-amber-200 bg-amber-50 px-3 py-2 text-xs text-amber-900'>
                  Chưa có dữ liệu đối soát <code className='font-mono'>integrity</code> từ Core.
                </div>
              ) : (
                <div className='space-y-4 text-xs'>
                  {/* Inconsistencies / Missing / Mismatched summary */}
                  {((data.integrity.experience_library?.index_inconsistencies?.length ?? 0) > 0 ||
                    (data.integrity.upstream_harness2?.missing_files?.length ?? 0) > 0 ||
                    (data.integrity.upstream_harness2?.mismatched_files?.length ?? 0) > 0 ||
                    (data.integrity.skills?.missing_files?.length ?? 0) > 0 ||
                    (data.integrity.skills?.mismatched_files?.length ?? 0) > 0 ||
                    (data.integrity.memory?.missing_files?.length ?? 0) > 0 ||
                    (data.integrity.memory?.mismatched_files?.length ?? 0) > 0) && (
                    <div className='rounded-md border border-amber-200 bg-amber-50/70 p-3'>
                      <div className='font-semibold text-amber-900'>
                        Sai lệch / Thiếu được phát hiện:
                      </div>
                      <ul className='mt-1 ml-4 list-disc space-y-0.5 font-mono text-[11px] text-amber-900'>
                        {(data.integrity.experience_library?.index_inconsistencies ?? []).map((inc) => (
                          <li key={inc}>Experience Library: {inc}</li>
                        ))}
                        {(data.integrity.upstream_harness2?.missing_files ?? []).map((f) => (
                          <li key={`u-miss-${f}`}>Upstream missing: {f}</li>
                        ))}
                        {(data.integrity.upstream_harness2?.mismatched_files ?? []).map((f) => (
                          <li key={`u-mis-${f}`}>Upstream mismatch: {f}</li>
                        ))}
                        {(data.integrity.skills?.missing_files ?? []).map((f) => (
                          <li key={`s-miss-${f}`}>Skills missing: {f}</li>
                        ))}
                        {(data.integrity.skills?.mismatched_files ?? []).map((f) => (
                          <li key={`s-mis-${f}`}>Skills mismatch: {f}</li>
                        ))}
                        {(data.integrity.memory?.missing_files ?? []).map((f) => (
                          <li key={`m-miss-${f}`}>Memory missing: {f}</li>
                        ))}
                        {(data.integrity.memory?.mismatched_files ?? []).map((f) => (
                          <li key={`m-mis-${f}`}>Memory mismatch: {f}</li>
                        ))}
                      </ul>
                    </div>
                  )}

                  {/* Long-term Memory SHA-256 comparison */}
                  {data.integrity.memory && (
                    <div className='rounded-md border border-slate-200 bg-slate-50 p-3'>
                      <div className='flex flex-wrap items-center justify-between gap-2'>
                        <span className='font-semibold text-slate-900'>
                          LongTermMEMORY.md
                        </span>
                        <Badge
                          variant='outline'
                          className={`text-[10px] ${getIntegrityBadgeClass(data.integrity.memory.status)}`}
                        >
                          {data.integrity.memory.status}
                        </Badge>
                      </div>
                      <div className='mt-1.5 grid grid-cols-1 gap-1 font-mono text-[10px] text-slate-600'>
                        <div>Nguồn: {data.integrity.memory.source_path ?? '—'}</div>
                        <div>Đích: {data.integrity.memory.target_path ?? '—'}</div>
                        <div>SHA-256 nguồn: {data.integrity.memory.source_sha256 ?? 'UNKNOWN'}</div>
                        <div>SHA-256 đích: {data.integrity.memory.target_sha256 ?? 'UNKNOWN'}</div>
                      </div>
                    </div>
                  )}

                  {/* Skills & Experience Library file-level table */}
                  {(() => {
                    const skillRows = (data.integrity.skills?.files ?? []).map((f) => ({
                      group: 'Skills',
                      name: f.name || f.path,
                      sourcePath: data.integrity?.skills?.source_dir
                        ? `${data.integrity.skills.source_dir}/${f.path}`
                        : f.path,
                      targetPath: data.integrity?.skills?.target_dir
                        ? `${data.integrity.skills.target_dir}/${f.path}`
                        : f.path,
                      sourceSha: f.source_sha256 ?? 'UNKNOWN',
                      targetSha: f.target_sha256 ?? 'UNKNOWN',
                      status: f.status,
                      reason:
                        f.reason ||
                        (f.status !== 'MATCH'
                          ? `Skills status: ${f.status}`
                          : 'Khớp SHA-256 nguồn/đích'),
                      relPath: undefined as string | undefined,
                    }))
                    const expRows = (data.integrity.experience_library?.entries ?? []).map((e) => ({
                      group: 'Experience',
                      name: e.id || e.path,
                      sourcePath: e.path,
                      targetPath: data.integrity?.experience_library?.index_path ?? 'INDEX.md',
                      sourceSha: e.sha256 ?? 'UNKNOWN',
                      targetSha: e.in_index === true ? 'In INDEX.md' : e.in_index === false ? 'MISSING_FROM_INDEX' : 'UNKNOWN',
                      status: e.status,
                      reason:
                        e.reason ||
                        (e.in_index === false
                          ? 'Artifact tồn tại trên đĩa nhưng chưa có trong INDEX.md'
                          : 'Khớp giữa đĩa và INDEX.md'),
                      relPath: e.path,
                    }))
                    const allRows = [...expRows, ...skillRows].filter((r) => {
                      if (integrityFilter === 'issues') return r.status !== 'MATCH'
                      if (integrityFilter === 'match') return r.status === 'MATCH'
                      return true
                    })
                    return (
                      <div className='divide-y divide-slate-200 rounded-md border border-slate-200'>
                        {allRows.length === 0 ? (
                          <div className='px-3 py-4 text-center text-xs text-slate-500'>
                            Không có tệp nào khớp bộ lọc hiện tại.
                          </div>
                        ) : (
                          allRows.map((row, idx) => (
                            <div
                              key={`${row.group}-${row.name}-${idx}`}
                              className='space-y-1 px-3 py-2.5'
                            >
                              <div className='flex flex-wrap items-center justify-between gap-2'>
                                <div className='flex flex-wrap items-center gap-1.5'>
                                  <Badge variant='outline' className='border-slate-200 bg-slate-50 text-[10px] text-slate-700'>
                                    {row.group}
                                  </Badge>
                                  <span className='font-mono text-xs font-semibold text-slate-900'>
                                    {row.name}
                                  </span>
                                  <Badge
                                    variant='outline'
                                    className={`text-[10px] ${getIntegrityBadgeClass(row.status)}`}
                                  >
                                    {row.status}
                                  </Badge>
                                </div>
                                {row.relPath && (
                                  <Button
                                    type='button'
                                    size='sm'
                                    variant='outline'
                                    className='h-6 px-2 text-[10px]'
                                    onClick={() =>
                                      setSelectedIntegrityFile((prev) =>
                                        prev?.relPath === row.relPath
                                          ? null
                                          : { label: row.name, relPath: row.relPath! }
                                      )
                                    }
                                  >
                                    {selectedIntegrityFile?.relPath === row.relPath
                                      ? 'Đóng file'
                                      : 'Xem file'}
                                  </Button>
                                )}
                              </div>
                              <div className='grid grid-cols-1 gap-0.5 font-mono text-[10px] text-slate-600 lg:grid-cols-2'>
                                <div className='truncate' title={row.sourcePath}>
                                  Nguồn: {row.sourcePath}
                                </div>
                                <div className='truncate' title={row.targetPath}>
                                  Đích: {row.targetPath}
                                </div>
                                <div className='truncate' title={row.sourceSha}>
                                  SHA nguồn: {row.sourceSha}
                                </div>
                                <div className='truncate' title={row.targetSha}>
                                  SHA đích: {row.targetSha}
                                </div>
                              </div>
                              <div className='text-[11px] text-slate-600'>
                                Nguyên nhân / Ghi chú: {row.reason}
                                {data.integrity?.verified_at
                                  ? ` · Kiểm tra: ${data.integrity.verified_at}`
                                  : ''}
                              </div>
                              {row.relPath &&
                                selectedIntegrityFile?.relPath === row.relPath && (
                                  <HarnessFileMarkdownPanel
                                    relPath={row.relPath}
                                    label={row.name}
                                  />
                                )}
                            </div>
                          ))
                        )}
                      </div>
                    )
                  })()}
                </div>
              )}
            </div>
          </TabsContent>

          <TabsContent value='skills' className='mt-4 space-y-3'>
            <div className='rounded-lg border border-slate-200 bg-white p-4'>
              <div className='flex flex-wrap items-center justify-between gap-2 border-b border-slate-100 pb-3'>
                <div className='flex items-center gap-2'>
                  <Wrench className='size-4 text-emerald-600' />
                  <h2 className='text-sm font-semibold text-slate-900'>
                    Danh sách Native OpenCode Skills
                  </h2>
                </div>
                <div className='flex flex-wrap items-center gap-2 text-xs'>
                  <Badge
                    variant='outline'
                    className='border-emerald-200 bg-emerald-50 text-emerald-700'
                  >
                    Đã cài:{' '}
                    {typeof data?.skills?.installed_count === 'number'
                      ? data.skills.installed_count
                      : 'Chưa có dữ liệu kiểm chứng'}
                  </Badge>
                  {typeof data?.skills?.workspace_staged_count === 'number' && (
                    <Badge
                      variant='outline'
                      className='border-slate-200 bg-slate-50 text-slate-700'
                    >
                      Staged (workspace): {data.skills.workspace_staged_count}
                    </Badge>
                  )}
                  <Badge
                    variant='outline'
                    className={
                      data?.skills?.runtime_discovery?.status === 'measured'
                        ? 'border-sky-200 bg-sky-50 text-sky-700'
                        : 'border-amber-200 bg-amber-50 text-amber-800'
                    }
                  >
                    Runtime Discovery:{' '}
                    {data?.skills?.runtime_discovery?.status === 'measured' &&
                    typeof data.skills.runtime_discovery.count === 'number'
                      ? data.skills.runtime_discovery.count
                      : typeof data?.skills?.discovered_count === 'number'
                        ? data.skills.discovered_count
                        : 'Chưa có dữ liệu kiểm chứng'}
                  </Badge>
                </div>
              </div>

              <p className='mt-2 text-[11px] text-slate-500'>
                Chế độ chỉ đọc — Web UI chỉ hiển thị trạng thái thực tế từ Core,
                không tự chọn hoặc ép AI sử dụng Skill trước khi hội thoại.
              </p>

              {!data?.skills ? (
                <div className='mt-3 rounded-md border border-amber-200 bg-amber-50/70 px-3 py-2 text-xs text-amber-900'>
                  Chưa có dữ liệu kiểm chứng danh sách Skills từ Core{' '}
                  <code className='font-mono'>/api/admin/harness</code>.
                </div>
              ) : (
                <div className='mt-3 space-y-3'>
                  <div className='relative'>
                    <Search className='pointer-events-none absolute top-2.5 left-2.5 size-3.5 text-slate-400' />
                    <Input
                      value={skillSearch}
                      onChange={(e) => setSkillSearch(e.target.value)}
                      placeholder='Lọc skill theo tên hoặc mô tả...'
                      className='h-8 pl-8 text-xs'
                    />
                  </div>

                  {filteredInstalledSkills.length === 0 &&
                  filteredDiscoveredSkills.length === 0 ? (
                    <div className='py-4 text-center text-xs text-slate-500'>
                      Không có Skill nào khớp từ khóa tìm kiếm.
                    </div>
                  ) : (
                    <div className='divide-y divide-slate-200 rounded-md border border-slate-200'>
                      {filteredInstalledSkills.map((sk) => {
                        const isOpen =
                          Boolean(sk.rel_path) &&
                          expandedSkillPath === sk.rel_path
                        return (
                          <div
                            key={`inst-${sk.id || sk.name}`}
                            className='px-3 py-2.5'
                          >
                            <div className='flex flex-wrap items-start justify-between gap-2'>
                              <div className='min-w-0 flex-1 space-y-0.5'>
                                <div className='flex flex-wrap items-center gap-1.5'>
                                  <span className='font-mono text-xs font-semibold text-slate-900'>
                                    {sk.name}
                                  </span>
                                  <Badge
                                    variant='outline'
                                    className='border-emerald-200 bg-emerald-50 text-[10px] text-emerald-700'
                                  >
                                    Đã cài đặt
                                  </Badge>
                                  {typeof sk.bytes === 'number' && (
                                    <span className='text-[11px] text-slate-400'>
                                      {sk.bytes.toLocaleString('vi-VN')} B
                                    </span>
                                  )}
                                </div>
                                {sk.description && (
                                  <p className='text-xs text-slate-600'>
                                    {sk.description}
                                  </p>
                                )}
                              </div>
                              {sk.rel_path && (
                                <button
                                  type='button'
                                  onClick={() =>
                                    setExpandedSkillPath(
                                      isOpen ? null : (sk.rel_path ?? null)
                                    )
                                  }
                                  className='inline-flex shrink-0 items-center gap-1 rounded border border-slate-200 bg-slate-50 px-2 py-0.5 text-[11px] text-slate-700 hover:bg-slate-100'
                                >
                                  {isOpen ? (
                                    <ChevronDown className='size-3' />
                                  ) : (
                                    <ChevronRight className='size-3' />
                                  )}
                                  <span>SKILL.md</span>
                                </button>
                              )}
                            </div>
                            {isOpen && sk.rel_path && (
                              <HarnessFileMarkdownPanel
                                relPath={sk.rel_path}
                                label={sk.rel_path}
                              />
                            )}
                          </div>
                        )
                      })}
                      {filteredDiscoveredSkills.map((sk) => (
                        <div
                          key={`disc-${sk.id || sk.name}`}
                          className='px-3 py-2.5'
                        >
                          <div className='flex flex-wrap items-center gap-1.5'>
                            <span className='font-mono text-xs font-semibold text-slate-900'>
                              {sk.name}
                            </span>
                            <Badge
                              variant='outline'
                              className='border-sky-200 bg-sky-50 text-[10px] text-sky-700'
                            >
                              Phát hiện (chưa cài)
                            </Badge>
                          </div>
                          {sk.description && (
                            <p className='mt-0.5 text-xs text-slate-600'>
                              {sk.description}
                            </p>
                          )}
                        </div>
                      ))}
                    </div>
                  )}
                </div>
              )}
            </div>
          </TabsContent>

          <TabsContent value='memory' className='mt-4 space-y-3'>
            <div className='rounded-lg border border-slate-200 bg-white p-4'>
              <div className='flex flex-wrap items-center justify-between gap-2 border-b border-slate-100 pb-3'>
                <div className='flex items-center gap-2'>
                  <Brain className='size-4 text-violet-600' />
                  <h2 className='text-sm font-semibold text-slate-900'>
                    Bộ nhớ dài hạn (Long-Term Memory)
                  </h2>
                </div>
                {data?.memory ? (
                  <Badge
                    variant='outline'
                    className={
                      data.memory.in_sync_with_live === true
                        ? 'border-emerald-200 bg-emerald-50 text-emerald-700'
                        : data.memory.in_sync_with_live === false
                          ? 'border-amber-200 bg-amber-50 text-amber-700'
                          : 'border-slate-200 bg-slate-50 text-slate-600'
                    }
                  >
                    {data.memory.in_sync_with_live === true
                      ? 'Khớp Live'
                      : data.memory.in_sync_with_live === false
                        ? 'Lệch Live'
                        : 'Chưa có dữ liệu kiểm chứng'}
                  </Badge>
                ) : null}
              </div>

              {!data?.memory ? (
                <div className='mt-3 rounded-md border border-amber-200 bg-amber-50/70 px-3 py-2 text-xs text-amber-900'>
                  Chưa có dữ liệu kiểm chứng{' '}
                  <code className='font-mono'>memory</code> từ Core{' '}
                  <code className='font-mono'>/api/admin/harness</code>.
                </div>
              ) : (
                <div className='mt-3 space-y-3 text-xs'>
                  <div className='rounded-md border border-slate-200 bg-slate-50 p-3'>
                    <div className='grid grid-cols-1 gap-2 sm:grid-cols-2'>
                      <div>
                        <div className='text-[11px] text-slate-500'>
                          Nguồn bộ nhớ chính
                        </div>
                        <div className='font-mono font-medium text-slate-900'>
                          {data.memory.primary_source ||
                            'Chưa có dữ liệu kiểm chứng'}
                        </div>
                      </div>
                      <div className='flex items-start justify-between gap-2'>
                        <div className='min-w-0'>
                          <div className='text-[11px] text-slate-500'>
                            Dung lượng & SHA-256
                          </div>
                          <div className='truncate font-mono text-slate-700'>
                            {typeof data.memory.bytes === 'number'
                              ? `${data.memory.bytes.toLocaleString('vi-VN')} B`
                              : '—'}{' '}
                            · {data.memory.sha256 || '—'}
                          </div>
                        </div>
                        <button
                          type='button'
                          onClick={() => setExpandedPrimaryMemory((v) => !v)}
                          className='inline-flex shrink-0 items-center gap-1 rounded border border-slate-200 bg-white px-2 py-0.5 text-[11px] text-slate-700 hover:bg-slate-100'
                        >
                          {expandedPrimaryMemory ? (
                            <ChevronDown className='size-3' />
                          ) : (
                            <ChevronRight className='size-3' />
                          )}
                          <span>Đọc nội dung</span>
                        </button>
                      </div>
                    </div>
                    {expandedPrimaryMemory && (
                      <HarnessFileMarkdownPanel
                        relPath={data.memory.rel_path || 'LongTermMEMORY.md'}
                        label={
                          data.memory.rel_path ||
                          data.memory.primary_source ||
                          'LongTermMEMORY.md'
                        }
                      />
                    )}
                  </div>

                  <div className='rounded-md border border-slate-200 bg-slate-50 px-3 py-1.5 text-[11px] text-slate-600'>
                    Chế độ chỉ đọc — các thông số môi trường trong Memory cần
                    được đối chứng lại khi vận hành; giao diện không tự sửa/xóa
                    Memory và không hiển thị bí mật/PHI.
                  </div>

                  <div>
                    <div className='mb-1.5 flex items-center gap-1.5 font-medium text-slate-700'>
                      <Database className='size-3.5 text-slate-500' />
                      <span>
                        Module đọc theo nhu cầu (On-demand Modules ·{' '}
                        {data.memory.on_demand_modules.length})
                      </span>
                    </div>
                    {data.memory.on_demand_modules.length === 0 ? (
                      <div className='text-slate-500'>
                        Không có module on-demand nào.
                      </div>
                    ) : (
                      <div className='divide-y divide-slate-200 rounded-md border border-slate-200'>
                        {data.memory.on_demand_modules.map((mod) => {
                          const relPath = mod.startsWith('memory/')
                            ? mod
                            : `memory/${mod}`
                          const isOpen = expandedMemoryMod === relPath
                          return (
                            <div key={mod} className='px-3 py-2'>
                              <div className='flex items-center justify-between gap-2'>
                                <span className='font-mono text-xs text-slate-800'>
                                  {mod}
                                </span>
                                <button
                                  type='button'
                                  onClick={() =>
                                    setExpandedMemoryMod(
                                      isOpen ? null : relPath
                                    )
                                  }
                                  className='inline-flex items-center gap-1 rounded border border-slate-200 bg-slate-50 px-2 py-0.5 text-[11px] text-slate-700 hover:bg-slate-100'
                                >
                                  {isOpen ? (
                                    <ChevronDown className='size-3' />
                                  ) : (
                                    <ChevronRight className='size-3' />
                                  )}
                                  <span>Đọc nội dung</span>
                                </button>
                              </div>
                              {isOpen && (
                                <HarnessFileMarkdownPanel
                                  relPath={relPath}
                                  label={relPath}
                                />
                              )}
                            </div>
                          )
                        })}
                      </div>
                    )}
                  </div>
                </div>
              )}
            </div>
          </TabsContent>

          <TabsContent
            value='harness'
            className='mt-4 grid grid-cols-1 gap-4 lg:grid-cols-2'
          >
            <div className='space-y-3 rounded-lg border border-slate-200 bg-white p-4'>
              <div className='flex items-center gap-2 text-sm font-semibold text-slate-900'>
                <Layers className='size-4 text-slate-500' />
                <span>
                  Đối soát đồng bộ harness_active/ ↔ portal_live/
                </span>
              </div>
              {data?.integrity ? (
                <div className='space-y-2 text-xs'>
                  <div className='flex items-center justify-between rounded border border-slate-200 bg-slate-50 p-2.5'>
                    <span className='font-medium text-slate-900'>
                      Harness Integrity ({data.integrity.schema_version ?? 'v1'})
                    </span>
                    <Badge variant='outline' className={`text-[10px] ${getIntegrityBadgeClass(data.integrity.overall_status)}`}>
                      {data.integrity.overall_status}
                    </Badge>
                  </div>
                  <div className='rounded border border-slate-200 bg-slate-50 p-2.5 text-[11px] text-slate-700'>
                    Xem chi tiết từng file tại tab <strong>Đối soát Integrity</strong>.
                  </div>
                </div>
              ) : data?.sync_items && data.sync_items.length > 0 ? (
                <div className='space-y-2 text-xs'>
                  {data.sync_items.map((item) => (
                    <div
                      key={item.name}
                      className='rounded border border-slate-200 bg-slate-50 p-2.5'
                    >
                      <div className='flex items-center justify-between gap-2'>
                        <span className='font-mono font-medium text-slate-900'>
                          {item.name}
                        </span>
                        <Badge
                          variant='outline'
                          className={
                            item.status === 'synced'
                              ? 'border-emerald-200 bg-emerald-50 text-[11px] text-emerald-700'
                              : item.status === 'drifted'
                                ? 'border-amber-200 bg-amber-50 text-[11px] text-amber-700'
                                : 'border-rose-200 bg-rose-50 text-[11px] text-rose-700'
                          }
                        >
                          {item.status === 'synced'
                            ? 'Khớp SHA-256'
                            : item.status === 'drifted'
                              ? 'Lệch SHA-256'
                              : item.status}
                        </Badge>
                      </div>
                      {(item.active_sha256 || item.live_sha256) && (
                        <div className='mt-1 space-y-0.5 font-mono text-[11px] text-slate-500'>
                          <div>active: {item.active_sha256 ?? '—'}</div>
                          <div>live: {item.live_sha256 ?? '—'}</div>
                        </div>
                      )}
                    </div>
                  ))}
                </div>
              ) : (
                <div className='rounded-md border border-amber-200 bg-amber-50/70 px-3 py-2 text-xs text-amber-900'>
                  Core <code className='font-mono'>/api/harness</code> hiện chưa
                  trả về mã SHA-256 giữa{' '}
                  <code className='font-mono'>harness_active/</code> và{' '}
                  <code className='font-mono'>portal_live/</code>, số lượng{' '}
                  <code className='font-mono'>SKILL.md</code>, hoặc bộ đếm{' '}
                  <code className='font-mono'>39/39</code> của{' '}
                  <code className='font-mono'>harness2/</code>.
                </div>
              )}

              <div className='pt-1 text-xs font-medium text-slate-700'>
                Trạng thái Reflection (Rút kinh nghiệm)
              </div>
              {data?.reflection_status ? (
                <div className='space-y-2 rounded-md border border-slate-200 bg-slate-50 p-2.5 text-xs'>
                  <div className='flex flex-wrap items-center gap-1.5'>
                    <Badge
                      variant='outline'
                      className={
                        data.reflection_status.automatic_reflection_enabled
                          ? 'border-emerald-200 bg-emerald-50 text-[10px] text-emerald-700'
                          : 'border-slate-200 bg-white text-[10px] text-slate-600'
                      }
                    >
                      Automatic Reflection:{' '}
                      {data.reflection_status.automatic_reflection_enabled === true
                        ? 'ON'
                        : data.reflection_status.automatic_reflection_enabled === false
                          ? 'OFF'
                          : 'UNKNOWN'}
                    </Badge>
                    <Badge
                      variant='outline'
                      className={
                        data.reflection_status.automatic_admission_enabled
                          ? 'border-emerald-200 bg-emerald-50 text-[10px] text-emerald-700'
                          : 'border-slate-200 bg-white text-[10px] text-slate-600'
                      }
                    >
                      Automatic Admission:{' '}
                      {data.reflection_status.automatic_admission_enabled === true
                        ? 'ON'
                        : data.reflection_status.automatic_admission_enabled === false
                          ? 'OFF'
                          : 'UNKNOWN'}
                    </Badge>
                    <Badge variant='outline' className='border-slate-200 bg-white text-[10px] text-slate-600'>
                      Teacher MCP:{' '}
                      {data.reflection_status.teacher_mcp_enabled === true
                        ? 'ON'
                        : data.reflection_status.teacher_mcp_enabled === false
                          ? 'OFF'
                          : 'UNKNOWN'}
                    </Badge>
                  </div>

                  {data.automatic_learning && (
                    <div className='flex flex-wrap gap-x-3 gap-y-0.5 text-[11px] text-slate-700'>
                      <span>
                        reflected_sessions:{' '}
                        <strong>{data.automatic_learning.reflected_sessions_count ?? '—'}</strong>
                      </span>
                      <span>
                        total_candidates:{' '}
                        <strong>{data.automatic_learning.total_candidates ?? '—'}</strong>
                      </span>
                      {data.automatic_learning.counts_by_lifecycle_state && (
                        <span className='font-mono text-[10px] text-slate-600'>
                          {Object.entries(data.automatic_learning.counts_by_lifecycle_state)
                            .map(([k, v]) => `${k}: ${v}`)
                            .join(' · ')}
                        </span>
                      )}
                    </div>
                  )}

                  <WatcherProgressBar
                    wp={
                      learningStatus?.watcher_progress ??
                      data?.automatic_learning?.watcher_progress
                    }
                    recoveryRequired={learningStatus?.recovery_required}
                    recoveryError={learningStatus?.recovery_error}
                    lastError={learningStatus?.last_watcher_error}
                    lastRegistrySyncError={learningStatus?.last_registry_sync_error}
                    perSessionErrors={learningStatus?.per_session_errors}
                  />

                  <div className='flex flex-wrap items-center justify-between gap-2 border-t border-slate-200 pt-1.5'>
                    <span className='font-mono text-[11px] text-slate-700'>
                      legacy live_session_reflect:{' '}
                      <strong>{data.reflection_status.live_session_reflect}</strong>
                    </span>
                    <Badge
                      variant='outline'
                      className='border-amber-200 bg-amber-50 text-[10px] text-amber-800'
                    >
                      {data.reflection_status.http_status
                        ? `HTTP ${data.reflection_status.http_status}`
                        : data.reflection_status.live_session_reflect}
                    </Badge>
                  </div>
                  <div className='text-[11px] text-slate-500'>
                    {data.reflection_status.note ||
                      `${data.reflection_status.reason ?? ''}${
                        data.reflection_status.ppc_endpoint
                          ? ` · PPC: ${data.reflection_status.ppc_endpoint}`
                          : ''
                      }`}
                  </div>
                </div>
              ) : (
                <div className='rounded-md border border-slate-200 bg-slate-50 px-3 py-2 text-xs text-slate-500'>
                  Chưa có dữ liệu kiểm chứng{' '}
                  <code className='font-mono'>reflection_status</code> từ Core.
                </div>
              )}

              <div className='pt-1 text-xs font-medium text-slate-700'>
                Chỉ mục Experience Library (INDEX.md)
              </div>
              <pre className='max-h-72 overflow-auto rounded-md border border-slate-200 bg-slate-50 p-3 font-mono text-xs whitespace-pre-wrap text-slate-800'>
                {data?.library_index || 'Không có dữ liệu'}
              </pre>
            </div>

            <div className='space-y-3 rounded-lg border border-slate-200 bg-white p-4 text-xs'>
              <div className='flex items-center gap-2 text-sm font-semibold text-slate-900'>
                <FileCode2 className='size-4 text-slate-500' />
                <span>Danh sách tệp Harness & Workspace</span>
              </div>
              <div>
                <div className='mb-1 font-medium text-slate-500'>
                  harness_active/ ({data?.files.length ?? 0} tệp)
                </div>
                <ul className='space-y-1 font-mono text-slate-700'>
                  {(data?.files ?? []).map((f) => (
                    <li
                      key={f}
                      className='rounded border border-slate-100 bg-slate-50 px-2 py-1'
                    >
                      {f}
                    </li>
                  ))}
                </ul>
              </div>
              <div>
                <div className='mb-1 flex items-center gap-1 font-medium text-slate-500'>
                  <FolderOpen className='size-3.5' />
                  <span>
                    workspace/ ({data?.workspace_files.length ?? 0} mục
                    {(data?.workspace_files.length ?? 0) > 50
                      ? ', hiển thị 50 mục đầu'
                      : ''}
                    )
                  </span>
                </div>
                <ul className='max-h-64 space-y-1 overflow-y-auto font-mono text-slate-700'>
                  {workspacePreview.map((f) => (
                    <li
                      key={f}
                      className='rounded border border-slate-100 bg-slate-50 px-2 py-1'
                    >
                      {f}
                    </li>
                  ))}
                </ul>
              </div>
            </div>
          </TabsContent>
        </Tabs>

        {/* Khu vực kỹ thuật có thể mở rộng (mặc định thu gọn) */}
        <div className='rounded-lg border border-slate-200 bg-white'>
          <button
            type='button'
            onClick={() => setTechDiagnosticsOpen((prev) => !prev)}
            className='flex w-full items-center justify-between gap-2 px-4 py-3 text-left text-xs font-semibold text-slate-800 hover:bg-slate-50'
          >
            <div className='flex items-center gap-2'>
              {techDiagnosticsOpen ? (
                <ChevronDown className='size-4 text-slate-500' />
              ) : (
                <ChevronRight className='size-4 text-slate-500' />
              )}
              <span>Chẩn đoán kỹ thuật, MANIFEST, INDEX.md &amp; Raw API</span>
            </div>
            <span className='font-normal text-slate-500'>
              {techDiagnosticsOpen ? 'Thu gọn' : 'Mở rộng để xem chi tiết kỹ thuật'}
            </span>
          </button>

          {techDiagnosticsOpen && (
            <div className='space-y-4 border-t border-slate-200 p-4 text-xs'>
              <div className='grid grid-cols-1 gap-3 md:grid-cols-2'>
                <div className='space-y-1.5 rounded-md border border-slate-200 bg-slate-50 p-3'>
                  <div className='font-semibold text-slate-900'>
                    Đối soát MANIFEST &amp; Harness²
                  </div>
                  <div className='text-[11px] text-slate-600'>
                    last_manifest:{' '}
                    <code className='font-mono'>
                      {data?.last_manifest?.summary ||
                        data?.last_manifest?.timestamp ||
                        'Không có dữ liệu từ /api/admin/harness (Chưa đo)'}
                    </code>
                  </div>
                  <div className='text-[11px] text-slate-600'>
                    harness2_count:{' '}
                    <code className='font-mono'>
                      {hasHarness2Count
                        ? `${data.harness2_count}/${data.harness2_total}`
                        : 'Chưa đo (Core chưa trả trường harness2_count)'}
                    </code>
                  </div>
                  <div className='text-[11px] text-slate-600'>
                    Core SHA:{' '}
                    <code className='font-mono'>{versionData?.git_sha ?? 'Chưa rõ'}</code>
                  </div>
                </div>

                <div className='space-y-1.5 rounded-md border border-slate-200 bg-slate-50 p-3'>
                  <div className='font-semibold text-slate-900'>
                    Native Harness² Session Reflect (Legacy Endpoint)
                  </div>
                  <div className='text-[11px] text-slate-600'>
                    Trạng thái:{' '}
                    <code className='font-mono'>
                      {data?.reflection_status
                        ? `${data.reflection_status.live_session_reflect} (HTTP ${data.reflection_status.http_status ?? 501} · ${data.reflection_status.reason ?? 'upstream_task_scoped_only'})`
                        : 'Chưa rõ'}
                    </code>
                  </div>
                  <div className='text-[11px] text-slate-500'>
                    Đây là hành vi đúng thiết kế của Native Harness² (chỉ hỗ trợ task-scoped PPC), không phải lỗi của Automatic Learning.
                  </div>
                </div>
              </div>

              <div className='space-y-1.5'>
                <div className='font-semibold text-slate-900'>
                  Chỉ mục thô Experience Library (INDEX.md)
                </div>
                <pre className='max-h-64 overflow-auto rounded-md border border-slate-200 bg-slate-50 p-3 font-mono text-[11px] whitespace-pre-wrap text-slate-800'>
                  {data?.library_index || 'Không có dữ liệu'}
                </pre>
              </div>

              <div className='space-y-1.5'>
                <div className='font-semibold text-slate-900'>
                  Raw /api/learning/status
                </div>
                <pre className='max-h-56 overflow-auto rounded-md border border-slate-200 bg-slate-50 p-3 font-mono text-[11px] whitespace-pre-wrap text-slate-800'>
                  {learningStatus ? JSON.stringify(learningStatus, null, 2) : 'Chưa có dữ liệu'}
                </pre>
              </div>
            </div>
          )}
        </div>

      <Dialog
        open={Boolean(reviewTarget)}
        onOpenChange={(open) => {
          if (!open && !reviewBusy) {
            setReviewTarget(null)
            setReviewError(null)
          }
        }}
      >
        <DialogContent className='sm:max-w-lg'>
          <DialogHeader>
            <DialogTitle>
              {reviewTarget?.decision === 'accept'
                ? 'Xác nhận tiếp nhận kiến thức ứng viên'
                : 'Xác nhận từ chối kiến thức ứng viên'}
            </DialogTitle>
            <DialogDescription>
              {reviewTarget?.decision === 'accept'
                ? 'Kiến thức chỉ được đưa vào sử dụng sau khi Owner đối soát mã, đường dẫn và phiên bản/hash bên dưới.'
                : 'Từ chối sẽ giữ nguyên tệp bằng chứng gốc và không nạp kiến thức vào kho Live.'}
            </DialogDescription>
          </DialogHeader>

          {reviewTarget && (
            <div className='space-y-2 rounded-md border border-slate-200 bg-slate-50 p-3 text-xs'>
              <div>
                <span className='text-slate-500'>Task ID: </span>
                <strong className='font-mono text-slate-900'>
                  {reviewTarget.candidate.task_id}
                </strong>
              </div>
              <div className='break-all'>
                <span className='text-slate-500'>Đường dẫn: </span>
                <code className='font-mono text-slate-800'>
                  {reviewTarget.candidate.rel_path}
                </code>
              </div>
              <div className='flex flex-wrap gap-3'>
                <span>
                  Độ tin cậy:{' '}
                  <strong>
                    {reviewTarget.candidate.confidence !== null &&
                    reviewTarget.candidate.confidence !== undefined
                      ? String(reviewTarget.candidate.confidence)
                      : 'Chưa có dữ liệu kiểm chứng'}
                  </strong>
                </span>
                {reviewTarget.candidate.version && (
                  <span>
                    Version:{' '}
                    <code className='font-mono'>
                      {reviewTarget.candidate.version}
                    </code>
                  </span>
                )}
                <span>
                  SHA-256 đã xem:{' '}
                  <code className='font-mono'>
                    {snapshotLoading
                      ? 'Đang tải...'
                      : activeViewedSnapshot?.sha256
                        ? activeViewedSnapshot.sha256.slice(0, 16)
                        : 'Chưa xác minh'}
                  </code>
                </span>
              </div>
              {activeViewedSnapshot?.content && (
                <pre className='max-h-36 overflow-auto rounded border border-slate-200 bg-white p-2 font-mono text-[10px] whitespace-pre-wrap text-slate-700'>
                  {activeViewedSnapshot.content.slice(0, 1200)}
                  {activeViewedSnapshot.content.length > 1200 ? '\n...' : ''}
                </pre>
              )}
            </div>
          )}

          {snapshotError && (
            <div className='flex items-center justify-between gap-2 rounded border border-rose-200 bg-rose-50 px-3 py-2 text-xs text-rose-700'>
              <span>{snapshotError}</span>
              {reviewTarget && (
                <button
                  type='button'
                  onClick={() => void loadCandidateSnapshot(reviewTarget.candidate)}
                  className='shrink-0 rounded border border-rose-200 bg-white px-2 py-0.5 text-[11px] font-medium'
                >
                  Thử lại
                </button>
              )}
            </div>
          )}

          {isStaleChecksum && reviewTarget && (
            <div className='flex items-center justify-between gap-2 rounded border border-amber-200 bg-amber-50 px-3 py-2 text-xs text-amber-900'>
              <span>
                Cảnh báo Stale Checksum: nội dung trên máy chủ (
                {serverCandidateSha?.slice(0, 12)}) đã thay đổi sau khi bạn đọc (
                {activeViewedSnapshot?.sha256.slice(0, 12)}).
              </span>
              <button
                type='button'
                onClick={() =>
                  void loadCandidateSnapshot(
                    latestReviewCandidate ?? reviewTarget.candidate
                  )
                }
                className='shrink-0 rounded border border-amber-300 bg-white px-2 py-0.5 text-[11px] font-medium text-amber-900 hover:bg-amber-100'
              >
                Đọc lại nội dung mới
              </button>
            </div>
          )}

          {reviewError && (
            <div className='flex items-start gap-1.5 rounded border border-rose-200 bg-rose-50 px-3 py-2 text-xs text-rose-700'>
              <AlertCircle className='mt-0.5 size-4 shrink-0' />
              <span>{reviewError}</span>
            </div>
          )}

          <DialogFooter>
            <Button
              type='button'
              variant='outline'
              disabled={reviewBusy}
              onClick={() => {
                setReviewTarget(null)
                setReviewError(null)
              }}
            >
              Hủy
            </Button>
            <Button
              type='button'
              variant={
                reviewTarget?.decision === 'reject' ? 'destructive' : 'default'
              }
              disabled={
                reviewBusy ||
                snapshotLoading ||
                isStaleChecksum ||
                !activeViewedSnapshot?.sha256
              }
              onClick={() => void handleConfirmReview()}
            >
              {reviewBusy ? (
                <>
                  <Loader2 className='mr-1.5 size-3.5 animate-spin' />
                  Đang gửi...
                </>
              ) : reviewTarget?.decision === 'accept' ? (
                'Xác nhận tiếp nhận'
              ) : (
                'Xác nhận từ chối'
              )}
            </Button>
          </DialogFooter>
        </DialogContent>
      </Dialog>
      </Main>
    </>
  )
}
