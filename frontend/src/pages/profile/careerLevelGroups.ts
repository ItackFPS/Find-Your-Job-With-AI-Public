import type { CareerLevel } from '../../api/client'

// The Profile page offers four career choices; each stands for the stored levels it groups
// (the backend keeps the eight levels and expands a partial group the same way).
export const CAREER_GROUPS: Record<string, CareerLevel[]> = {
  internship: ['internship'],
  alternance: ['alternance'],
  junior: ['graduate', 'junior'],
  senior: ['mid', 'senior', 'lead', 'manager'],
}

export const CAREER_GROUP_KEYS = Object.keys(CAREER_GROUPS)

/** The choices to show ticked: every group with at least one stored level. */
export function levelsToGroups(levels: readonly string[]): string[] {
  return CAREER_GROUP_KEYS.filter(g => CAREER_GROUPS[g].some(l => levels.includes(l)))
}

/** The stored levels for the ticked choices, in ascending order. */
export function groupsToLevels(groups: readonly string[]): CareerLevel[] {
  return CAREER_GROUP_KEYS.filter(g => groups.includes(g)).flatMap(g => CAREER_GROUPS[g])
}
