import { describe, expect, it } from 'vitest'
import { render, screen } from '@testing-library/react'
import { MemoryRouter } from 'react-router-dom'
import type { Job } from '../../api/client'
import { job } from '../../test/apiFixtures'
import { JobCard } from '../jobs/JobCard'

const show = (extra: Partial<Job>) => render(<MemoryRouter><JobCard job={{ ...job, ...extra }} /></MemoryRouter>)

describe('JobCard', () => {
  it('shows title, company, place, facts and score, and opens the offer', () => {
    show({ place_name: 'Toulon', distance_km: 12, employment_type: 'full-time' })
    const card = screen.getByRole('link')
    expect(card).toHaveAttribute('href', '/jobs/job-1')
    expect(card).toHaveTextContent('Développeur Python')
    expect(card).toHaveTextContent('Acme · Toulon')
    expect(card).toHaveTextContent('12 km · 42–52 k€ · Temps plein')
    expect(card).toHaveTextContent('76')
  })

  it('names the place once when the distance is unknown', () => {
    show({ place_name: 'Bretagne', distance_km: null })
    expect(screen.getByRole('link').textContent?.match(/Bretagne/g)).toHaveLength(1)
  })

  it('no longer repeats the score as a tier label', () => {
    show({})
    expect(screen.queryByText('Excellente')).not.toBeInTheDocument()
  })

  it('says why a tracked offer left the main list', () => {
    show({ status: 'expired', expiry_reason: 'stale', source_off: true })
    expect(screen.getByTestId('badge-expired')).toHaveTextContent('Expirée : non vue depuis 30 jours')
    expect(screen.getByTestId('badge-source-off')).toHaveTextContent('Source désactivée')
  })

  it('shows an offer without a score or a title', () => {
    show({ score: null, title: null })
    expect(screen.getByRole('link')).toHaveTextContent('(sans titre)')
  })
})
