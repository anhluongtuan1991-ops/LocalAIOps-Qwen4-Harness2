import React from 'react'
import { Badge } from '@/components/ui/badge'
import type { LearningCandidateEntry } from '@/lib/admin-api'

export function safeFormatUnknown(value: unknown): string {
  if (value === null || value === undefined) return 'UNAVAILABLE'
  if (typeof value === 'string') return value
  if (typeof value === 'number' || typeof value === 'boolean') {
    return String(value)
  }
  try {
    return JSON.stringify(value)
  } catch {
    return '[Unserializable value]'
  }
}

export class CandidateCardErrorBoundary extends React.Component<
  { candidateId: string; children: React.ReactNode },
  { hasError: boolean; message: string }
> {
  constructor(props: { candidateId: string; children: React.ReactNode }) {
    super(props)
    this.state = { hasError: false, message: '' }
  }

  static getDerivedStateFromError(error: unknown) {
    return {
      hasError: true,
      message: error instanceof Error ? error.message : String(error),
    }
  }

  render() {
    if (this.state.hasError) {
      return (
        <div
          data-testid={`candidate-card-error-${this.props.candidateId}`}
          className='rounded border border-rose-200 bg-rose-50 px-3 py-2 text-xs text-rose-800'
        >
          <span className='font-mono font-semibold'>
            {this.props.candidateId}
          </span>
          : Lỗi hiển thị dữ liệu ứng viên ({this.state.message})
        </div>
      )
    }
    return this.props.children
  }
}

export function EvidenceCitationsList({
  citations,
}: {
  citations: unknown
}) {
  if (!Array.isArray(citations) || citations.length === 0) return null

  return (
    <div>
      <div className='font-semibold text-slate-900'>Bằng chứng trích dẫn:</div>
      <ul className='mt-1 ml-4 list-disc space-y-1 text-[11px]'>
        {citations.map((ev, idx) => {
          if (typeof ev === 'string') {
            return (
              <li key={idx} className='font-mono text-[10px] break-words'>
                {ev}
              </li>
            )
          }
          if (ev && typeof ev === 'object' && !Array.isArray(ev)) {
            const obj = ev as Record<string, unknown>
            const hasKnownKeys =
              'msg_id' in obj ||
              'tool' in obj ||
              'claim' in obj ||
              'verified_by_output' in obj
            if (!hasKnownKeys) {
              return (
                <li key={idx} className='font-mono text-[10px] break-words'>
                  {safeFormatUnknown(obj)}
                </li>
              )
            }
            const verified = obj.verified_by_output
            const toolStr =
              typeof obj.tool === 'string' && obj.tool.trim()
                ? obj.tool.trim()
                : null
            const msgIdStr =
              typeof obj.msg_id === 'string' && obj.msg_id.trim()
                ? obj.msg_id.trim()
                : null
            const claimStr =
              typeof obj.claim === 'string'
                ? obj.claim
                : obj.claim !== undefined && obj.claim !== null
                  ? safeFormatUnknown(obj.claim)
                  : null

            return (
              <li key={idx} className='space-y-0.5 break-words'>
                <div className='flex flex-wrap items-center gap-1.5'>
                  {verified === true ? (
                    <Badge
                      variant='outline'
                      className='border-emerald-200 bg-emerald-50 px-1.5 py-0 text-[9px] text-emerald-700'
                    >
                      verified_by_output: true
                    </Badge>
                  ) : verified === false ? (
                    <Badge
                      variant='outline'
                      className='border-rose-200 bg-rose-50 px-1.5 py-0 text-[9px] text-rose-700'
                    >
                      verified_by_output: false
                    </Badge>
                  ) : (
                    <Badge
                      variant='outline'
                      className='border-slate-200 bg-slate-100 px-1.5 py-0 text-[9px] text-slate-600'
                    >
                      verified_by_output: UNKNOWN
                    </Badge>
                  )}
                  {toolStr && (
                    <code className='rounded bg-slate-100 px-1 py-0 font-mono text-[10px] text-slate-800'>
                      {toolStr}
                    </code>
                  )}
                  {msgIdStr && (
                    <code className='font-mono text-[10px] text-slate-500'>
                      msg_id: {msgIdStr}
                    </code>
                  )}
                </div>
                {claimStr !== null && (
                  <div className='text-[11px] text-slate-800'>{claimStr}</div>
                )}
              </li>
            )
          }
          return (
            <li key={idx} className='font-mono text-[10px] text-slate-500'>
              {safeFormatUnknown(ev)}
            </li>
          )
        })}
      </ul>
    </div>
  )
}

