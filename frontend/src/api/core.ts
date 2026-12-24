import { api } from './http'
import type { Dashboard, EscoSuggestion, Job, PipelineRun, Profile, ProfileReview, RunStats, ScoreBreakdown } from './types'

// ---- Live pipeline progress (SSE) ------------------------------------------

// Mirrors src/api/schemas.py PipelineEventOut — the payload streamed by
// GET /api/pipeline/events. `stats` reuses the same RunStats shape returned
// by GET /pipeline/runs/{id}; this is a live view of that same data, not a
// second representation of pipeline state.
export interface PipelineEvent {
  type: 'pipeline.started' | 'pipeline.progress' | 'pipeline.completed' | 'pipeline.failed' | 'pipeline.snapshot'
  run_id: string
  status: 'running' | 'completed' | 'failed'
  stage: string
  stats: RunStats
  timestamp: string
  error: string | null
}

export const PIPELINE_EVENTS_URL = '/api/pipeline/events'

export interface ExplanationReason {
  emoji: string
  text: string
  kind: 'positive' | 'concern' | 'rejection'
}

export interface JobExplanation {
  job_id: string
  overall_score: number | null
  score: ScoreBreakdown | null   // only `factors` is rendered (Match factors); the rest stays internal
  filter_result: string
  rejection_reason: string | null
  positive_reasons: ExplanationReason[]
  concerns: ExplanationReason[]
  rejection_reasons: ExplanationReason[]
}

// ---- API calls ------------------------------------------------------------

export const getProfile = () => api.get<Profile>('/profile').then(r => r.data)
export const updateProfile = (p: Profile) => api.put<Profile>('/profile', p).then(r => r.data)
// Saves only the review flag (the PUT merges), so confirming never saves unsaved edits.
export const confirmProfileReview = (review: ProfileReview) =>
  api.put<Profile>('/profile', { review: { ...review, pending: false } }).then(r => r.data)

// The filters the Jobs list, its count and its country facets share (issue #253).
export interface JobListFilters {
  source?: string
  country?: string
  department?: string
  remote?: boolean
  q?: string
  min_tier?: string
  include_expired?: boolean
  tracked_only?: boolean
  // Offers not opened yet; with `opened_at` (ISO), also those seen since that time.
  new_only?: boolean
  opened_at?: string
}

// How many offers the Jobs list shows for these filters, all pages together (Phase B B7-C).
export const countJobs = (params: JobListFilters = {}): Promise<number> =>
  api.get<{ count: number }>('/jobs/count', { params }).then(r => r.data.count)

// Mirrors src/api/routes/jobs.py ListStatusOut: why the main list holds what it holds (issue #253).
export interface ListStatus {
  visible_run_id: string | null
  visible_run_completed_at: string | null
  latest_run_id: string | null
  latest_run_status: string | null
  latest_run_outcome: string | null
  previous_list_kept: boolean
  incomplete_sources: Record<string, string>
  carried_by_source: Record<string, number>
  // Offers of a source turned back on since the last search, shown until the next one evaluates them.
  restored_by_source?: Record<string, number>
  listed: number
  source_off: Record<string, number>
  expired: Record<string, number>
}

export const getListStatus = (): Promise<ListStatus | null> =>
  api.get<ListStatus | null>('/jobs/list-status').then(r => r.data)

export const searchEscoSkills = (q: string, lang: 'en' | 'fr' = 'en', limit = 8): Promise<EscoSuggestion[]> =>
  api.get<EscoSuggestion[]>('/esco/skills', { params: { q, lang, limit } }).then(r => r.data)

export const searchEscoOccupations = (q: string, lang: 'en' | 'fr' = 'en', limit = 8): Promise<EscoSuggestion[]> =>
  api.get<EscoSuggestion[]>('/esco/occupations', { params: { q, lang, limit } }).then(r => r.data)

// Mirrors src/api/schemas.py DomainResolutionOut: how the search reads a line-of-work label
// (Phase B B5-C). Nothing is saved.
export interface DomainResolution {
  label: string
  status: 'known' | 'resolved' | 'unresolved'
  families: string[]
}

export const resolveProfileDomains = (labels: string[]): Promise<DomainResolution[]> =>
  api.post<{ labels: DomainResolution[] }>('/profile/domains/resolve', { labels }).then(r => r.data.labels)

export interface FrenchDepartment {
  code: string   // e.g. "83", "2A", "971"
  name: string   // e.g. "Var", "Corse-du-Sud"
}

export const getAllDepartments = (): Promise<FrenchDepartment[]> =>
  api.get<FrenchDepartment[]>('/departments/all').then(r => r.data)

export const searchFrenchDepartments = (q: string, limit = 8): Promise<FrenchDepartment[]> =>
  api.get<FrenchDepartment[]>('/departments', { params: { q, limit } }).then(r => r.data)

export interface PlaceSuggestion {
  name: string
  insee: string
  department: string | null
  department_name: string | null
  lat: number
  lon: number
}

