import { useTranslation } from 'react-i18next'
import { formatDateTime } from '../utils/formatDate'
import { StatusBadge } from './StatusBadge'

const SMALL = { marginTop: '0.25rem', fontSize: 'var(--font-size-xs)', color: 'var(--color-muted)', whiteSpace: 'normal', maxWidth: '28rem' } as const

// One source's collection outcome in a run: completed, partial (errors but jobs came
// back), failed, or skipped (left out before collecting, e.g. no credentials), with
// the reason it gives (a skip, a failure, the first error of a partial run). Runs recorded
// before the status existed show "-". A fixed skip reason with a key is said in the user's
// language; any other reason (an error message, an older run) is shown as recorded.
// A circuit-breaker pause (#274) is said with its failure count and retry date, plus the
// last error as the site gave it (untranslated); a row without them keeps its recorded reason.
export function SourceStatus({ status, reason, reasonKey, pausedUntil, consecutiveFailures, lastError }: {
  status?: string | null; reason?: string | null; reasonKey?: string | null
  pausedUntil?: string | null; consecutiveFailures?: number | null; lastError?: string | null
}) {
  const { t, i18n } = useTranslation()
  if (!status) return <span style={{ color: 'var(--color-muted)' }}>-</span>
  const key = reasonKey ? `sourceStatus.reason.${reasonKey}` : null
  let shown: string | null | undefined = reason
  let detail: string | null = null
  if (reasonKey === 'breaker_paused') {
    if (pausedUntil && consecutiveFailures != null) {
      shown = t('sourceStatus.reason.breaker_paused', { count: consecutiveFailures, when: formatDateTime(pausedUntil) })
      detail = lastError ? t('sourceStatus.lastError', { error: lastError }) : null
    }
  } else if (key && i18n.exists(key)) {
    shown = t(key)
  }
  return (
    <span title={shown ?? undefined}>
      <StatusBadge status={status} />
      {shown && <div style={SMALL}>{shown}</div>}
      {detail && <div style={SMALL}>{detail}</div>}
    </span>
  )
}