export function SafeValueList({
  title,
  items,
  tone = 'neutral',
}: {
  title: string
  items: unknown
  tone?: 'neutral' | 'rose'
}) {
  if (!Array.isArray(items) || items.length === 0) return null
  return (
    <div>
      <div
        className={`font-semibold ${
          tone === 'rose' ? 'text-rose-800' : 'text-slate-900'
        }`}
      >
        {title}
      </div>
      <ul
        className={`mt-0.5 ml-4 list-disc space-y-0.5 ${
          tone === 'rose' ? 'text-rose-700' : 'text-slate-700'
        }`}
      >
        {items.map((item, idx) => (
          <li key={idx} className='break-words'>
            {safeFormatUnknown(item)}
          </li>
        ))}
      </ul>
    </div>
  )
}

export function CandidateDetailPanel({
  cand,
}: {
  cand: LearningCandidateEntry
}) {
  return (
    <div className='mt-2 space-y-2 rounded border border-slate-200 bg-slate-50 p-2.5 text-[11px] text-slate-700'>
      {cand.cue && (
        <div>
          <span className='font-semibold text-slate-900'>Cue / Ngữ cảnh: </span>
          <span className='break-words'>{cand.cue}</span>
        </div>
      )}
      {cand.generalized_lesson && (
        <div>
          <span className='font-semibold text-slate-900'>
            Bài học tổng quát:{' '}
          </span>
          <span className='break-words'>{cand.generalized_lesson}</span>
        </div>
      )}

      <SafeValueList
        title='Điều kiện áp dụng:'
        items={cand.applicability_conditions}
      />

      <EvidenceCitationsList citations={cand.evidence_citations} />

      <SafeValueList
        title='Claim chưa có bằng chứng (Unsupported claims):'
        items={cand.unsupported_claims}
        tone='rose'
      />

      <SafeValueList
        title='Giả thuyết / Khuyến nghị (Hypotheses / Recommendations):'
        items={cand.hypotheses_or_recommendations ?? cand.hypotheses}
      />

      <SafeValueList
        title='Tham chiếu trace nguồn (Source trace refs):'
        items={cand.source_trace_refs ?? cand.evidence_refs}
      />

      <div className='flex flex-wrap gap-x-4 gap-y-1 border-t border-slate-200 pt-1.5 text-[10px] text-slate-600'>
        <span>
          schema_valid:{' '}
          <code>
            {cand.schema_valid === undefined ? 'UNKNOWN' : String(cand.schema_valid)}
          </code>
        </span>
        <span>
          admission_status:{' '}
          <code>{cand.admission_status || 'UNKNOWN'}</code>
        </span>
        <span>
          admission_actor:{' '}
          <code>{cand.admission_actor || 'UNKNOWN'}</code>
        </span>
        {cand.admission_reason && (
          <span>admission_reason: {cand.admission_reason}</span>
        )}
        <span>
          retrieval:{' '}
          <code>{cand.retrieval_status || 'UNKNOWN'}</code>
        </span>
        <span>
          application:{' '}
          <code>{cand.application_status || 'UNKNOWN'}</code>
        </span>
        {cand.validation_reason && (
          <span>validation_reason: {cand.validation_reason}</span>
        )}
        {cand.verification_reason && (
          <span>verification_reason: {cand.verification_reason}</span>
        )}
        {cand.quarantine_reason && (
          <span className='text-amber-800'>
            quarantine_reason: {cand.quarantine_reason}
          </span>
        )}
        {cand.stale_reason && (
          <span className='text-amber-800'>stale_reason: {cand.stale_reason}</span>
        )}
        <span>
          sha256:{' '}
          <code>{cand.sha256 ? cand.sha256 : 'UNAVAILABLE'}</code>
        </span>
        <span>
          raw_trace_sha256:{' '}
          <code>
            {cand.provenance?.raw_trace_sha256
              ? cand.provenance.raw_trace_sha256
              : 'UNAVAILABLE'}
          </code>
        </span>
        {cand.derived_from && (
          <span>
            derived_from: <code>{cand.derived_from}</code>
          </span>
        )}
        {cand.lineage && (
          <span>
            lineage: <code>{safeFormatUnknown(cand.lineage)}</code>
          </span>
        )}
      </div>
    </div>
  )
}
