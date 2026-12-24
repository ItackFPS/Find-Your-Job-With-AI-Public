import { useQuery } from '@tanstack/react-query'
import { countJobs } from '../api/client'

/** The levels the Jobs page lists by default, best first. */
export const TRIAGE_LEVELS = ['exceptional', 'excellent', 'strong', 'relevant'] as const
export type TriageLevel = (typeof TRIAGE_LEVELS)[number]

export interface TriageCounts {
  total: number                          // offers not opened yet, as Nouveautés counts them
  byLevel: Record<TriageLevel, number>   // each offer in its own level only
}

/** Offers not opened yet. `runId`: the latest completed search; nothing is counted before one. */
export function useTriageCounts(runId: string | null) {
  return useQuery({
    // Under 'jobs-count': opening an offer or marking them all as seen refreshes it.
    queryKey: ['jobs-count', 'triage', runId],
    enabled: runId !== null,
    queryFn: async (): Promise<TriageCounts> => {
      // The API counts "this level or better": a level alone is the difference with the one above.
      const upTo = await Promise.all(TRIAGE_LEVELS.map(min_tier => countJobs({ min_tier, new_only: true })))
      const own = TRIAGE_LEVELS.map((level, i) => [level, Math.max(upTo[i] - (upTo[i - 1] ?? 0), 0)])
      return { total: upTo[upTo.length - 1], byLevel: Object.fromEntries(own) }
    },
  })
}
