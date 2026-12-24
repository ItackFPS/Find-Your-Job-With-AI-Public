import { useCallback, useMemo } from 'react'
import { useSearchParams } from 'react-router-dom'

export const JOB_TIERS = ['exceptional', 'excellent', 'strong', 'relevant', 'low_priority'] as const

export const JOB_VIEWS = ['new', 'all', 'tracked'] as const
export type JobView = (typeof JOB_VIEWS)[number]

export interface JobsParams {
  view?: JobView       // undefined: the page chooses
  q: string
  tier: string
  remote?: boolean
  country: string
  department: string   // a code such as "83"; only with France
  expired: boolean
  offset: number
}

// Low-priority offers stay stored and countable; the list only hides them by default.
const DEFAULTS: JobsParams = {
  view: undefined, q: '', tier: 'relevant', remote: undefined, country: '', department: '', expired: false, offset: 0,
}

function read(search: URLSearchParams): JobsParams {
  const tier = search.get('tier') ?? ''
  const remote = search.get('remote')
  const country = search.get('country') ?? ''
  const offset = Number(search.get('offset'))
  return {
    view: JOB_VIEWS.find(view => view === search.get('view')),
    q: search.get('q') ?? '',
    tier: (JOB_TIERS as readonly string[]).includes(tier) ? tier : DEFAULTS.tier,
    remote: remote === 'true' ? true : remote === 'false' ? false : undefined,
    country,
    department: country.toLowerCase() === 'france' ? search.get('department') ?? '' : '',
    expired: search.get('expired') === 'true',
    offset: Number.isSafeInteger(offset) && offset > 0 ? offset : 0,
  }
}

function write(params: JobsParams): Record<string, string> {
  return Object.fromEntries(
    Object.entries(params)
      .filter(([key, value]) => value !== DEFAULTS[key as keyof JobsParams])
      .map(([key, value]) => [key, String(value)]),
  )
}

/** The offer list's view, search, filters and page, kept in the address: reloading, going back or
 *  opening an offer keeps them. Defaults stay out of the address, unknown values fall back to them. */
export function useJobsParams() {
  const [search, setSearch] = useSearchParams()
  const params = useMemo(() => read(search), [search])
  // Any change but a page change goes back to the first page.
  const set = useCallback((patch: Partial<JobsParams>) => {
    setSearch(write({ ...params, offset: 0, ...patch }), { replace: true })
  }, [params, setSearch])
  const clear = useCallback(() => {
    setSearch(write({ ...DEFAULTS, view: params.view }), { replace: true })
  }, [params.view, setSearch])
  const activeFilters = (['tier', 'remote', 'country', 'department', 'expired'] as const)
    .filter(key => params[key] !== DEFAULTS[key]).length
  return { params, set, clear, activeFilters }
}
