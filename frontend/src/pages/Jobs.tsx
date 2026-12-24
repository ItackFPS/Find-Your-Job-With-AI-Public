import { useState, useEffect, useId, useRef } from 'react'
import { useQuery } from '@tanstack/react-query'
import { listJobs, getJobCountries, countJobs, getListStatus } from '../api/client'
import { useTranslation } from 'react-i18next'
import { Button, EmptyState, ListStatusNotice, LoadingState } from '../components'
import { FiltersMenu } from './jobs/FiltersMenu'
import { JobCard } from './jobs/JobCard'
import { useJobsParams } from './jobs/useJobsParams'
import { ViewTabs } from './jobs/ViewTabs'

const PAGE = 50

export default function Jobs() {
  const { t } = useTranslation()
  const { params, set, clear, activeFilters } = useJobsParams()
  const { view, q, offset } = params
  const panelId = useId()
  const [inputQ, setInputQ] = useState(q)   // the text being typed; `q` is what the list uses
  const appliedQ = useRef(q)

  // The address changed without the field (cleared, or a link to the page): show what it says.
  useEffect(() => {
    if (q === appliedQ.current) return
    appliedQ.current = q
    setInputQ(q)
  }, [q])

  // Search as the person types: after 250 ms without a key, from 2 letters (or none, to clear).
  useEffect(() => {
    if (inputQ === q || inputQ.length === 1) return
    const h = setTimeout(() => {
      appliedQ.current = inputQ
      set({ q: inputQ })
    }, 250)
    return () => clearTimeout(h)
  }, [inputQ, q, set])

  // The filters the list, its counts and its country facets share (issue #253): every number on
  // this page counts exactly the offers the list shows.
  const filters = {
    remote: params.remote,
    min_tier: params.tier !== 'low_priority' ? params.tier : undefined,
    q: q || undefined,
    include_expired: params.expired || undefined,
  }
  const viewFilter = { tracked_only: view === 'tracked' || undefined }
  const countryFilters = { ...filters, ...viewFilter }
  const { data: countries } = useQuery({
    queryKey: ['job-countries', countryFilters],
    queryFn: () => getJobCountries(countryFilters),
    staleTime: 60_000,
  })

  const placeFilters = { ...filters, country: params.country || undefined, department: params.department || undefined }
  const listFilters = { ...placeFilters, ...viewFilter }
  const { data: jobs, isLoading, error } = useQuery({
    queryKey: ['jobs', listFilters, offset],
    queryFn: () => listJobs({ ...listFilters, limit: PAGE, offset }),
  })
  // All pages together, for the tabs, and so "Suivant" stops at the last page (issue #253).
  const allFilters = { ...placeFilters, tracked_only: undefined }
  const { data: allTotal } = useQuery({ queryKey: ['jobs-count', allFilters], queryFn: () => countJobs(allFilters) })
  const trackedFilters = { ...placeFilters, tracked_only: true }
  const { data: trackedTotal } = useQuery({
    queryKey: ['jobs-count', trackedFilters], queryFn: () => countJobs(trackedFilters),
  })
  const counts = { all: allTotal, tracked: trackedTotal }
  const listTotal = counts[view]
  // Why the main list holds what it holds (issue #253): kept list, incomplete sources, carried,
  // switched-off and expired offers.
  const { data: listStatus } = useQuery({ queryKey: ['jobs-list-status'], queryFn: getListStatus })

  const filtered = q !== '' || activeFilters > 0
  const switchedOff = Object.values(listStatus?.source_off ?? {}).reduce((a, b) => a + b, 0)
  // An empty list says why (issue #253).
  const emptyMessage = filtered ? t('jobs.emptyFiltered')
    : view === 'tracked' ? t('jobs.emptyTracked')
        : listStatus && !listStatus.visible_run_id ? t('jobs.emptyNoRun')
          : switchedOff > 0 ? t('jobs.emptySourcesOff', { count: switchedOff })
            : t('jobs.empty')
  const hasNext = typeof listTotal === 'number' ? offset + PAGE < listTotal : !!jobs && jobs.length === PAGE

  return (
    <div>
      <div style={{ display: 'flex', gap: 'var(--space-2) var(--space-4)', flexWrap: 'wrap', alignItems: 'center', marginBottom: 'var(--space-2)' }}>
        <h1 style={{ margin: 0, fontSize: 'var(--font-size-xl)', fontWeight: 'var(--font-weight-bold)' }}>{t('jobs.title')}</h1>
        <div style={{ display: 'flex', gap: 'var(--space-2)', alignItems: 'center', flex: 1, justifyContent: 'flex-end' }}>
          <input
            type="search"
            aria-label={t('jobs.search')}
            placeholder={t('jobs.search')}
            value={inputQ}
            onChange={e => setInputQ(e.target.value)}
            style={{
              flex: '0 1 320px', minWidth: '140px', minHeight: 'var(--target-min)', padding: '0 0.75rem',
              background: 'var(--color-surface)', border: '1px solid var(--color-border)', borderRadius: 'var(--radius-sm)',
              color: 'var(--color-text)', fontSize: '0.85rem',
            }}
          />
          <FiltersMenu params={params} set={set} activeFilters={activeFilters} countries={countries} />
          {(filtered || inputQ !== '') && (
            <Button variant="ghost" onClick={() => { setInputQ(''); clear() }}>{t('jobs.clear')}</Button>
          )}
        </div>
      </div>

      <div style={{ marginBottom: 'var(--space-4)' }}>
        <ViewTabs view={view} counts={counts} panelId={panelId} onSelect={next => set({ view: next })} />
      </div>

      <div id={panelId} role="tabpanel" aria-label={t(`jobs.views.${view}`)}>
      {view === 'all' && <ListStatusNotice status={listStatus} />}

      {isLoading && <LoadingState compact />}
      {error && <div style={{ color: 'var(--color-error)' }}>{t('jobs.loadError')}</div>}

      {jobs && jobs.length === 0 && (
        <EmptyState message={emptyMessage} />
      )}

      {jobs && jobs.map(job => <JobCard key={job.id} job={job} />)}

      {jobs && (hasNext || offset > 0) && (
        <div style={{ display: 'flex', gap: '0.75rem', justifyContent: 'center', marginTop: '1rem' }}>
          <button
            onClick={() => set({ offset: Math.max(0, offset - PAGE) })}
            disabled={offset === 0}
            style={{
              background: 'var(--color-surface)',
              border: '1px solid var(--color-border)',
              borderRadius: 'var(--radius-sm)',
              padding: '0.4rem 1rem',
              color: offset === 0 ? 'var(--color-border)' : 'var(--color-text)',
              cursor: offset === 0 ? 'not-allowed' : 'pointer',
              fontSize: '0.85rem',
            }}
          >
            {t('jobs.prev')}
          </button>
          <span style={{ lineHeight: '2rem', fontSize: '0.82rem', color: 'var(--color-muted)' }}>
            {offset + 1}–{offset + (jobs?.length || 0)}{typeof listTotal === 'number' ? ` / ${listTotal}` : ''}
          </span>
          <button
            onClick={() => set({ offset: offset + PAGE })}
            disabled={!hasNext}
            style={{
              background: 'var(--color-surface)',
              border: '1px solid var(--color-border)',
              borderRadius: 'var(--radius-sm)',
              padding: '0.4rem 1rem',
              color: !hasNext ? 'var(--color-border)' : 'var(--color-text)',
              cursor: !hasNext ? 'not-allowed' : 'pointer',
              fontSize: '0.85rem',
            }}
          >
            {t('jobs.next')}
          </button>
        </div>
      )}
      </div>
    </div>
  )
}
