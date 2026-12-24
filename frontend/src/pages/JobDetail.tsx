import { useEffect, useRef, type Ref } from 'react'
import { useQuery, useMutation, useQueryClient } from '@tanstack/react-query'
import { Link, useLocation } from 'react-router-dom'
import { useTranslation } from 'react-i18next'
import {
  getJob, getJobExplanation, markSeen, setJobAvailability, updateJobApplicationStatus,
  type Job, type JobExplanation, type ExplanationReason,
} from '../api/client'
import { Button, Card, Chip, LoadingState, useToast } from '../components'
import { contractLabel, daysAgo, distanceLabel, formatDateTime, httpUrl, placeLabel } from '../utils'
import { refreshList } from './jobs/refreshList'
import { useReviewKeys } from './jobs/useReviewKeys'

function OverallScore({ score }: { score: number }) {
  const { t } = useTranslation()
  const color = score >= 70 ? 'var(--color-success)' : score >= 45 ? 'var(--color-warning)' : 'var(--color-muted)'
  return (
    <div style={{ display: 'flex', alignItems: 'center', gap: '0.75rem' }}>
      <span style={{ fontSize: '0.85rem', color: 'var(--color-muted)' }}>{t('jobDetail.overallMatch')}</span>
      <span style={{ fontSize: '1.25rem', fontWeight: 'var(--font-weight-bold)', color }}>{t('jobDetail.scoreOutOf', { score })}</span>
    </div>
  )
}

function ReasonList({ title, reasons }: { title: string; reasons: ExplanationReason[] }) {
  if (reasons.length === 0) return null
  return (
    <div style={{ marginBottom: '0.85rem' }}>
      <div style={{ fontSize: '0.75rem', fontWeight: 'var(--font-weight-semibold)', color: 'var(--color-muted)', letterSpacing: '0.06em', marginBottom: '0.4rem' }}>
        {title.toUpperCase()}
      </div>
      <ul style={{ margin: 0, padding: 0, listStyle: 'none' }}>
        {reasons.map((r, i) => (
          <li key={i} style={{ fontSize: '0.85rem', padding: '0.25rem 0', display: 'flex', gap: '0.5rem', alignItems: 'flex-start' }}>
            <span>{r.emoji}</span>
            <span style={{ color: 'var(--color-text)' }}>{r.text}</span>
          </li>
        ))}
      </ul>
    </div>
  )
}

// Factors with a translated label (jobDetail.factors.<key>); any other key shows as sent.
// seniority_match and experience_fit: searches stored before level_fit replaced them (ADR 0041).
const KNOWN_FACTORS = new Set(['location_fit', 'domain_relevance', 'skills_match', 'level_fit', 'seniority_match', 'experience_fit'])

export function MatchFactorsSection({ factors }: { factors: Record<string, number> | undefined | null }) {
  const { t } = useTranslation()
  const entries = Object.entries(factors ?? {}).filter(([, v]) => typeof v === 'number')
  if (entries.length === 0) return null

  return (
    <Card title={t('jobDetail.factors.title')} style={{ marginBottom: 'var(--space-4)' }}>
      <div style={{ display: 'flex', flexDirection: 'column', gap: '0.5rem' }}>
        {entries.map(([key, value]) => {
          const pct = Math.max(0, Math.min(100, Math.round(value * 100)))
          return (
            <div key={key}>
              <div style={{ display: 'flex', justifyContent: 'space-between', fontSize: '0.8rem', marginBottom: '0.2rem' }}>
                <span style={{ color: 'var(--color-text)' }}>{KNOWN_FACTORS.has(key) ? t(`jobDetail.factors.${key}`) : key}</span>
                <span style={{ color: 'var(--color-muted)' }}>{pct}%</span>
              </div>
              <div style={{ height: '6px', borderRadius: 'var(--radius-pill)', background: 'var(--color-border)', overflow: 'hidden' }}>
                <div style={{ height: '100%', width: `${pct}%`, background: 'var(--color-accent)' }} />
              </div>
            </div>
          )
        })}
      </div>
    </Card>
  )
}

