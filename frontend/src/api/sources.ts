import { api } from './http'
import type { ScanState } from './core'

// ---- HelloWork -------------------------------------------------------------
// Runs decoupled from the main pipeline because a full
// scan takes ~30 minutes — see src/hellowork/scanner.py.

export interface HelloWorkScanStats {
  collector_errors: number
  /** First few error messages, so the reason is visible, not just the count (older scans: absent). */
  collector_error_samples?: string[]
  collection_duration_seconds: number
  metier_slugs_queried: number | null
}

export interface HelloWorkScanRun {
  id: string
  started_at: string
  completed_at: string | null
  status: 'running' | 'completed' | 'failed' | 'paused' | 'interrupted'
  jobs_found: number
  jobs_new: number
  error: string | null
  stats: HelloWorkScanStats | null
}

// The slug total is only known once the scan resolves it from the network,
// so progress is a count, never a percentage.
export interface HelloWorkScanProgress {
  slugs_completed: number
  updated_at: string | null
}

export interface HelloWorkStatus {
  enabled: boolean
  waiting: number
  last_scan: HelloWorkScanRun | null
  is_scanning: boolean
  state?: ScanState
  progress?: HelloWorkScanProgress | null
  // When a rate-limited scan resumes by itself (state 'rate_limited', F6.4).
  resume_after?: string | null
}

export const getHelloWorkStatus = () =>
  api.get<HelloWorkStatus>('/hellowork/status').then(r => r.data)

export const listHelloWorkScans = (limit = 10) =>
  api.get<HelloWorkScanRun[]>(`/hellowork/scans?limit=${limit}`).then(r => r.data)

// ---- Settings › onboarding (issue #82) -----------------------------------

export interface OnboardingState {
  started: boolean
  step: number
  completed: boolean
  profile_saved: boolean
}
export const getOnboarding = () =>
  api.get<OnboardingState>('/settings/onboarding').then(r => r.data)
export const updateOnboarding = (changes: Partial<Pick<OnboardingState, 'step' | 'completed'>>) =>
  api.put<OnboardingState>('/settings/onboarding', changes).then(r => r.data)

// Settings › Data (issue #86): database size and removing old expired offers.
export interface DataSettings {
  database_bytes: number
  offers: { active: number; expired: number }
  removable_expired: Record<'30' | '90' | '180', number>
  // free space inside the file (dropped tables, deleted rows) that compacting gives back
  reclaimable_bytes?: number
  backups: { name: string; bytes: number }[]
  cleanup: {
    state: 'idle' | 'running' | 'done' | 'failed'
    removed?: number
    bytes_before?: number
    bytes_after?: number
    backup?: string | null
    compacted?: boolean
    error?: string
  }
}

export const getDataSettings = () => api.get<DataSettings>('/settings/data').then(r => r.data)
export const startDataCleanup = (olderThanDays: number) =>
  api.post<DataSettings['cleanup']>('/settings/data/cleanup', { older_than_days: olderThanDays }).then(r => r.data)
