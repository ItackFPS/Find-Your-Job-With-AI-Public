import { useState, useEffect } from 'react'
import { useQuery } from '@tanstack/react-query'
import { listJobs, getAllDepartments, getJobCountries, countJobs, getListStatus, type CountryFacet } from '../api/client'
import { useTranslation } from 'react-i18next'
import { EmptyState, ListStatusNotice, LoadingState } from '../components'
import { JobCard } from './jobs/JobCard'

const TIER_ORDER = ['exceptional', 'excellent', 'strong', 'relevant', 'low_priority'] as const

// ---------------------------------------------------------------------------
// Jobs page
// ---------------------------------------------------------------------------

const PAGE = 50

// Default dashboard visibility floor: hide low_priority jobs by default
// (they remain fully stored/queryable — this is a presentation default
// only, switched off via the "Min tier" select below, never a data change).
const DEFAULT_MIN_TIER = 'relevant'

export default function Jobs() {
  const { t } = useTranslation()
  const [country, setCountry] = useState('')
  const [department, setDepartment] = useState('')   // e.g. "83" for Var
  const [remote, setRemote] = useState<boolean | undefined>(undefined)
  // Expired offers (issue #86) are hidden unless asked for.
  const [includeExpired, setIncludeExpired] = useState(false)
  // Offers in the application tracker, whatever the run (issue #253).
  const [trackedOnly, setTrackedOnly] = useState(false)
  const [minTier, setMinTier] = useState(DEFAULT_MIN_TIER)
  const [q, setQ] = useState('')         // debounced value sent to API
  const [inputQ, setInputQ] = useState('') // immediate input value
  const [offset, setOffset] = useState(0)

  // Search-as-you-type: fire after 250 ms idle, min 2 chars (or empty to clear).
  useEffect(() => {
    const shouldFire = inputQ.length === 0 || inputQ.length >= 2
    if (!shouldFire) return
    const h = setTimeout(() => {
      setQ(inputQ)
      setOffset(0)
    }, 250)
    return () => clearTimeout(h)
  }, [inputQ])

  // Department filter is only meaningful when filtering by France.
  const isFrance = country.trim().toLowerCase() === 'france'

  // Load all departments once (static data, cache forever).
  const { data: allDepartments } = useQuery({
    queryKey: ['departments-all'],
    queryFn: getAllDepartments,
    staleTime: Infinity,
  })

  // The filters the list, its count and its country facets share (issue #253): every number on
  // this page counts exactly the offers the list shows.
  const filters = {
    remote,
    min_tier: minTier !== 'low_priority' ? minTier : undefined,
    q: q || undefined,
    include_expired: includeExpired || undefined,
    tracked_only: trackedOnly || undefined,
  }
  const { data: countriesData } = useQuery({
    queryKey: ['job-countries', filters],
    queryFn: () => getJobCountries(filters),
    staleTime: 60_000,
  })
  const totalJobCount = countriesData?.total ?? null
  const countryFacets: CountryFacet[] = countriesData?.facets ?? []

  const listFilters = {
    ...filters,
    country: country || undefined,
    department: (isFrance && department) ? department : undefined,
  }
  const { data: jobs, isLoading, error } = useQuery({
    queryKey: ['jobs', listFilters, offset],
    queryFn: () => listJobs({ ...listFilters, limit: PAGE, offset }),
  })
  // All pages together, so "Suivant" stops at the last page (issue #253).
  const { data: listTotal } = useQuery({
    queryKey: ['jobs-count', listFilters],
    queryFn: () => countJobs(listFilters),
  })
  // Why the main list holds what it holds (issue #253): kept list, incomplete sources, carried,
  // switched-off and expired offers.
  const { data: listStatus } = useQuery({ queryKey: ['jobs-list-status'], queryFn: getListStatus })

  const filterStyle: React.CSSProperties = {
    background: 'var(--color-surface)',
    border: '1px solid var(--color-border)',
    borderRadius: 'var(--radius-sm)',
    padding: '0.4rem 0.75rem',
    color: 'var(--color-text)',
    fontSize: '0.85rem',
    outline: 'none',
  }

  const hasActiveFilter = !!(
    country || remote !== undefined || q || (isFrance && department) || minTier !== DEFAULT_MIN_TIER || includeExpired
    || trackedOnly
  )
  const switchedOff = Object.values(listStatus?.source_off ?? {}).reduce((a, b) => a + b, 0)
  // An empty list says why (issue #253).
  const emptyMessage = trackedOnly ? t('jobs.emptyTracked')
    : hasActiveFilter ? t('jobs.emptyFiltered')
        : listStatus && !listStatus.visible_run_id ? t('jobs.emptyNoRun')
          : switchedOff > 0 ? t('jobs.emptySourcesOff', { count: switchedOff })
            : t('jobs.empty')
  const hasNext = typeof listTotal === 'number' ? offset + PAGE < listTotal : !!jobs && jobs.length === PAGE

  return (
    <div>
      <h1 style={{ margin: '0 0 1.25rem', fontSize: 'var(--font-size-xl)', fontWeight: 'var(--font-weight-bold)' }}>{t('jobs.title')}</h1>

      <div style={{ display: 'flex', gap: '0.5rem', flexWrap: 'wrap', marginBottom: '1.25rem', alignItems: 'center' }}>
        {/* Full-text search — fires as you type (250 ms debounce, min 2 chars) */}
        <input
          value={inputQ}
          onChange={e => setInputQ(e.target.value)}
          placeholder={t('jobs.search')}
          style={{ ...filterStyle, flex: 1, minWidth: '200px' }}
        />

        {/* Country — selecting resets department; France enables department filter */}
        <select
          aria-label={t('jobs.filters.country')}
          value={country}
          onChange={e => {
            setCountry(e.target.value)
            setDepartment('')
            setOffset(0)
          }}
          style={{ ...filterStyle, width: '200px' }}
        >
          <option value="">
            {totalJobCount !== null ? t('jobs.allCountriesCount', { count: totalJobCount }) : t('jobs.allCountries')}
          </option>
          {countryFacets.map(f => (
            <option key={f.name} value={f.name}>
              {f.name === '_worldwide' ? t('jobs.worldwide', { count: f.count }) : t('jobs.countryCount', { name: f.name, count: f.count })}
            </option>
          ))}
        </select>

        {/* Department — enabled only when Country = France */}
        <select
          aria-label={t('jobs.filters.department')}
          value={department}
          onChange={e => { setDepartment(e.target.value); setOffset(0) }}
          disabled={!isFrance}
          title={isFrance ? t('jobs.departmentTitle') : t('jobs.departmentDisabledTitle')}
          style={{
            ...filterStyle,
            width: '180px',
            opacity: isFrance ? 1 : 0.45,
            cursor: isFrance ? 'pointer' : 'not-allowed',
          }}
        >
          <option value="">{t('jobs.allDepartments')}</option>
          {(allDepartments ?? []).map(dept => (
            <option key={dept.code} value={dept.code}>
              {dept.name} ({dept.code})
            </option>
          ))}
        </select>

        {/* Work mode */}
        <select
          aria-label={t('jobs.filters.workMode')}
          value={remote === undefined ? '' : remote ? 'true' : 'false'}
          onChange={e => {
            setOffset(0)
            if (e.target.value === '') setRemote(undefined)
            else setRemote(e.target.value === 'true')
          }}
          style={filterStyle}
        >
          <option value="">{t('jobs.allModes')}</option>
          <option value="true">{t('jobs.remoteOnly')}</option>
          <option value="false">{t('jobs.onsiteOnly')}</option>
        </select>

        {/* Min tier — dashboard visibility floor. Default hides low_priority;
            jobs stay fully stored/queryable, "All tiers" shows everything. */}
        <select
          aria-label={t('jobs.filters.tier')}
          value={minTier}
          onChange={e => { setMinTier(e.target.value); setOffset(0) }}
          title={t('jobs.minTierTitle')}
          style={filterStyle}
        >
          {TIER_ORDER.map(tier => <option key={tier} value={tier}>{t(`jobs.minTier.${tier}`)}</option>)}
        </select>

        <label style={{ display: 'flex', alignItems: 'center', gap: 'var(--space-1)', fontSize: '0.85rem', color: 'var(--color-muted)' }}>
          <input
            type="checkbox"
            checked={includeExpired}
            onChange={e => { setIncludeExpired(e.target.checked); setOffset(0) }}
          />
          {t('jobs.includeExpired')}
        </label>

        <label style={{ display: 'flex', alignItems: 'center', gap: 'var(--space-1)', fontSize: '0.85rem', color: 'var(--color-muted)' }}>
          <input
            type="checkbox"
            checked={trackedOnly}
            onChange={e => { setTrackedOnly(e.target.checked); setOffset(0) }}
          />
          {t('jobs.trackedOnly')}
        </label>

        {hasActiveFilter && (
          <button
            onClick={() => {
              setInputQ('')
              setQ('')
              setCountry('')
              setDepartment('')
              setRemote(undefined)
              setMinTier(DEFAULT_MIN_TIER)
              setIncludeExpired(false)
              setTrackedOnly(false)
              setOffset(0)
            }}
            style={{ ...filterStyle, cursor: 'pointer', color: 'var(--color-muted)' }}
          >
            {t('jobs.clear')}
          </button>
        )}
      </div>

      {!trackedOnly && <ListStatusNotice status={listStatus} />}

      {isLoading && <LoadingState compact />}
      {error && <div style={{ color: 'var(--color-error)' }}>{t('jobs.loadError')}</div>}

      {jobs && jobs.length === 0 && (
        <EmptyState message={emptyMessage} />
      )}

      {jobs && jobs.map(job => <JobCard key={job.id} job={job} />)}

      {jobs && (hasNext || offset > 0) && (
        <div style={{ display: 'flex', gap: '0.75rem', justifyContent: 'center', marginTop: '1rem' }}>
          <button
            onClick={() => setOffset(Math.max(0, offset - PAGE))}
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
            onClick={() => setOffset(offset + PAGE)}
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
  )
}
