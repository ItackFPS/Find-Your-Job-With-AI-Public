import { describe, it, expect } from 'vitest'
import { render, screen } from '@testing-library/react'
import { CoverageSentence } from '../FtCoverage'

describe('CoverageSentence', () => {
  it('states the share, its interval and that a short window is not final', () => {
    render(<CoverageSentence c={{ status: 'too_early', window_days: 7, days_with_both: 3, api_offers: 200,
      web_offers: 180, found_by_web: 150, share: 0.75, ci95: [0.69, 0.81] }} />)
    expect(screen.getByText("La lecture du site a trouvé 150 des 200 offres de l'API (75 %, probablement entre 69 % et 81 %).")).toBeInTheDocument()
    expect(screen.getByText("Les deux sources ont fonctionné 3 jours sur les 7 nécessaires : ce chiffre n'est pas encore définitif.")).toBeInTheDocument()
  })

  it('says why there is nothing to compare without the API', () => {
    render(<CoverageSentence c={{ status: 'no_api_offers', window_days: 7, days_with_both: 0, api_offers: 0,
      web_offers: 40, found_by_web: 0, share: null, ci95: null }} />)
    expect(screen.queryByText(/website reader found/)).toBeNull()
    expect(screen.getByText(/L'API France Travail n'a trouvé aucune offre ces 7 derniers jours \(elle demande des identifiants\)\. Sans elle, rien à comparer\./)).toBeInTheDocument()
  })
})
