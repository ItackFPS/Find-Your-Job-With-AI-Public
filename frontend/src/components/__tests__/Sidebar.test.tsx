import { describe, it, expect } from 'vitest'
import { render, screen } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { MemoryRouter } from 'react-router-dom'
import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import { Sidebar } from '../Sidebar'

function show(path = '/') {
  return render(
    <QueryClientProvider client={new QueryClient({ defaultOptions: { queries: { retry: false } } })}>
      <MemoryRouter initialEntries={[path]}><Sidebar /></MemoryRouter>
    </QueryClientProvider>,
  )
}

describe('Sidebar', () => {
  it('shows the everyday pages and keeps the advanced ones folded', () => {
    show()
    expect(screen.getByRole('link', { name: 'Offres' })).toBeInTheDocument()
    expect(screen.queryByRole('link', { name: 'Recherches' })).not.toBeInTheDocument()
    expect(screen.getByRole('button', { name: 'Avancé' })).toHaveAttribute('aria-expanded', 'false')
  })

  it('opens the advanced group from the keyboard', async () => {
    show()
    screen.getByRole('button', { name: 'Avancé' }).focus()
    await userEvent.keyboard('{Enter}')
    expect(screen.getByRole('link', { name: 'Recherches' })).toBeInTheDocument()
    expect(screen.getByRole('button', { name: 'Avancé' })).toHaveAttribute('aria-expanded', 'true')
  })

  it('has no Qualité entry, even with Avancé open', async () => {
    show()
    await userEvent.click(screen.getByRole('button', { name: 'Avancé' }))
    expect(screen.queryByRole('link', { name: 'Qualité' })).not.toBeInTheDocument()
  })

  it('stays open on an advanced page', () => {
    show('/pipeline')
    expect(screen.getByRole('link', { name: 'Recherches' })).toBeInTheDocument()
  })

  it('shows Compétences in the main menu and no Statistiques', async () => {
    show()
    expect(screen.getByRole('link', { name: 'Compétences' })).toBeInTheDocument()
    await userEvent.click(screen.getByRole('button', { name: 'Avancé' }))
    expect(screen.queryByRole('link', { name: 'Statistiques' })).not.toBeInTheDocument()
  })
})
