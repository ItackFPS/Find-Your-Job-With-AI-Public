// The offer beside the list on a wide window, in its place on a narrow one, and the review keys.
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { useEffect } from 'react'
import { fireEvent, render, screen, waitFor, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { MemoryRouter, useLocation, useNavigate } from 'react-router-dom'
import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import { ToastProvider } from '../../components'
import App from '../../App'
import { explanation, job as base } from '../../test/apiFixtures'
import type { Job } from '../../api/client'

let offers: Job[] = []
let failStatus = false
const gets: string[] = []
const patches: { url: string; body: unknown }[] = []
vi.mock('axios', () => {
  const client = {
    get: async (url: string, config?: { params?: { new_only?: boolean } }) => {
      gets.push(url)
      if (url === '/settings/onboarding') return { data: { started: true, step: 0, completed: true } }
      if (url === '/jobs') return { data: offers }
      if (url === '/jobs/count') return { data: { count: config?.params?.new_only ? 0 : offers.length } }
      if (url === '/jobs/countries') return { data: { total: offers.length, facets: [] } }
      if (/^\/jobs\/[^/]+\/explanation$/.test(url)) return { data: explanation }
      const offer = offers.find(o => url === `/jobs/${o.id}`)
      if (!offer) throw new Error('404')
      return { data: offer }
    },
    post: async (url: string) => {   // reported as no longer available: it leaves the list
      const offer = offers.find(o => url.startsWith(`/jobs/${o.id}/`))!
      offers = offers.filter(o => o !== offer)
      return { data: { ...offer, status: 'expired', expiry_reason: 'user_report' } }
    },
    patch: async (url: string, body: unknown) => {
      patches.push({ url, body })
      if (failStatus) throw new Error('offline')
      const offer = offers.find(o => url.startsWith(`/jobs/${o.id}/`))!
      return { data: { ...offer, application_status: 'to_apply' } }
    },
  }
  return { default: { create: () => client } }
})

const offer = (id: string, extra: Partial<Job> = {}): Job =>
  ({ ...base, id, title: `Offre ${id}`, place_name: 'Lyon', distance_km: 12, application_status: null, ...extra })

function windowWidth(px: number) {
  vi.stubGlobal('matchMedia', (query: string) => ({
    matches: px >= Number(/min-width: (\d+)px/.exec(query)?.[1] ?? 0),
    media: query, addEventListener() {}, removeEventListener() {},
  }))
}

let address = ''
let goBack = () => {}
function Address() {
  const { pathname, search } = useLocation()
  const navigate = useNavigate()
  useEffect(() => { address = pathname + search; goBack = () => { void navigate(-1) } })
  return null
}
const open = (url: string) => render(
  <QueryClientProvider client={new QueryClient({ defaultOptions: { queries: { retry: false } } })}>
    <MemoryRouter initialEntries={[url]}><ToastProvider><App /><Address /></ToastProvider></MemoryRouter>
  </QueryClientProvider>,
)
const card = (id: string) => screen.findByRole('link', { name: new RegExp(`Offre ${id}`) })
const shown = (id: string) => screen.findByRole('heading', { name: `Offre ${id}` })

beforeEach(() => {
  offers = [offer('a'), offer('b'), offer('c')]
  failStatus = false
  gets.length = 0
  patches.length = 0
  windowWidth(1280)
})
afterEach(() => { vi.unstubAllGlobals() })

describe('wide window', () => {
  it('shows the offer beside the list, with its card marked', async () => {
    open('/jobs/b')
    expect(await shown('b')).toBeInTheDocument()
    expect(await card('b')).toHaveAttribute('aria-current', 'true')
    expect(await card('a')).not.toHaveAttribute('aria-current')
    expect(screen.queryByRole('link', { name: '← Offres' })).not.toBeInTheDocument()
  })

  it('invites to choose an offer when none is open, and loads none', async () => {
    open('/jobs')
    await card('a')
    expect(screen.getByText('Choisissez une offre')).toBeInTheDocument()
    expect(gets.filter(url => /^\/jobs\/[abc](\/|$)/.test(url))).toEqual([])
  })

  it('keeps the filters when an offer is opened, and the offer when a filter changes', async () => {
    open('/jobs?tier=strong')
    await userEvent.click(await card('b'))
    expect(address).toBe('/jobs/b?tier=strong')
    await userEvent.click(screen.getByRole('button', { name: 'Effacer' }))
    expect(address).toBe('/jobs/b')
  })

  it('names the place and the distance in the offer', async () => {
    open('/jobs/b')
    const heading = await shown('b')
    expect(heading.parentElement).toHaveTextContent('Acme · Lyon · 12 km')
  })
})

describe('narrow window', () => {
  it('shows the offer in place of the list, and goes back with the filters kept', async () => {
    windowWidth(900)
    open('/jobs/b?tier=strong')
    await shown('b')
    expect(screen.queryByRole('tablist')).not.toBeInTheDocument()
    expect(screen.queryByRole('link', { name: /Offre a/ })).not.toBeInTheDocument()
    await userEvent.click(screen.getByRole('link', { name: '← Offres' }))
    expect(address).toBe('/jobs?tier=strong')
    expect(await card('a')).toBeInTheDocument()
  })

  it('returns to the same point of the list', async () => {
    windowWidth(900)
    open('/jobs')
    await card('b')
    document.documentElement.scrollTop = 640
    fireEvent.scroll(document)
    await userEvent.click(await card('b'))
    await shown('b')
    expect(document.documentElement.scrollTop).toBe(0)
    await userEvent.click(screen.getByRole('link', { name: '← Offres' }))
    await card('b')
    expect(document.documentElement.scrollTop).toBe(640)
  })
})

describe('an offer that leaves the list', () => {
  it.each([['j', 'd'], ['k', 'b']])('keeps the place in the list: %s opens offer %s', async (key, expected) => {
    offers = ['a', 'b', 'c', 'd', 'e'].map(id => offer(id))
    open('/jobs/c')
    await shown('c')
    expect(await screen.findByRole('tab', { name: 'Toutes 5' })).toBeInTheDocument()
    await userEvent.click(screen.getByRole('button', { name: 'Plus disponible ?' }))
    await waitFor(() => expect(screen.queryByRole('link', { name: /Offre c/ })).not.toBeInTheDocument())
    expect(await screen.findByRole('tab', { name: 'Toutes 4' })).toBeInTheDocument()
    await userEvent.keyboard(key)
    expect(address).toBe(`/jobs/${expected}`)
  })
})

describe('the address', () => {
  it('Back to the list keeps filters changed beside the open offer', async () => {
    open('/jobs')
    await userEvent.click(await card('b'))
    await userEvent.click(screen.getByRole('button', { name: 'Filtres' }))
    await userEvent.selectOptions(screen.getByLabelText('Niveau de correspondance minimum'), 'strong')
    await userEvent.type(screen.getByRole('searchbox'), 'linux')
    await waitFor(() => expect(address).toBe('/jobs/b?q=linux&tier=strong'))
    goBack()
    await waitFor(() => expect(address).toBe('/jobs?q=linux&tier=strong'))
    expect(screen.getByRole('searchbox')).toHaveValue('linux')
  })

  it('a page past the end shows the last page', async () => {
    open('/jobs?offset=500')
    await waitFor(() => expect(address).toBe('/jobs'))
    expect(await card('a')).toBeInTheDocument()
  })

  it('an unknown offer leads back to the filtered list', async () => {
    open('/jobs/zzz?tier=strong')
    expect(await screen.findByRole('link', { name: '← Retour aux offres' })).toHaveAttribute('href', '/jobs?tier=strong')
  })
})

describe('review keys', () => {
  it('leaves the arrows to scrolling on a narrow window', async () => {
    windowWidth(900)
    open('/jobs/a')
    await shown('a')
    await userEvent.keyboard('{ArrowDown}')
    expect(address).toBe('/jobs/a')
    await userEvent.keyboard('j')
    expect(address).toBe('/jobs/b')
  })

  it('does nothing behind the open filters menu', async () => {
    open('/jobs')
    await card('a')
    await userEvent.click(screen.getByRole('button', { name: 'Filtres' }))
    await userEvent.keyboard('{ArrowDown}j')
    expect(address).toBe('/jobs')
  })

  it.each([['j', 'k'], ['{ArrowDown}', '{ArrowUp}']])('%s and %s move through the list and stop at its ends', async (next, previous) => {
    open('/jobs')
    await card('a')
    await userEvent.keyboard(next)
    await shown('a')
    await waitFor(async () => expect(await card('a')).toHaveFocus())
    await userEvent.keyboard(next)
    await userEvent.keyboard(next)
    await userEvent.keyboard(next)
    expect(address).toBe('/jobs/c')
    await userEvent.keyboard(previous)
    expect(address).toBe('/jobs/b')
    await userEvent.keyboard(previous)
    await userEvent.keyboard(previous)
    expect(address).toBe('/jobs/a')
  })

  it('lets Back return to the list after several moves', async () => {
    open('/jobs')
    await card('a')
    await userEvent.keyboard('jjj')
    expect(address).toBe('/jobs/c')
    goBack()
    await waitFor(() => expect(address).toBe('/jobs'))
  })

  it('leaves typing, shortcuts and held keys alone', async () => {
    open('/jobs')
    await card('a')
    await userEvent.type(screen.getByRole('searchbox'), 'j')
    await userEvent.click(screen.getByRole('button', { name: 'Filtres' }))
    fireEvent.keyDown(screen.getByLabelText('Mode de travail'), { key: 'ArrowDown' })
    fireEvent.keyDown(document.body, { key: 'j', ctrlKey: true })
    fireEvent.keyDown(document.body, { key: 'j', repeat: true })
    expect(address).toBe('/jobs')
  })

  it('o opens the original offer, and does nothing without a link', async () => {
    offers = [offer('a'), offer('b', { apply_url: null, canonical_url: null })]
    open('/jobs/a')
    const link = await screen.findByRole('link', { name: /Voir l’offre d’origine/ })
    const clicked = vi.fn((e: Event) => e.preventDefault())
    link.addEventListener('click', clicked)
    await userEvent.keyboard('o')
    expect(clicked).toHaveBeenCalledOnce()
    await userEvent.keyboard('j')
    await shown('b')
    await userEvent.keyboard('o')
    expect(clicked).toHaveBeenCalledOnce()
  })

  it('a marks an offer to apply for, once', async () => {
    open('/jobs/a')
    const heading = await shown('a')
    expect(screen.getAllByRole('button', { name: 'À postuler' })).toHaveLength(2)   // header and status list
    await userEvent.keyboard('a')
    await waitFor(() => expect(patches).toEqual([{ url: '/jobs/a/application-status', body: { application_status: 'to_apply' } }]))
    const header = within(heading.parentElement!.parentElement!)
    await waitFor(() => expect(header.queryByRole('button', { name: 'À postuler' })).not.toBeInTheDocument())
    await userEvent.keyboard('a')
    expect(patches).toHaveLength(1)
  })

  it('a leaves an existing status alone', async () => {
    offers = [offer('a', { application_status: 'applied' })]
    open('/jobs/a')
    await shown('a')
    await userEvent.keyboard('a')
    expect(patches).toEqual([])
  })

  it('says when the status could not be saved', async () => {
    failStatus = true
    open('/jobs/a')
    await shown('a')
    await userEvent.keyboard('a')
    expect(await screen.findByText('Le statut n’a pas été enregistré.')).toBeInTheDocument()
  })
})
