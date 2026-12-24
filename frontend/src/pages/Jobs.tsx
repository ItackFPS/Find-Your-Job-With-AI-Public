import { useState, useEffect, useId, useLayoutEffect, useRef } from 'react'
import { Link, useLocation, useMatch, useNavigate, useNavigationType } from 'react-router-dom'
import { useQuery, useQueryClient } from '@tanstack/react-query'
import { listJobs, getJobCountries, countJobs, getListStatus } from '../api/client'
import { useTranslation } from 'react-i18next'
import { useMediaQuery } from '../hooks/useMediaQuery'
import { Button, EmptyState, ListStatusNotice, LoadingState } from '../components'
import { FiltersMenu } from './jobs/FiltersMenu'
import { JobCard } from './jobs/JobCard'
import { MarkAllSeen } from './jobs/MarkAllSeen'
import { useJobsParams, type JobView } from './jobs/useJobsParams'
import { useReviewKeys } from './jobs/useReviewKeys'
import { ViewTabs } from './jobs/ViewTabs'
import { refreshList } from './jobs/refreshList'
import JobDetail from './JobDetail'

const PAGE = 50

// From this width the offer is read beside the list; below, it takes the list's place.
const WIDE = '(min-width: 1100px)'

/** Keeps the list's place when an offer replaces it: the offer starts at the top of the window,
 *  and coming back returns to the same point of the list. */
function useListScroll(replacedBy: string | undefined) {
  const saved = useRef(0)
  const wasReplaced = useRef(false)
  useLayoutEffect(() => {
    const page = document.documentElement
    if (replacedBy !== undefined) page.scrollTop = 0
    else if (wasReplaced.current) page.scrollTop = saved.current
    wasReplaced.current = replacedBy !== undefined
    if (replacedBy !== undefined) return
    const onScroll = () => { saved.current = page.scrollTop }
    document.addEventListener('scroll', onScroll)
    return () => document.removeEventListener('scroll', onScroll)
  }, [replacedBy])
}

/** Going back from an offer to the list keeps the filters changed beside the offer: the list's own
 *  step in the history still has the earlier ones. */
function useKeepFiltersOnBack(openId: string | undefined, search: string) {
  const navigate = useNavigate()
  const byHistory = useNavigationType() === 'POP'
  const before = useRef({ openId, search })
  useLayoutEffect(() => {
    const { openId: wasOpen, search: kept } = before.current
    before.current = { openId, search }
    if (byHistory && wasOpen !== undefined && openId === undefined && search !== kept) {
      void navigate({ search: kept }, { replace: true })
    }
  }, [byHistory, navigate, openId, search])
}

/** The offers page. Choosing it again in the menu opens it anew: the offers seen since leave
 *  "Nouveautés". Moving between the list and an offer does not, nor does Back. */
export default function Jobs() {
  const { state, key } = useLocation()
  const back = useNavigationType() === 'POP'
  const [visit, setVisit] = useState(key)
  if (!back && (state as { reopen?: boolean } | null)?.reopen && key !== visit) setVisit(key)
  return <JobsVisit key={visit} />
}

