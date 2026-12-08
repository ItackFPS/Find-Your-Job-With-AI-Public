import { describe, it, expect } from 'vitest'
import { render, screen } from '@testing-library/react'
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
  it('lists every page in one menu, with no Avancé group, and Historique for the runs', () => {
    show()
    expect(screen.getByRole('link', { name: 'Offres' })).toBeInTheDocument()
    expect(screen.getByRole('link', { name: 'Historique' })).toHaveAttribute('href', '/pipeline')
    expect(screen.queryByRole('link', { name: 'Recherches' })).not.toBeInTheDocument()
    expect(screen.queryByRole('button', { name: 'Avancé' })).not.toBeInTheDocument()
  })

  it('has no Qualité entry', () => {
    show()
    expect(screen.queryByRole('link', { name: 'Qualité' })).not.toBeInTheDocument()
  })

  it('shows Compétences in the main menu and no Statistiques', () => {
    show()
    expect(screen.getByRole('link', { name: 'Compétences' })).toBeInTheDocument()
    expect(screen.queryByRole('link', { name: 'Statistiques' })).not.toBeInTheDocument()
  })
})
