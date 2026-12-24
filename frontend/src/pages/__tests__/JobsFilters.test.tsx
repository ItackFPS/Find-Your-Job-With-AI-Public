// The filters live in the address, so going back or reloading keeps them.
import { beforeEach, describe, expect, it, vi } from 'vitest'
import { useEffect } from 'react'
import { render, screen, waitFor, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { MemoryRouter, useLocation } from 'react-router-dom'
import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import { ToastProvider } from '../../components'
import Jobs from '../Jobs'

const calls: { url: string; params: Record<string, unknown> }[] = []
vi.mock('axios', () => {
  const client = {
    get: (url: string, config?: { params?: Record<string, unknown> }) => {
      calls.push({ url, params: JSON.parse(JSON.stringify(config?.params ?? {})) })
      if (url === '/jobs') return Promise.resolve({ data: [] })
      if (url === '/jobs/count') return Promise.resolve({ data: { count: config?.params?.new_only ? 0 : config?.params?.tracked_only ? 3 : 258 } })
      if (url === '/jobs/countries') {
        return Promise.resolve({ data: { total: 258, facets: [{ name: 'France', count: 258 }] } })
      }
      if (url === '/departments/all') return Promise.resolve({ data: [{ code: '69', name: 'Rhône' }] })
      return Promise.resolve({ data: null })
    },
  }
  return { default: { create: () => client } }
})

let address = ''
function Address() {
  const { pathname, search } = useLocation()
  useEffect(() => { address = pathname + search })
  return null
}
const open = (url: string) => render(
  <MemoryRouter initialEntries={[url]}>
    <QueryClientProvider client={new QueryClient({ defaultOptions: { queries: { retry: false } } })}>
      <ToastProvider><Jobs /><Address /></ToastProvider>
    </QueryClientProvider>
  </MemoryRouter>,
)
const listCall = () => calls.filter(c => c.url === '/jobs').at(-1)?.params
const filtersButton = () => screen.getByRole('button', { name: /^Filtres/ })

beforeEach(() => { calls.length = 0 })

describe('offer filters in the address', () => {
  it('reads them when the page opens', async () => {
    open('/jobs?tier=strong&q=linux&offset=50')
    await waitFor(() => expect(listCall()).toMatchObject({ min_tier: 'strong', q: 'linux', offset: 50 }))
    expect(screen.getByRole('searchbox')).toHaveValue('linux')
    expect(filtersButton()).toHaveTextContent('Filtres (1)')
  })

  it('writes them, leaves the defaults out, and returns to the first page', async () => {
    open('/jobs?offset=50')
    await userEvent.click(filtersButton())
    await userEvent.selectOptions(screen.getByLabelText('Niveau de correspondance minimum'), 'excellent')
    expect(address).toBe('/jobs?tier=excellent')
    await userEvent.selectOptions(screen.getByLabelText('Niveau de correspondance minimum'), 'relevant')
    expect(address).toBe('/jobs')
    expect(filtersButton()).toHaveTextContent(/^Filtres$/)
  })

  it('searches as the person types', async () => {
    open('/jobs')
    await userEvent.type(screen.getByRole('searchbox'), 'réseau')
    await waitFor(() => expect(listCall()?.q).toBe('réseau'))
    expect(new URLSearchParams(address.split('?')[1]).get('q')).toBe('réseau')
  })

  it('keeps both a search being typed and a filter changed meanwhile', async () => {
    open('/jobs')
    await userEvent.type(screen.getByRole('searchbox'), 'linux')
    await userEvent.click(filtersButton())
    await userEvent.selectOptions(screen.getByLabelText('Niveau de correspondance minimum'), 'strong')
    await waitFor(() => expect(listCall()).toMatchObject({ q: 'linux', min_tier: 'strong' }))
    expect(address).toBe('/jobs?q=linux&tier=strong')
  })

  it('drops the département with the country', async () => {
    open('/jobs?country=France&department=69')
    await waitFor(() => expect(listCall()).toMatchObject({ country: 'France', department: '69' }))
    await userEvent.click(filtersButton())
    await screen.findByRole('option', { name: /Rhône/ })
    await userEvent.selectOptions(screen.getByLabelText('Pays'), '')
    expect(address).toBe('/jobs')
  })

  it('clears everything but the view', async () => {
    open('/jobs?view=tracked&tier=strong&q=linux&remote=true&expired=true')
    await userEvent.click(screen.getByRole('button', { name: 'Effacer' }))
    expect(address).toBe('/jobs?view=tracked')
    expect(screen.getByRole('searchbox')).toHaveValue('')
  })

  it('ignores values it does not know', async () => {
    open('/jobs?tier=best&view=old&offset=-3&remote=maybe')
    await waitFor(() => expect(listCall()).toEqual({ min_tier: 'relevant', limit: 50, offset: 0 }))
    expect(filtersButton()).toHaveTextContent(/^Filtres$/)
  })
})

describe('offer views', () => {
  it('switches between all and tracked offers, each with its count', async () => {
    open('/jobs')
    const tabs = screen.getByRole('tablist')
    expect(await within(tabs).findByRole('tab', { name: 'Toutes 258' })).toHaveAttribute('aria-selected', 'true')
    await userEvent.click(await within(tabs).findByRole('tab', { name: 'Suivies 3' }))
    await waitFor(() => expect(listCall()?.tracked_only).toBe(true))
    expect(address).toBe('/jobs?view=tracked')
  })
})

describe('offer views with the keyboard', () => {
  it('moves between tabs with the arrow keys', async () => {
    open('/jobs')
    screen.getByRole('tab', { name: /^Toutes/ }).focus()
    await userEvent.keyboard('{ArrowRight}')
    expect(address).toBe('/jobs?view=tracked')
    expect(screen.getByRole('tab', { name: /^Suivies/ })).toHaveFocus()
  })
})

describe('filters menu', () => {
  it('closes on a click outside', async () => {
    open('/jobs')
    await userEvent.click(filtersButton())
    await userEvent.click(screen.getByRole('heading', { name: 'Offres' }))
    expect(screen.queryByLabelText('Pays')).not.toBeInTheDocument()
  })

  it('opens and closes, and gives the focus back', async () => {
    open('/jobs')
    expect(screen.queryByLabelText('Pays')).not.toBeInTheDocument()
    await userEvent.click(filtersButton())
    expect(filtersButton()).toHaveAttribute('aria-expanded', 'true')
    screen.getByLabelText('Mode de travail').focus()
    await userEvent.keyboard('{Escape}')
    expect(screen.queryByLabelText('Pays')).not.toBeInTheDocument()
    expect(filtersButton()).toHaveFocus()
  })
})