function ExplanationSection({ expl }: { expl: JobExplanation }) {
  const { t } = useTranslation()
  const isRejected = expl.filter_result === 'rejected'
  const hasReasons = (
    expl.positive_reasons.length > 0 ||
    expl.concerns.length > 0 ||
    expl.rejection_reasons.length > 0
  )

  return (
    <Card
      style={{ marginBottom: 'var(--space-4)' }}
      title={isRejected ? t('jobDetail.explanation.whyRejected') : t('jobDetail.explanation.whyThisJob')}
      actions={
        <span style={{
          fontSize: '0.8rem',
          fontWeight: 'var(--font-weight-semibold)',
          padding: '0.2rem 0.65rem',
          borderRadius: 'var(--radius-pill)',
          background: isRejected ? 'color-mix(in srgb, var(--color-error) 13%, transparent)' : 'color-mix(in srgb, var(--color-success) 13%, transparent)',
          color: isRejected ? 'var(--color-error)' : 'var(--color-success)',
          border: `1px solid color-mix(in srgb, ${isRejected ? 'var(--color-error)' : 'var(--color-success)'} 27%, transparent)`,
        }}>
          {isRejected ? t('jobDetail.explanation.rejected') : t('jobDetail.explanation.accepted')}
        </span>
      }
    >
      {hasReasons ? (
        <>
          {expl.positive_reasons.length > 0 && (
            <ReasonList title={t('jobDetail.explanation.positive')} reasons={expl.positive_reasons} />
          )}
          {expl.concerns.length > 0 && (
            <ReasonList title={t('jobDetail.explanation.concerns')} reasons={expl.concerns} />
          )}
          {expl.rejection_reasons.length > 0 && (
            <ReasonList title={t('jobDetail.explanation.rejections')} reasons={expl.rejection_reasons} />
          )}
        </>
      ) : (
        <div style={{ fontSize: '0.85rem', color: 'var(--color-muted)' }}>
          {t('jobDetail.explanation.unknown')}
        </div>
      )}
    </Card>
  )
}

// Labels: jobDetail.applicationStatus.<value> ("none" for no status).
const APPLICATION_STATUSES: { value: string | null; color: string }[] = [
  { value: null,        color: 'var(--color-muted)' },
  { value: 'to_apply',  color: 'var(--color-accent)' },
  { value: 'applied',   color: 'var(--color-warning)' },
  { value: 'waiting',   color: 'var(--color-warning)' },
  { value: 'interview', color: 'var(--color-success)' },
  { value: 'accepted',  color: 'var(--color-success)' },
  { value: 'rejected',  color: 'var(--color-error)' },
  { value: 'denied',    color: 'var(--color-error)' },
  { value: 'withdrawn', color: 'var(--color-muted)' },
]

/** Saves an offer's application status, for the button, the status list and the "a" key. */
function useApplicationStatus(id: string) {
  const { t } = useTranslation()
  const toast = useToast()
  const queryClient = useQueryClient()
  const { mutate, isPending } = useMutation({
    mutationFn: (status: string | null) => updateJobApplicationStatus(id, status),
    onSuccess: (updated) => {
      queryClient.setQueryData(['job', id], updated)
      refreshList(queryClient)
    },
    onError: () => toast.show({ message: t('jobDetail.applicationStatus.failed'), tone: 'danger' }),
  })
  return { setStatus: mutate, isPending }
}

/** An offer shown is an offer seen. The lists keep it in place; only the counts are read again. */
function useMarkSeen(job: Job | undefined) {
  const queryClient = useQueryClient()
  const { mutate } = useMutation({
    mutationFn: markSeen,
    onSuccess: (_, id) => {
      const seen = (o: Job) => (o.id === id ? { ...o, is_new: false } : o)
      queryClient.setQueryData<Job>(['job', id], o => o && seen(o))
      queryClient.setQueriesData<Job[]>({ queryKey: ['jobs'] }, list => list?.map(seen))
      // A list still on its way was read before the offer was seen: ask again.
      if (queryClient.isFetching({ queryKey: ['jobs'] })) {
        void queryClient.cancelQueries({ queryKey: ['jobs'] })
          .then(() => queryClient.invalidateQueries({ queryKey: ['jobs'] }))
      }
      void queryClient.invalidateQueries({ queryKey: ['jobs-count'] })
    },
  })
  const newId = job?.is_new ? job.id : undefined
  useEffect(() => { if (newId !== undefined) mutate(newId) }, [mutate, newId])
}

interface StatusProps { job: Job; setStatus: (status: string | null) => void; isPending: boolean }

