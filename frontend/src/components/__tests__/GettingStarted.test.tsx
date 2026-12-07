import { describe, it, expect } from 'vitest'
import { render, screen } from '@testing-library/react'
import { MemoryRouter } from 'react-router-dom'
import { GettingStarted } from '../GettingStarted'

function renderGuide() {
  return render(<MemoryRouter><GettingStarted /></MemoryRouter>)
}

describe('GettingStarted', () => {
  it('promises no automatic search', () => {
    const { container } = renderGuide()
    expect(screen.getByText('Rien ne démarre seul : lancez la recherche quand vous le souhaitez, une fois votre profil enregistré.')).toBeInTheDocument()
    expect(container.textContent).not.toMatch(/quotidien|chaque jour|d’elle-même|désactivées/)
  })

  it('says HelloWork is searched right after each search', () => {
    const { container } = renderGuide()
    expect(container.textContent).toContain('Sources sans compte : France Travail et HelloWork. HelloWork est parcourue juste après chaque recherche ; ses offres arrivent environ 30 minutes plus tard.')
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
