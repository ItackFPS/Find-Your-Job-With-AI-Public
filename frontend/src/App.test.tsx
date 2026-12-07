import { describe, it, expect, vi } from 'vitest'
import { render } from '@testing-library/react'
import { MemoryRouter } from 'react-router-dom'
import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import App from './App'

vi.mock('axios', () => {
  const answer = async () => ({ data: { started: true, step: 0, completed: true, profile_saved: true } })
  const client = { get: answer, post: answer, put: answer, patch: answer, delete: answer }
  return { default: { create: () => client } }
})

describe('App layout', () => {
  it('lets the main area shrink below its content width', () => {
    // Issue #345 F5: a flex item defaults to min-width: auto, so one long nowrap offer title
    // widened <main> past the window and Offres scrolled sideways in a narrow window.
    const queryClient = new QueryClient({ defaultOptions: { queries: { retry: false } } })
    const { container } = render(
      <QueryClientProvider client={queryClient}>
        <MemoryRouter initialEntries={['/nowhere']}><App /></MemoryRouter>
      </QueryClientProvider>,
    )
    const main = container.querySelector('main')
    expect(main).not.toBeNull()
    expect(main!.style.minWidth).toMatch(/^0(px)?$/)
  })
})