function ApplicationStatusSection({ job, setStatus, isPending }: StatusProps) {
  const { t } = useTranslation()
  const statusLabel = (value: string | null) => t(`jobDetail.applicationStatus.${value ?? 'none'}`)

  const current = APPLICATION_STATUSES.find(s => s.value === job.application_status) ?? APPLICATION_STATUSES[0]

  return (
    <Card style={{ marginBottom: 'var(--space-4)' }}>
      <div style={{ fontSize: '0.75rem', fontWeight: 'var(--font-weight-semibold)', color: 'var(--color-muted)', letterSpacing: '0.06em', marginBottom: 'var(--space-3)' }}>
        {t('jobDetail.applicationStatus.title')}
      </div>
      <div style={{ display: 'flex', gap: '0.4rem', flexWrap: 'wrap' }}>
        {APPLICATION_STATUSES.map(s => {
          const isActive = s.value === job.application_status
          return (
            <button
              key={String(s.value)}
              disabled={isPending || isActive}
              onClick={() => setStatus(s.value)}
              style={{
                border: `1px solid ${isActive ? s.color : 'var(--color-border)'}`,
                borderRadius: 'var(--radius-pill)',
                padding: '0.25rem 0.75rem',
                fontSize: '0.8rem',
                fontWeight: isActive ? 'var(--font-weight-bold)' : 'var(--font-weight-normal)',
                background: isActive ? `color-mix(in srgb, ${s.color} 13%, transparent)` : 'transparent',
                color: isActive ? s.color : 'var(--color-muted)',
                cursor: isActive || isPending ? 'default' : 'pointer',
                transition: 'all 0.12s',
              }}
            >
              {statusLabel(s.value)}
            </button>
          )
        })}
      </div>
      {job.application_status && (
        <div style={{ marginTop: '0.6rem', fontSize: '0.78rem', color: current.color, fontWeight: 'var(--font-weight-semibold)' }}>
          {t('jobDetail.applicationStatus.current', { status: statusLabel(current.value) })}
        </div>
      )}
    </Card>
  )
}

// Where the offer was seen (issue #86): every source that listed it, linked when its
// address is known, so a duplicate across France Travail and Indeed shows once.
export function SeenOn({ job }: { job: Job }) {
  const { t } = useTranslation()
  const sightings = job.provenance?.length ? job.provenance : [{ source: job.source, url: null }]
  const name = (source: string) => t(`settings.sources.names.${source}`, { defaultValue: source })
  return (
    <span>
      {t('jobDetail.header.seenOn')}{' '}
      {sightings.map((p, i) => {
        const url = httpUrl(p.url)
        return (
          <span key={p.source}>
            {i > 0 && ', '}
            {url ? <a href={url} target="_blank" rel="noopener noreferrer">{name(p.source)}</a> : name(p.source)}
          </span>
        )
      })}
    </span>
  )
}

// Whether the offer is still open (issue #86): an expired offer says why, and the user can
// report an offer as no longer available, or undo that report.
export function AvailabilitySection({ job }: { job: Job }) {
  const { t } = useTranslation()
  const toast = useToast()
  const queryClient = useQueryClient()
  const { mutate, isPending } = useMutation({
    mutationFn: (available: boolean) => setJobAvailability(job.id, available),
    onSuccess: updated => {
      queryClient.setQueryData(['job', job.id], updated)
      refreshList(queryClient)
    },
    onError: () => toast.show({ message: t('jobDetail.availability.failed'), tone: 'danger' }),
  })
  const expired = job.status === 'expired'
  return (
    <div
      role={expired ? 'status' : undefined}
      style={{
        display: 'flex', alignItems: 'center', justifyContent: 'space-between', gap: 'var(--space-3)', flexWrap: 'wrap',
        marginBottom: 'var(--space-4)', fontSize: 'var(--font-size-sm)',
        color: expired ? 'var(--color-warning)' : 'var(--color-muted)',
      }}
    >
      <span>
        {expired
          ? t(`jobDetail.availability.expired.${job.expiry_reason ?? 'not_seen'}`, {
              when: job.expired_at ? formatDateTime(job.expired_at) : '',
            })
          : job.valid_through ? t('jobDetail.availability.openUntil', { when: formatDateTime(job.valid_through) }) : null}
      </span>
      {(!expired || job.expiry_reason === 'user_report') && (
        <Button variant="ghost" disabled={isPending} onClick={() => mutate(expired)}>
          {t(expired ? 'jobDetail.availability.undo' : 'jobDetail.availability.report')}
        </Button>
      )}
    </div>
  )
}

/** The offer's page at its source, if it has one. */
const originalLink = (job: Job) => httpUrl(job.apply_url) ?? httpUrl(job.canonical_url)