function JobsVisit() {
  const { t } = useTranslation()
  const queryClient = useQueryClient()
  const { params, set, clear, activeFilters } = useJobsParams()
  const { q, offset } = params
  // "Nouveautés" keeps the offers opened since this time, so the list never shifts under the cursor.
  const [openedAt, setOpenedAt] = useState(() => new Date().toISOString())
  const navigate = useNavigate()
  const { search } = useLocation()
  const openId = useMatch('/jobs/:id')?.params.id
  const wide = useMediaQuery(WIDE)
  useListScroll(wide ? undefined : openId)
  useKeepFiltersOnBack(openId, search)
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
  const placeFilters = { ...filters, country: params.country || undefined, department: params.department || undefined }
  const newFilters = { ...placeFilters, new_only: true }
  // Always read when the page opens: it decides the view shown.
  const { data: newTotal, isFetchedAfterMount: newCounted } = useQuery({
    queryKey: ['jobs-count', newFilters], queryFn: () => countJobs(newFilters), refetchOnMount: 'always',
  })
  // Without a view in the address: "Nouveautés" when it holds something, else "Toutes". Chosen once,
  // so that emptying the view does not switch it.
  const [chosen, setChosen] = useState<JobView>()
  if (chosen === undefined && newCounted) setChosen(newTotal ? 'new' : 'all')
  const view = params.view ?? chosen

  const viewFilter = {
    tracked_only: view === 'tracked' || undefined,
    ...(view === 'new' && { new_only: true, opened_at: openedAt }),
  }
  const countryFilters = { ...filters, ...viewFilter }
  const { data: countries } = useQuery({
    queryKey: ['job-countries', countryFilters],
    queryFn: () => getJobCountries(countryFilters),
    staleTime: 60_000,
    enabled: view !== undefined,
  })

  const listFilters = { ...placeFilters, ...viewFilter }
  const { data: jobs, isPending, error } = useQuery({
    queryKey: ['jobs', listFilters, offset],
    queryFn: () => listJobs({ ...listFilters, limit: PAGE, offset }),
    enabled: view !== undefined,
  })
  // All pages together, for the tabs, and so "Suivant" stops at the last page (issue #253).
  const allFilters = { ...placeFilters, tracked_only: undefined }
  const { data: allTotal } = useQuery({ queryKey: ['jobs-count', allFilters], queryFn: () => countJobs(allFilters) })
  const trackedFilters = { ...placeFilters, tracked_only: true }
  const { data: trackedTotal } = useQuery({
    queryKey: ['jobs-count', trackedFilters], queryFn: () => countJobs(trackedFilters),
  })
  const counts = { new: newTotal, all: allTotal, tracked: trackedTotal }
  // The offers opened during this visit are still listed, but no longer counted as new.
  const { data: visitTotal } = useQuery({
    queryKey: ['jobs-count', listFilters], queryFn: () => countJobs(listFilters), enabled: view === 'new',
  })
  const listTotal = view === 'new' ? visitTotal : view && counts[view]
  // Why the main list holds what it holds (issue #253): kept list, incomplete sources, carried,
  // switched-off and expired offers.
  const { data: listStatus } = useQuery({ queryKey: ['jobs-list-status'], queryFn: getListStatus })

  // The page asked for no longer exists (fewer offers since, or an old address): show the last one.
  useEffect(() => {
    if (typeof listTotal !== 'number' || offset === 0 || offset < listTotal) return
    set({ offset: Math.max(0, Math.ceil(listTotal / PAGE) - 1) * PAGE })
  }, [listTotal, offset, set])

  const list = useRef<HTMLDivElement>(null)
  // Where the open offer was, for when it leaves this same list (reported unavailable, new search).
  const listKey = JSON.stringify([listFilters, offset])
  const lastPlace = useRef({ listKey: '', id: '', index: 0 })
  useEffect(() => {
    const index = jobs?.findIndex(job => job.id === openId) ?? -1
    if (openId !== undefined && index !== -1) lastPlace.current = { listKey, id: openId, index }
  }, [jobs, listKey, openId])
  const movedByKey = useRef(false)
  useReviewKeys({
    arrows: wide,
    onMove: delta => {
      if (!jobs?.length) return
      const at = jobs.findIndex(job => job.id === openId)
      const last = lastPlace.current
      const left = at === -1 && last.id === openId && last.listKey === listKey
      // The offer after one that left has taken its place.
      const next = jobs[left ? last.index + Math.min(delta, 0) : at === -1 ? 0 : at + delta]
      if (!next) return
      movedByKey.current = true
      // Only the first move adds a step to the history, so Back returns to the list.
      void navigate({ pathname: `/jobs/${next.id}`, search }, { replace: openId !== undefined })
    },
  })
  // Focusing the card also scrolls it into view.
  useEffect(() => {
    if (!movedByKey.current) return
    movedByKey.current = false
    list.current?.querySelector<HTMLElement>('[aria-current]')?.focus()
  }, [openId])

  // Another view or page starts at its top.
  useEffect(() => { if (list.current) list.current.scrollTop = 0 }, [view, offset])

  const filtered = q !== '' || activeFilters > 0
  const switchedOff = Object.values(listStatus?.source_off ?? {}).reduce((a, b) => a + b, 0)
  // Nothing new while the app holds offers; without any offer the reasons below apply.
  const allSeen = view === 'new' && !filtered && allTotal !== 0
  // An empty list says why (issue #253).
  const emptyMessage = filtered ? t('jobs.emptyFiltered')
    : allSeen ? t('jobs.emptyNew')
    : view === 'tracked' ? t('jobs.emptyTracked')
        : listStatus && !listStatus.visible_run_id ? t('jobs.emptyNoRun')
          : switchedOff > 0 ? t('jobs.emptySourcesOff', { count: switchedOff })
            : t('jobs.empty')
  const hasNext = typeof listTotal === 'number' ? offset + PAGE < listTotal : !!jobs && jobs.length === PAGE

  if (openId !== undefined && !wide) return <JobDetail key={openId} id={openId} backTo={`/jobs${search}`} />

  // Wide: the page fills the window (less the main area's padding) and each pane scrolls alone.
  // The list's 4px leave room for a card's focus ring.
  const pane: React.CSSProperties = { overflowY: 'auto', minHeight: 0 }
  return (
    <div style={wide ? { height: 'calc(100vh - 3rem)', display: 'flex', flexDirection: 'column' } : undefined}>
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

      <div style={{ marginBottom: 'var(--space-4)', display: 'flex', justifyContent: 'space-between', alignItems: 'center', gap: 'var(--space-2)', flexWrap: 'wrap' }}>
        <ViewTabs view={view} counts={counts} panelId={panelId} onSelect={next => set({ view: next })} />
        {view === 'new' && !filtered && inputQ === '' && jobs && !!newTotal && (
          <MarkAllSeen
            count={newTotal}
            openedAt={openedAt}
            minTier={params.tier}
            onListChanged={() => {
              setOpenedAt(new Date(Date.now() + 1).toISOString())   // after the offers just marked
              refreshList(queryClient)
            }}
          />
        )}
      </div>

      {(view === 'all' || view === 'new') && <ListStatusNotice status={listStatus} problemsOnly={view === 'new'} />}

      <div style={wide ? { flex: 1, minHeight: 0, display: 'grid', gridTemplateColumns: '360px minmax(0, 1fr)', gap: 'var(--space-4)' } : undefined}>
        <div
          ref={list}
          id={panelId}
          role="tabpanel"
          aria-label={view && t(`jobs.views.${view}`)}
          style={wide ? { ...pane, padding: '4px var(--space-2) 0 4px', margin: '-4px 0 0 -4px' } : undefined}
        >

          {isPending && <LoadingState compact />}
          {error && <div style={{ color: 'var(--color-error)' }}>{t('jobs.loadError')}</div>}

          {jobs && jobs.length === 0 && (
            <EmptyState
              message={emptyMessage}
              action={allSeen && <Link to="/jobs?view=all" style={{ color: 'var(--color-accent)' }}>{t('jobs.seeAll')}</Link>}
            />
          )}

          {jobs && jobs.map(job => <JobCard key={job.id} job={job} selected={job.id === openId} dimmed={view === 'new' && job.is_new === false} />)}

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
        {wide && (
          <section key={openId ?? ''} aria-label={t('jobs.offerPane')} style={pane}>
            {openId !== undefined ? <JobDetail id={openId} /> : (
              <div style={{ textAlign: 'center', color: 'var(--color-muted)', padding: 'var(--space-12) var(--space-4)' }}>
                <p style={{ margin: '0 0 var(--space-2)', color: 'var(--color-text)' }}>{t('jobs.chooseOffer')}</p>
                <p style={{ margin: 0, fontSize: 'var(--font-size-sm)' }}>{t('jobs.keys')}</p>
              </div>
            )}
          </section>
        )}
      </div>
    </div>
  )
}
