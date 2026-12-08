import { setGenerationToken } from './generation'
import { api } from './http'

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
