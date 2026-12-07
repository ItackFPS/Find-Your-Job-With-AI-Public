import { beforeAll, describe, it, expect, vi } from 'vitest'
import { act, render, screen, waitFor } from '@testing-library/react'
import { MemoryRouter } from 'react-router-dom'
import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import { ToastProvider } from '../components'
import App from '../App'
import { resolveFixture } from './apiFixtures'

// Issue #345: the developer pages left the app; old URLs must not show them.
vi.mock('axios', () => {
  const answer = async (url: string) => {
    const p = url.replace(/^\/api/, '').split('?')[0]
    if (p === '/settings/onboarding') return { data: { started: true, step: 0, completed: true } }
    return { data: resolveFixture(p) ?? [] }
  }
  const client = { get: answer, post: answer, put: answer, patch: answer, delete: answer }
  return { default: { create: () => client } }
})

class FakeEventSource {
  onopen = null
  onmessage = null
  onerror = null
  close() {}
  addEventListener() {}
  removeEventListener() {}
}

beforeAll(() => { vi.stubGlobal('EventSource', FakeEventSource) })

async function renderAt(path: string) {
  const queryClient = new QueryClient({ defaultOptions: { queries: { retry: false } } })
  render(
    <QueryClientProvider client={queryClient}>
      <MemoryRouter initialEntries={[path]}><ToastProvider><App /></ToastProvider></MemoryRouter>
    </QueryClientProvider>,
  )
  await waitFor(() => expect(queryClient.isFetching()).toBe(0))
  await act(async () => { await new Promise(r => setTimeout(r, 50)) })
}

describe('routes', () => {
  it.each(['/quality', '/lab', '/design'])('%s shows no developer page', async path => {
    await renderAt(path)
    expect(screen.queryByRole('heading', { level: 1 })).not.toBeInTheDocument()
  })

  it('redirects /stats to Compétences', async () => {
    await renderAt('/stats')
    expect(screen.getByRole('heading', { level: 1, name: 'Compétences' })).toBeInTheDocument()
  })
})
