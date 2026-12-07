import { setGenerationToken } from './generation'
import { api } from './http'

// ---- Decision journal (read-only; see docs/adr/0008-decision-journal.md) ----
export interface DecisionEvidence {
  dimension: string
  polarity: 'positive' | 'negative' | 'unknown'
  state: 'satisfied' | 'violated' | 'unknown'
  message: string
  observed: string | null
  expected: string | null
  weight: number | null
  source: { stage: string; rule_id: string; rule_version: string | null; evidence_source: string | null }
  span: { field: string; start: number; end: number; text: string; extractor_id: string } | null
}

export interface DecisionAssessment {
  state: 'accept' | 'review' | 'reject'
  confidence: number
  reasons: string[]
  unknowns: string[]
  mode: 'shadow' | 'active'
  calibrated: boolean
}

// A rule-backed rejection picked by the rejection audit sample (src/decisions/audit.py)
export interface DecisionAudit {
  sampled: boolean
  sampler: string
  stratum: string
  stratum_size: number
  rank_in_stratum: number
  max_open?: number
}

export interface DecisionRecord {
  decision_id: string
  run_id: string
  job_id: string
  decided_at: string
  outcome: 'accepted' | 'rejected' | 'review'
  deciding_stage: string
  strategy_version: string
  fit_score: number | null
  // agreement-based, NOT a verbalised LLM confidence; uncalibrated until calibrated on labelled data
  decision_confidence?: number | null
  confidence_calibrated?: boolean
  signals?: { assessment?: DecisionAssessment; audit?: DecisionAudit } & Record<string, unknown>
  evidence: DecisionEvidence[]
  conflicts: { dimensions: string[]; description: string }[]
  stage_trace: { stage: string; result: string; detail: string | null }[]
  exposure: { rank: number | null; tier: string | null; final_score: number | null } | null
  summary: { supporting: number; against: number; unknown: number; conflicts: number; headline: string }
  job?: { title: string | null; company: string | null; source: string | null; location: string | null }
}

// 404 = no decision recorded for this job (older than the journal): not an error for the UI.
export const getJobDecision = (id: string) =>
  api.get<DecisionRecord>(`/jobs/${id}/decision`).then(r => r.data).catch(err => {
    if (err?.response?.status === 404) return null
    throw err
  })

// Review queue: latest decisions the disagreement engine flagged `review` that the user has not answered
// yet — rejected jobs included, so a doubtful rejection is never silent (docs/adr/0010).
export interface ReviewItem {
  decision: DecisionRecord
  job_stored: boolean
  has_snapshot: boolean
}
export interface ReviewQueuePage { total: number; limit: number; offset: number; items: ReviewItem[] }
export const getReviewQueue = (outcome?: 'accepted' | 'rejected') =>
  api.get<ReviewQueuePage>('/decisions/review-queue', { params: outcome ? { outcome } : {} }).then(r => r.data)
export interface DecisionSnapshot { title?: string | null; company?: string | null; location?: string | null; description?: string | null }
export const getDecisionSnapshot = (decisionId: string) =>
  api.get<DecisionSnapshot>(`/decisions/${decisionId}/snapshot`).then(r => r.data)
// ---- Session and erasure (ADR 0015) ----
export interface SessionState {
  data_epoch: string
  erasure_generation: number
  token: string
}

/** Erase my activity (ADR 0015): the latest erasure job; counts and checks only, never content. */
export interface ErasureStatus {
  state: string | null
  pending: boolean
  running: boolean
  erasure_id?: string
  requested_at?: string
  completed_at?: string | null
  last_state?: string
  last_error?: string | null
  counts?: Record<string, number> | null
  verification?: Record<string, boolean> | null
  lab_present?: boolean
}
export const getErasure = () => api.get<ErasureStatus>('/privacy/erase').then(r => r.data)
// Issue #344 (owner Q5): the tracker is the only choice; calibration answers are always kept, and the
// lab purge is never offered (the API still accepts it).
export const eraseActivity = ({ keep_tracker }: { keep_tracker: boolean }) =>
  api.post<ErasureStatus>('/privacy/erase', { confirm: true, keep_tracker }).then(r => r.data)
export const retryErasure = () => api.post<ErasureStatus>('/privacy/erase/retry').then(r => r.data)

export const getSession = () => api.get<SessionState>('/session').then(r => {
  setGenerationToken(r.data.token)
  return r.data
})
