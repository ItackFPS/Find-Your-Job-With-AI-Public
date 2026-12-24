import { Link, useLocation } from 'react-router-dom'
import { useTranslation } from 'react-i18next'
import type { Job } from '../../api/client'
import { distanceLabel, jobFacts, placeLabel } from '../../utils'

const cardStyle: React.CSSProperties = {
  background: 'var(--color-surface)',
  border: '1px solid var(--color-border)',
  borderRadius: 'var(--radius-lg)',
  padding: '0.65rem 0.9rem',
  marginBottom: '0.5rem',
  textDecoration: 'none',
  display: 'block',
  color: 'inherit',
  transition: 'border-color 0.15s',
}

const oneLine: React.CSSProperties = { overflow: 'hidden', textOverflow: 'ellipsis', whiteSpace: 'nowrap' }

function Score({ value }: { value: number }) {
  const { t } = useTranslation()
  const score = Math.round(value * 100)
  const color = score >= 70 ? 'var(--color-success)' : score >= 40 ? 'var(--color-warning)' : 'var(--color-muted)'
  return (
    <span title={t('jobDetail.scoreOutOf', { score })} style={{ color, fontWeight: 'var(--font-weight-bold)' }}>
      {score}
    </span>
  )
}

/** One offer of the list: enough to decide whether to open it. */
export function JobCard({ job, selected = false, dimmed = false }: {
  job: Job
  selected?: boolean
  dimmed?: boolean   // opened during this visit: it keeps its place, less visible
}) {
  const { t } = useTranslation()
  const { search } = useLocation()   // the filters stay in the address
  const border = selected ? 'var(--color-accent)' : 'var(--color-border)'
  const finalScore = job.score?.final_score ?? null
  // Without a distance, the place is the first fact below: it is not repeated here.
  const place = distanceLabel(job) ? placeLabel(job) : null
  return (
    <Link
      to={{ pathname: `/jobs/${job.id}`, search }}
      aria-current={selected || undefined}
      style={{
        ...cardStyle,
        borderColor: border,
        ...(selected && { background: 'color-mix(in srgb, var(--color-accent) 8%, var(--color-surface))' }),
      }}
      onMouseEnter={e => (e.currentTarget.style.borderColor = 'var(--color-accent)')}
      onMouseLeave={e => (e.currentTarget.style.borderColor = border)}
    >
      <div style={{ display: 'flex', justifyContent: 'space-between', gap: '0.75rem' }}>
        <span style={{
          ...oneLine, fontSize: '0.95rem',
          fontWeight: dimmed ? 'var(--font-weight-normal)' : 'var(--font-weight-semibold)',
          color: dimmed ? 'var(--color-muted)' : undefined,
        }}>
          {job.is_new && (
            <span role="img" aria-label={t('jobs.newOffer')} style={{ color: 'var(--color-accent)', marginRight: '0.4rem', fontSize: '0.7rem', verticalAlign: '0.1rem' }}>●</span>
          )}
          {job.title || t('jobs.noTitle')}
        </span>
        {finalScore !== null && <Score value={finalScore} />}
      </div>
      <div style={{ ...oneLine, fontSize: '0.82rem', color: 'var(--color-muted)', marginTop: '0.1rem' }}>
        {[job.company, place].filter(Boolean).join(' · ')}
      </div>
      <div style={{ fontSize: '0.82rem', marginTop: '0.15rem', color: dimmed ? 'var(--color-muted)' : undefined }}>
        {[...jobFacts(job, t), dimmed && t('jobs.seen')].filter(Boolean).join(' · ')}
      </div>
      {/* Issue #253: the tracked view lists offers that left the main list, and say why. */}
      {(job.status === 'expired' || job.source_off) && (
        <div style={{ display: 'flex', gap: '0.5rem', fontSize: '0.75rem', marginTop: '0.2rem' }}>
          {job.status === 'expired' && (
            <span data-testid="badge-expired" style={{ color: 'var(--color-warning)' }}>
              {job.expiry_reason === 'stale' ? t('jobs.badge.stale') : t('jobs.badge.expired')}
            </span>
          )}
          {job.source_off && (
            <span data-testid="badge-source-off" style={{ color: 'var(--color-muted)' }}>{t('jobs.badge.sourceOff')}</span>
          )}
        </div>
      )}
    </Link>
  )
}
