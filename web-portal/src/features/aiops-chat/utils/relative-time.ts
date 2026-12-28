import { useSyncExternalStore } from 'react'

const MINUTE_MS = 60_000
const HOUR_MS = 3_600_000
const DAY_MS = 86_400_000

// Shared 1-minute ticker across all mounted timestamp leaves (no per-message timers).
let currentNowMs = Date.now()
let tickerId: ReturnType<typeof setInterval> | null = null
const listeners = new Set<() => void>()

function subscribe(listener: () => void): () => void {
  listeners.add(listener)
  if (listeners.size === 1 && tickerId === null) {
    currentNowMs = Date.now()
    tickerId = setInterval(() => {
      currentNowMs = Date.now()
      for (const cb of listeners) cb()
    }, MINUTE_MS)
  }
  return () => {
    listeners.delete(listener)
    if (listeners.size === 0 && tickerId !== null) {
      clearInterval(tickerId)
      tickerId = null
    }
  }
}

function getSnapshot(): number {
  return currentNowMs
}

export function useRelativeNowMs(): number {
  return useSyncExternalStore(subscribe, getSnapshot, getSnapshot)
}

/**
 * Normalizes OpenCode native timestamps (epoch ms, epoch seconds, or ISO string) to epoch ms.
 */
export function normalizeEpochMs(raw: unknown): number | null {
  if (typeof raw === 'number') {
    if (!Number.isFinite(raw) || raw <= 0) return null
    // Epoch seconds (< 1e11) vs epoch milliseconds
    return raw < 1e11 ? Math.round(raw * 1000) : Math.round(raw)
  }
  if (typeof raw === 'string') {
    const trimmed = raw.trim()
    if (!trimmed) return null
    const asNum = Number(trimmed)
    if (Number.isFinite(asNum) && asNum > 0) {
      return asNum < 1e11 ? Math.round(asNum * 1000) : Math.round(asNum)
    }
    const parsed = Date.parse(trimmed)
    return Number.isFinite(parsed) && parsed > 0 ? parsed : null
  }
  return null
}

export function formatRelativeResponseTime(
  targetMs: number,
  nowMs: number = Date.now()
): string {
  const diffMs = nowMs - targetMs
  if (!Number.isFinite(diffMs) || diffMs < MINUTE_MS) {
    return 'Vừa xong'
  }
  if (diffMs < HOUR_MS) {
    const mins = Math.floor(diffMs / MINUTE_MS)
    return `${mins} phút trước`
  }
  if (diffMs < DAY_MS) {
    const hours = Math.floor(diffMs / HOUR_MS)
    return `${hours} giờ trước`
  }
  const days = Math.floor(diffMs / DAY_MS)
  if (days === 1) {
    return 'Hôm qua'
  }
  return `${days} ngày trước`
}

export function formatExactLocalDateTime(
  targetMs: number,
  timeZone?: string
): string {
  try {
    return new Intl.DateTimeFormat('vi-VN', {
      dateStyle: 'short',
      timeStyle: 'medium',
      ...(timeZone ? { timeZone } : {}),
    }).format(new Date(targetMs))
  } catch {
    return new Date(targetMs).toLocaleString('vi-VN')
  }
}

export interface AssistantMessageTimeInfo {
  time?: {
    created?: unknown
    completed?: unknown
  } | null
  error?: unknown
  finish?: unknown
}

export interface ResolvedAssistantTimestamp {
  kind: 'completed' | 'started'
  timestampMs: number
}

/**
 * Resolves the authoritative completion (or fallback created) timestamp for an assistant message.
 * Returns null when streaming, incomplete/errored/cancelled, or when no valid native timestamp exists.
 */
export function resolveAssistantTimestampInfo(params: {
  messageStatusType?: string
  originalMessage?: AssistantMessageTimeInfo | null
  partMessagesInfo?: Array<AssistantMessageTimeInfo | null | undefined>
}): ResolvedAssistantTimestamp | null {
  const { messageStatusType, originalMessage, partMessagesInfo } = params

  if (messageStatusType === 'running' || messageStatusType === 'incomplete') {
    return null
  }
  if (originalMessage?.error) {
    return null
  }

  let completedMs = normalizeEpochMs(originalMessage?.time?.completed)
  let createdMs = normalizeEpochMs(originalMessage?.time?.created)

  if (partMessagesInfo && partMessagesInfo.length > 0) {
    for (const info of partMessagesInfo) {
      if (!info) continue
      if (info.error) return null
      const pCompleted = normalizeEpochMs(info.time?.completed)
      if (pCompleted !== null && (completedMs === null || pCompleted > completedMs)) {
        completedMs = pCompleted
      }
      const pCreated = normalizeEpochMs(info.time?.created)
      if (pCreated !== null && (createdMs === null || pCreated > createdMs)) {
        createdMs = pCreated
      }
    }
  }

  if (completedMs !== null) {
    return { kind: 'completed', timestampMs: completedMs }
  }
  if (createdMs !== null) {
    return { kind: 'started', timestampMs: createdMs }
  }
  return null
}