function JobHeader({ job, overallScore, heading: Heading, linkRef, setStatus, isPending }: StatusProps & {
  overallScore: number | null
  heading: 'h1' | 'h2'
  linkRef: Ref<HTMLAnchorElement>
}) {
  const { t } = useTranslation()
  const age = daysAgo(job.published_at)
  const originalUrl = originalLink(job)

  return (
    <Card style={{ marginBottom: 'var(--space-4)' }}>
      <div style={{ marginBottom: '0.75rem' }}>
        <Heading style={{ margin: '0 0 0.35rem', fontSize: '1.35rem', fontWeight: 'var(--font-weight-bold)' }}>
          {job.title || t('jobDetail.header.noTitle')}
        </Heading>
        <div style={{ fontSize: '0.88rem', color: 'var(--color-muted)' }}>
          {[job.company, placeLabel(job), distanceLabel(job)].filter(Boolean).join(' · ')}
          {age !== null ? t('jobDetail.header.daysAgo', { days: age }) : ''}
          {' · '}<SeenOn job={job} />
        </div>
      </div>

      {overallScore !== null && (
        <div style={{ marginBottom: '0.85rem' }}>
          <OverallScore score={overallScore} />
        </div>
      )}

      <div style={{ display: 'flex', gap: '0.4rem', flexWrap: 'wrap', marginBottom: '1rem' }}>
        {job.remote && <Chip tone="accent">{t('jobDetail.header.remote')}</Chip>}
        {job.countries.map(c => <Chip key={c}>{c}</Chip>)}
        {job.employment_type && (
          <Chip>{contractLabel(job.employment_type, t)}</Chip>
        )}
        {job.skills.map(sk => <Chip key={sk}>{sk}</Chip>)}
      </div>

      {(job.salary_min || job.salary_max) && (
        <div style={{ fontSize: '0.85rem', color: 'var(--color-text)', marginBottom: '0.75rem' }}>
          {t('jobDetail.header.salary', { range: [job.salary_min, job.salary_max].filter(Boolean).join(' – '), currency: job.salary_currency })}
        </div>
      )}

      <div style={{ display: 'flex', gap: 'var(--space-2)', flexWrap: 'wrap', alignItems: 'center' }}>
        {originalUrl && (
          <a
            ref={linkRef}
            href={originalUrl}
            target="_blank"
            rel="noopener noreferrer"
            className="fyj-btn fyj-btn--primary"
          >
            {t('jobDetail.header.viewOriginal')}
          </a>
        )}
        {!job.application_status && (
          <Button disabled={isPending} onClick={() => setStatus('to_apply')}>{t('jobDetail.applicationStatus.to_apply')}</Button>
        )}
      </div>
    </Card>
  )
}

function DescriptionSection({ description }: { description: string }) {
  const { t } = useTranslation()
  return (
    <Card title={t('jobDetail.description')}>
      <div style={{
        fontSize: '0.85rem',
        lineHeight: '1.65',
        color: 'var(--color-muted)',
        whiteSpace: 'pre-wrap',
        marginTop: 'var(--space-3)',
      }}>
        {description}
      </div>
    </Card>
  )
}

/** One offer. `backTo` is the list's address when the offer takes the list's place. */
export default function JobDetail({ id, backTo }: { id: string; backTo?: string }) {
  const { t } = useTranslation()
  const { search } = useLocation()   // the list's filters
  const linkRef = useRef<HTMLAnchorElement>(null)
  const { setStatus, isPending } = useApplicationStatus(id)

  const { data: job, isLoading: jobLoading, error: jobError } = useQuery({
    queryKey: ['job', id],
    queryFn: () => getJob(id),
  })

  const { data: expl, isLoading: explLoading } = useQuery({
    queryKey: ['job-explanation', id],
    queryFn: () => getJobExplanation(id),
  })

  useMarkSeen(job)
  useReviewKeys({
    onOriginal: () => linkRef.current?.click(),
    onApply: () => { if (job && !job.application_status && !isPending) setStatus('to_apply') },
  })

  if (jobLoading) return <LoadingState />
  if (jobError) return (
    <div style={{ padding: '2rem' }}>
      <div style={{ color: 'var(--color-error)', marginBottom: '1rem' }}>{t('jobDetail.notFound')}</div>
      <Link to={backTo ?? `/jobs${search}`} style={{ color: 'var(--color-accent)' }}>{t('jobDetail.backToJobs')}</Link>
    </div>
  )
  if (!job) return null

  const overallScore = expl?.overall_score ?? (
    job.score?.final_score !== null && job.score?.final_score !== undefined
      ? Math.round(job.score.final_score * 100)
      : null
  )

  return (
    <div>
      {backTo && (
        <div style={{ marginBottom: '1rem' }}>
          <Link to={backTo} style={{ color: 'var(--color-muted)', textDecoration: 'none', fontSize: '0.85rem' }}>{t('jobDetail.breadcrumb')}</Link>
        </div>
      )}

      <JobHeader
        job={job} overallScore={overallScore} heading={backTo ? 'h1' : 'h2'} linkRef={linkRef}
        setStatus={setStatus} isPending={isPending}
      />

      <AvailabilitySection job={job} />

      <ApplicationStatusSection job={job} setStatus={setStatus} isPending={isPending} />


      {!explLoading && expl && <ExplanationSection expl={expl} />}

      {!explLoading && expl && <MatchFactorsSection factors={expl.score?.factors} />}


      {job.description && <DescriptionSection description={job.description} />}
    </div>
  )
}
