// Phase NEXT / I8 regression tests for the match-factors UI
// added to the job detail page. These render the pure presentational
// sections directly (no router/query-client needed) since they only ever
// receive already-fetched data as props — matching this repo's existing
// pattern of testing small presentational components in isolation.

import { describe, it, expect } from 'vitest'
import { render, screen } from '@testing-library/react'
import { MatchFactorsSection } from '../JobDetail'

describe('MatchFactorsSection', () => {
  it('renders nothing when there are no factors (legacy job with no score)', () => {
    const { container } = render(<MatchFactorsSection factors={null} />)
    expect(container).toBeEmptyDOMElement()
  })

  it('renders nothing for an empty factors object', () => {
    const { container } = render(<MatchFactorsSection factors={{}} />)
    expect(container).toBeEmptyDOMElement()
  })

  it('renders a labeled row with a percentage for each real backend factor', () => {
    render(
      <MatchFactorsSection
        factors={{
          location_fit: 0.9,
          domain_relevance: 0.5,
          skills_match: 0.25,
        }}
      />
    )
    expect(screen.getByText('Lieu')).toBeInTheDocument()
    expect(screen.getByText('90%')).toBeInTheDocument()
    expect(screen.getByText('Domaine')).toBeInTheDocument()
    expect(screen.getByText('50%')).toBeInTheDocument()
    expect(screen.getByText('Compétences')).toBeInTheDocument()
    expect(screen.getByText('25%')).toBeInTheDocument()
  })

  it('names the level factor, and the two older ones a stored search still holds', () => {
    render(<MatchFactorsSection factors={{ level_fit: 0.9, seniority_match: 0.5, experience_fit: 0.7 }} />)
    expect(screen.getByText('Niveau')).toBeInTheDocument()
    expect(screen.getByText('Séniorité')).toBeInTheDocument()
    expect(screen.getByText('Expérience')).toBeInTheDocument()
  })

  it('falls back to the raw key for an unrecognized factor name (never hides real backend data)', () => {
    render(<MatchFactorsSection factors={{ some_future_factor: 0.4 }} />)
    expect(screen.getByText('some_future_factor')).toBeInTheDocument()
  })

  it('ignores non-numeric entries instead of crashing (malformed/legacy payload)', () => {
    render(<MatchFactorsSection factors={{ location_fit: 0.7, note: 'n/a' as unknown as number }} />)
    expect(screen.getByText('Lieu')).toBeInTheDocument()
    expect(screen.queryByText('note')).not.toBeInTheDocument()
  })
})
