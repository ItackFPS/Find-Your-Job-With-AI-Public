import i18n from '../i18n'

/** Formats a duration in seconds for reading (issue #345): "45 s" under a minute, "10 min" under an
 *  hour, else "2 h 19 min" (or "2 h"). Non-positive/missing → "–". */
export function formatDuration(seconds: number | null | undefined): string {
  if (typeof seconds !== 'number' || !Number.isFinite(seconds) || seconds <= 0) return '–'
  if (seconds < 59.5) return i18n.t('common.duration.seconds', { count: Math.max(1, Math.round(seconds)) })
  const minutes = Math.round(seconds / 60)
  if (minutes < 60) return i18n.t('common.duration.minutes', { count: minutes })
  const hours = Math.floor(minutes / 60)
  const rest = minutes % 60
  return rest > 0
    ? i18n.t('common.duration.hoursMinutes', { hours, minutes: rest })
    : i18n.t('common.duration.hours', { count: hours })
}

/** A finished run's real duration (Phase B B7-B): its wall clock, completed_at - started_at, which
 *  covers the journal, expiry and saving too. Falls back to the internal duration when a timestamp
 *  is missing. */
export function runWallSeconds(run: { started_at?: string | null; completed_at?: string | null;
  stats?: { duration_seconds?: number } }): number | null {
  if (run.started_at && run.completed_at) {
    const seconds = (new Date(run.completed_at).getTime() - new Date(run.started_at).getTime()) / 1000
    if (Number.isFinite(seconds) && seconds > 0) return seconds
  }
  return run.stats?.duration_seconds ?? null
}

/** Formats the elapsed time between two ISO timestamps, or "–" while `endIso` is still null. */
export function formatElapsedBetween(startIso: string, endIso: string | null): string {
  if (!endIso) return '–'
  const seconds = (new Date(endIso).getTime() - new Date(startIso).getTime()) / 1000
  return formatDuration(seconds)
}