// Offline commune autocomplete (bundled table; nothing leaves the machine).
export const searchPlaces = (q: string, limit = 8): Promise<PlaceSuggestion[]> =>
  api.get<PlaceSuggestion[]>('/geo/places', { params: { q, limit } }).then(r => r.data)

export interface CountryFacet { name: string; count: number }
export interface CountriesResponse { total: number; facets: CountryFacet[] }

// Counts over exactly the offers the list shows for the same filters, the country aside (issue #253).
export const getJobCountries = (params: Omit<JobListFilters, 'country' | 'department'> = {}): Promise<CountriesResponse> =>
  api.get<CountriesResponse>('/jobs/countries', { params }).then(r => r.data)

// ---- Stats page ------------------------------------------------------------
// Mirrors src/api/routes/jobs.py::JobStatsOut — real, DB-derived facets
// scoped to the latest completed run (same scoping as /jobs/countries).

export interface SkillFacet { name: string; count: number }
export interface ScoreTierFacet { tier: string; count: number }
export interface RejectionFacet { stage: string; detail: string; count: number }
export interface TitleCategoryFacet { name: string; count: number }

export interface JobStats {
  total_jobs: number
  skills: SkillFacet[]
  tools: SkillFacet[]
  score_tiers: ScoreTierFacet[]
  rejections: RejectionFacet[]
  title_categories: TitleCategoryFacet[]
}

export const getJobStats = (): Promise<JobStats> =>
  api.get<JobStats>('/jobs/stats').then(r => r.data)

// ---- Backend health (sidebar footer) -------------------------------------

export interface Health {
  status: string
  version?: string
}

export const getHealth = (): Promise<Health> =>
  api.get<Health>('/health').then(r => r.data)

export const getDashboard = () => api.get<Dashboard>('/dashboard').then(r => r.data)

// "Effacer mon activité": clears every application status, reopens every reported offer.
export const eraseActivity = () =>
  api.post<{ application_statuses: number; reports: number }>('/dashboard/erase-activity').then(r => r.data)

export const startRun = () =>
  api.post<{ run_id: string; status: string }>('/pipeline/run').then(r => r.data)

export const getRun = (id: string) => api.get<PipelineRun>(`/pipeline/runs/${id}`).then(r => r.data)
export const listRuns = (limit = 20) =>
  api.get<PipelineRun[]>(`/pipeline/runs?limit=${limit}`).then(r => r.data)

export const getRunJobs = (runId: string, limit = 100, offset = 0) =>
  api.get<Job[]>(`/pipeline/runs/${runId}/jobs?limit=${limit}&offset=${offset}`).then(r => r.data)

export const listJobs = (params?: {
  source?: string
  country?: string
  department?: string
  remote?: boolean
  q?: string
  // Phase 5: presentation-only visibility floor (never deletes/filters
  // storage) — 'exceptional' | 'excellent' | 'strong' | 'relevant' |
  // 'low_priority'. Omit to see every scored job.
  min_tier?: string
  // Also list offers marked expired (issue #86); hidden by default.
  include_expired?: boolean
  // Offers in the application tracker, whatever the run (issue #253).
  tracked_only?: boolean
  // Offers not opened yet, and those seen since `opened_at`.
  new_only?: boolean
  opened_at?: string
  limit?: number
  offset?: number
}) => api.get<Job[]>('/jobs', { params }).then(r => r.data)

// The user reports an offer as no longer available, or available after all (issue #86).
export const setJobAvailability = (id: string, available: boolean) =>
  api.post<Job>(`/jobs/${id}/availability`, { available }).then(r => r.data)

export const getJob = (id: string) => api.get<Job>(`/jobs/${id}`).then(r => r.data)
// The user opened this offer: it is no longer new.
export const markSeen = (id: string): Promise<void> => api.put(`/jobs/${id}/seen`).then(() => undefined)
// Marks the new offers listed for this tier and stored up to that time; 409 when a search finished since.
export const markAllSeen = (storedBefore: string, minTier: string) =>
  api.post<{ marked: number }>('/jobs/seen', { stored_before: storedBefore, min_tier: minTier }).then(r => r.data)
export const getJobExplanation = (id: string) =>
  api.get<JobExplanation>(`/jobs/${id}/explanation`).then(r => r.data)
export const updateJobApplicationStatus = (id: string, status: string | null) =>
  api.patch<Job>(`/jobs/${id}/application-status`, { application_status: status }).then(r => r.data)

// ---- Scan state (issue #81) ------------------------------------------------
// Reported by the HelloWork scan status. `state` comes from the
// backend's persisted checkpoint: 'paused' survives restarts and 'interrupted'
// (shutdown/crash) too; the scan that follows the next search continues either (issue #344).

// 'rate_limited': stopped on the source's 429 (F6.4); a search after its cooldown continues it.
export type ScanState = 'idle' | 'running' | 'pausing' | 'paused' | 'interrupted' | 'rate_limited'

export interface ScanResumed {
  scan_id: string | null
  exec_id: string | null
}
