// "Nouveautés": the offers the person has not opened yet. The fake server below remembers what was
// seen, with the same rules as src/api/routes/jobs.py.
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { useEffect } from 'react'
import { act, render, screen, waitFor } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { MemoryRouter, useLocation, useNavigate } from 'react-router-dom'
import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import { ToastProvider } from '../../components'
import App from '../../App'
import { dashboard, explanation, job as base } from '../../test/apiFixtures'
import type { Job } from '../../api/client'

interface Stored extends Job { seenAt: string | null; storedAt: string }
let offers: Stored[] = []
let broken = ''           // an offer whose page fails to load
let listBroken = false
let listAnswer: Promise<void> | undefined   // holds the list's answer back
let markAllStatus = 200
let listStatus: Record<string, unknown> = {}
const seenCalls: string[] = []
const markAllCalls: { stored_before: string; min_tier: string }[] = []

vi.mock('axios', () => {
  type Params = { new_only?: boolean; opened_at?: string; tracked_only?: boolean }
  const listed = (p: Params = {}) => offers
    .filter(o => !p.new_only || o.seenAt === null || (p.opened_at !== undefined && o.seenAt >= p.opened_at))
    .filter(o => !p.tracked_only || o.application_status)
    .map(o => ({ ...o, is_new: o.seenAt === null }))
  const now = () => new Date().toISOString()
  const client = {
    get: async (url: string, config?: { params?: Params }) => {
      if (url === '/settings/onboarding') return { data: { started: true, step: 0, completed: true } }
      if (url === '/dashboard') return { data: dashboard }
      if (url === '/jobs') {
        if (listBroken) throw new Error('500')
        const data = listed(config?.params)
        await listAnswer
        return { data }
      }
      if (url === '/jobs/count') return { data: { count: listed(config?.params).length } }
      if (url === '/jobs/countries') return { data: { total: listed(config?.params).length, facets: [] } }
      if (url === '/jobs/list-status') return { data: listStatus }
      if (/\/explanation$/.test(url)) return { data: explanation }
      const offer = listed().find(o => url === `/jobs/${o.id}`)
      if (/^\/jobs\//.test(url) && (!offer || offer.id === broken)) throw new Error('404')
      return { data: offer ?? null }
    },
    put: async (url: string) => {
      const id = /^\/jobs\/([^/]+)\/seen$/.exec(url)![1]
      seenCalls.push(id)
      const offer = offers.find(o => o.id === id)!
      offer.seenAt ??= now()
      return { data: undefined }
    },
    post: async (_url: string, body: { stored_before: string; min_tier: string }) => {
      markAllCalls.push(body)
      if (markAllStatus !== 200) throw Object.assign(new Error('refused'), { response: { status: markAllStatus } })
      const fresh = offers.filter(o => o.seenAt === null && o.storedAt <= body.stored_before)
      fresh.forEach(o => { o.seenAt = now() })
      return { data: { marked: fresh.length } }
    },
    patch: async () => ({ data: null }),
  }
  return { default: { create: () => client } }
})

class FakeEventSource { onopen = null; onmessage = null; onerror = null; close() {} addEventListener() {} removeEventListener() {} }

const EARLIER = '2026-12-01T08:00:00.000Z'
const offer = (id: string, extra: Partial<Stored> = {}): Stored =>
  ({ ...base, id, title: `Offre ${id}`, place_name: 'Lyon', distance_km: 12, application_status: null, seenAt: null, storedAt: EARLIER, ...extra })

let address = ''
let back = () => {}
function Address() {
  const { pathname, search } = useLocation()
  const navigate = useNavigate()
  useEffect(() => { address = pathname + search; back = () => { void navigate(-1) } })
  return null
}
const open = (url: string) => render(
  <QueryClientProvider client={new QueryClient({ defaultOptions: { queries: { retry: false } } })}>
    <MemoryRouter initialEntries={[url]}><ToastProvider><App /><Address /></ToastProvider></MemoryRouter>
  </QueryClientProvider>,
)
const card = (id: string) => screen.findByRole('link', { name: new RegExp(`Offre ${id}`) })
const cards = () => screen.queryAllByRole('link', { name: /Offre [a-z]/ }).map(c => /Offre [a-z]/.exec(c.textContent!)![0].slice(-1))
const tab = (name: string) => screen.findByRole('tab', { name })

beforeEach(() => {
  offers = [offer('a'), offer('b'), offer('c', { seenAt: EARLIER })]
  broken = ''
  listBroken = false
  listAnswer = undefined
  markAllStatus = 200
  listStatus = { visible_run_id: 'r1' }
  seenCalls.length = 0
  markAllCalls.length = 0
  vi.stubGlobal('EventSource', FakeEventSource)
  vi.stubGlobal('matchMedia', (query: string) => ({
    matches: query.includes('1100px'), media: query, addEventListener() {}, removeEventListener() {},
  }))
})
afterEach(() => { vi.unstubAllGlobals() })

describe('the view the page opens on', () => {
  it('is Nouveautés when it holds something', async () => {
    open('/jobs')
    expect(await tab('Nouveautés 2')).toHaveAttribute('aria-selected', 'true')
    await card('a')
    expect(cards()).toEqual(['a', 'b'])
  })

  it('is Toutes when nothing is new', async () => {
    offers = [offer('c', { seenAt: EARLIER })]
    open('/jobs')
    expect(await tab('Toutes 1')).toHaveAttribute('aria-selected', 'true')
    expect(await tab('Nouveautés 0')).toHaveAttribute('aria-selected', 'false')
    expect(await card('c')).toBeInTheDocument()
  })

  it.each([['all', 'Toutes 3'], ['new', 'Nouveautés 2'], ['tracked', 'Suivies 0']])('is the one in the address: %s', async (view, name) => {
    open(`/jobs?view=${view}`)
    expect(await tab(name)).toHaveAttribute('aria-selected', 'true')
  })
})

describe('opening an offer', () => {
  it('marks it seen, dims its card in place and lowers the count', async () => {
    open('/jobs')
    await userEvent.click(await card('a'))
    await screen.findByRole('heading', { name: 'Offre a' })
    expect(await tab('Nouveautés 1')).toHaveAttribute('aria-selected', 'true')
    expect(seenCalls).toEqual(['a'])
    expect(cards()).toEqual(['a', 'b'])
    expect(await card('a')).toHaveTextContent('vue')
    expect(await card('b')).not.toHaveTextContent('vue')
  })

  it('does not mark an offer that failed to load', async () => {
    broken = 'a'
    open('/jobs')
    await userEvent.click(await card('a'))
    await screen.findByText('Offre introuvable.')
    expect(seenCalls).toEqual([])
    expect(await tab('Nouveautés 2')).toBeInTheDocument()
  })

  it('does not mark an offer already seen again', async () => {
    open('/jobs/c?view=all')
    await screen.findByRole('heading', { name: 'Offre c' })
    expect(await tab('Nouveautés 2')).toBeInTheDocument()
    expect(seenCalls).toEqual([])
  })

  it('keeps every offer in place and the view selected until the page is opened again', async () => {
    open('/jobs')
    await card('a')
    await userEvent.keyboard('j')
    await screen.findByRole('heading', { name: 'Offre a' })
    await waitFor(() => expect(seenCalls).toEqual(['a']))
    await userEvent.keyboard('j')
    await screen.findByRole('heading', { name: 'Offre b' })
    expect(await tab('Nouveautés 0')).toHaveAttribute('aria-selected', 'true')
    expect(cards()).toEqual(['a', 'b'])
    offers.push(offer('d'))
    await userEvent.click(screen.getByRole('link', { name: 'Offres' }))   // the page again, from the menu
    await card('d')
    await waitFor(() => expect(cards()).toEqual(['d']))
    expect(address).toBe('/jobs')
  })
})

describe('details found in review', () => {
  it('going back through an earlier visit does not open the page anew', async () => {
    open('/')
    const menu = () => userEvent.click(screen.getByRole('link', { name: 'Offres' }))
    await screen.findByText(/Dernière recherche/)
    await menu()
    await userEvent.click(await card('a'))
    await waitFor(() => expect(seenCalls).toEqual(['a']))
    await menu()
    await waitFor(() => expect(cards()).toEqual(['b']))
    await userEvent.click(await card('b'))
    await tab('Nouveautés 0')
    for (const at of ['/jobs', '/jobs/a', '/jobs']) {
      act(() => back())
      await waitFor(() => expect(address).toBe(at))
    }
    expect(await tab('Nouveautés 0')).toHaveAttribute('aria-selected', 'true')
    expect(cards()).toEqual(['b'])
  })

  it('dims an offer seen before the list arrived', async () => {
    let answer = () => {}
    listAnswer = new Promise(resolve => { answer = resolve })
    open('/jobs/a?view=new')
    await tab('Nouveautés 1')
    listAnswer = undefined
    act(() => answer())
    await waitFor(async () => expect(await card('a')).toHaveTextContent('vue'))
    expect(cards()).toEqual(['a', 'b'])
  })

  it.each([
    [{ visible_run_id: null }, /Aucune recherche n’a encore abouti/],
    [{ visible_run_id: 'r1', source_off: { indeed: 4 } }, /4 offres sont masquées/],
  ])('an empty app is not "tout vu": %o', async (status, message) => {
    offers = []
    listStatus = status
    open('/jobs?view=new')
    expect(await screen.findByText(message)).toBeInTheDocument()
    expect(screen.queryByText('Vous avez tout vu.')).not.toBeInTheDocument()
  })

  it('warns in Nouveautés that a search was incomplete, without the numbers of the whole list', async () => {
    listStatus = { visible_run_id: 'r1', incomplete_sources: { hellowork: 'failed' }, carried_by_source: { hellowork: 12 } }
    open('/jobs')
    expect(await screen.findByTestId('list-status-incomplete')).toHaveTextContent('hellowork a échoué')
    expect(screen.queryByTestId('list-status-carried')).not.toBeInTheDocument()
  })
})

describe('Tout marquer comme vu', () => {
  const button = () => screen.queryByRole('button', { name: /Tout marquer comme vu/ })

  it('says how many, asks first, and leaves an emptied view', async () => {
    const before = new Date().toISOString()
    open('/jobs')
    await card('a')
    const opened = new Date().toISOString()
    await userEvent.click(await screen.findByRole('button', { name: 'Tout marquer comme vu (2)' }))
    expect(markAllCalls).toEqual([])
    expect(screen.getByRole('alertdialog')).toHaveTextContent('2 offres')
    await userEvent.click(screen.getByRole('button', { name: 'Confirmer' }))
    expect(await screen.findByText('Vous avez tout vu.')).toBeInTheDocument()
    expect(markAllCalls).toHaveLength(1)
    expect(markAllCalls[0].min_tier).toBe('relevant')
    expect(markAllCalls[0].stored_before >= before && markAllCalls[0].stored_before <= opened).toBe(true)
    expect(await tab('Nouveautés 0')).toHaveAttribute('aria-selected', 'true')
    expect(button()).not.toBeInTheDocument()
    await userEvent.click(screen.getByRole('link', { name: 'Voir toutes les offres' }))
    expect(address).toBe('/jobs?view=all')
    await waitFor(() => expect(cards()).toEqual(['a', 'b', 'c']))
  })

  it('is absent when the list could not be shown', async () => {
    listBroken = true
    open('/jobs')
    await screen.findByText(/Impossible de charger les offres/)
    expect(await tab('Nouveautés 2')).toBeInTheDocument()
    expect(button()).not.toBeInTheDocument()
  })

  it('closes its question when some offers stay new', async () => {
    offers.push(offer('d', { storedAt: '2999-01-01T00:00:00.000Z' }))
    open('/jobs')
    await userEvent.click(await screen.findByRole('button', { name: /Tout marquer comme vu/ }))
    await userEvent.click(screen.getByRole('button', { name: 'Confirmer' }))
    expect(await screen.findByRole('button', { name: 'Tout marquer comme vu (1)' })).toBeInTheDocument()
    expect(screen.queryByRole('alertdialog')).not.toBeInTheDocument()
    await waitFor(() => expect(cards()).toEqual(['d']))
  })

  it('can be cancelled', async () => {
    open('/jobs')
    await userEvent.click(await screen.findByRole('button', { name: /Tout marquer comme vu/ }))
    await userEvent.click(screen.getByRole('button', { name: 'Annuler' }))
    expect(button()).toBeInTheDocument()
    expect(markAllCalls).toEqual([])
  })

  it.each(['/jobs?view=new&q=offre', '/jobs?view=new&tier=strong', '/jobs?view=all'])('is absent from %s', async url => {
    open(url)
    await card('a')
    expect(button()).not.toBeInTheDocument()
  })

  it('marks nothing and shows the new list when a search finished since', async () => {
    markAllStatus = 409
    open('/jobs')
    await userEvent.click(await screen.findByRole('button', { name: /Tout marquer comme vu/ }))
    offers.push(offer('d'))
    await userEvent.click(screen.getByRole('button', { name: 'Confirmer' }))
    expect(await screen.findByText(/De nouvelles offres sont arrivées/)).toBeInTheDocument()
    expect(await card('d')).toBeInTheDocument()
    expect(await tab('Nouveautés 3')).toBeInTheDocument()
  })

  it('says when it failed', async () => {
    markAllStatus = 500
    open('/jobs')
    await userEvent.click(await screen.findByRole('button', { name: /Tout marquer comme vu/ }))
    await userEvent.click(screen.getByRole('button', { name: 'Confirmer' }))
    expect(await screen.findByText('Les offres n’ont pas été marquées. Réessayez.')).toBeInTheDocument()
    expect(cards()).toEqual(['a', 'b'])
  })
})

describe('the dashboard', () => {
  it('says how many offers are left to review and leads to them', async () => {
    open('/')
    expect(await screen.findByRole('heading', { name: '2 offres à trier' })).toBeInTheDocument()
    expect(screen.getByRole('link', { name: 'Commencer le tri' })).toHaveAttribute('href', '/jobs?view=new')
  })

  it('counts one less after an offer was opened', async () => {
    open('/')
    await userEvent.click(await screen.findByRole('link', { name: 'Commencer le tri' }))
    await userEvent.click(await card('a'))
    await waitFor(() => expect(seenCalls).toEqual(['a']))
    await userEvent.click(screen.getByRole('link', { name: 'Tableau de bord' }))
    expect(await screen.findByRole('heading', { name: '1 offre à trier' })).toBeInTheDocument()
  })

  it('says so when every offer was opened', async () => {
    offers = [offer('c', { seenAt: EARLIER })]
    open('/')
    expect(await screen.findByRole('heading', { name: 'Vous avez tout vu' })).toBeInTheDocument()
    expect(screen.queryByRole('link', { name: 'Commencer le tri' })).not.toBeInTheDocument()
  })

  it('does not say so when no offer is listed', async () => {
    offers = []
    open('/')
    expect(await screen.findByRole('heading', { name: 'Aucune offre pertinente pour le moment' })).toBeInTheDocument()
  })
})
