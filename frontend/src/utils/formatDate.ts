import i18n from '../i18n'

// Dates follow the UI language (French), not the browser's.
function dateLocale(): string {
  return i18n.language
}

export function formatDateTime(iso: string): string {
  return new Date(iso).toLocaleString(dateLocale())
}

export function formatTime(iso: string): string {
  return new Date(iso).toLocaleTimeString(dateLocale())
}

/** Whole days between now and `iso`, or null when there's no date. */
export function daysAgo(iso: string | null | undefined): number | null {
  if (!iso) return null
  return Math.floor((Date.now() - new Date(iso).getTime()) / 86400000)
}
