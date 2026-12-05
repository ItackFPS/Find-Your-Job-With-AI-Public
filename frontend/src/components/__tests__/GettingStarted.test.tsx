import { describe, it, expect } from 'vitest'
import { render, screen } from '@testing-library/react'
import { MemoryRouter } from 'react-router-dom'
import { GettingStarted } from '../GettingStarted'

function renderGuide() {
  return render(<MemoryRouter><GettingStarted /></MemoryRouter>)
}

describe('GettingStarted', () => {
  it('says the daily search waits for a saved profile', () => {
    renderGuide()
    expect(screen.getByText(/Une fois votre profil enregistré, l’application cherche d’elle\-même une fois par jour\. D’ici là, elle ne collecte rien\./)).toBeInTheDocument()
  })

  it('asks for no file edit and no credential', () => {
    const { container } = renderGuide()
    expect(container.textContent).not.toMatch(/\.env|FRANCE_TRAVAIL_CLIENT|credential/i)
  })

  it('states that any line of work can be searched', () => {
    renderGuide()
    expect(screen.getByText(/La recherche part de votre profil : tous les métiers peuvent être cherchés\./)).toBeInTheDocument()
  })

  it('links to the profile page', () => {
    renderGuide()
    expect(screen.getByRole('link', { name: 'profil' })).toHaveAttribute('href', '/profile')
  })
})
