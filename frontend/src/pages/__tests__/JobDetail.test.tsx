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

// ---- Decision panel (P1e) ----------------------------------------------------
import { DecisionPanel } from '../JobDetail'
import type { DecisionRecord, DecisionEvidence } from '../../api/client'

function ev(over: Partial<DecisionEvidence>): DecisionEvidence {
  return {
    dimension: 'skills', polarity: 'positive', state: 'satisfied', message: 'm', observed: null, expected: null,
    weight: null, span: null,
    source: { stage: 'filter', rule_id: 'r', rule_version: null, evidence_source: null }, ...over,
  }
}

const DECISION: DecisionRecord = {
  decision_id: 'abcdef123456', run_id: 'run00000999', job_id: 'j1', decided_at: '2026-10-01T00:00:00+00:00',
  outcome: 'accepted', deciding_stage: 'ranking', strategy_version: 'sv-1', fit_score: 0.83,
  evidence: [
    ev({ message: 'Python matches', polarity: 'positive' }),
    ev({ message: 'Too senior', polarity: 'negative', state: 'violated', dimension: 'seniority',
         span: { field: 'description', start: 0, end: 5, text: '5 ans', extractor_id: 'x' } }),
    ev({ message: 'No salary data', polarity: 'unknown', state: 'unknown', dimension: 'salary' }),
  ],
  conflicts: [{ dimensions: ['work_mode'], description: 'Remote vs on-site' }],
  stage_trace: [], exposure: null,
  summary: { supporting: 1, against: 1, unknown: 1, conflicts: 1, headline: 'accepted at ranking (score 0.83): 1 supporting' },
}

describe('DecisionPanel — confidence and review', () => {
  const withAssessment = (over: Partial<DecisionRecord>): DecisionRecord => ({
    ...DECISION, decision_confidence: 0.4321, confidence_calibrated: false,
    signals: { assessment: { state: 'review', confidence: 0.43, reasons: ['signals disagree: rules 0.82 vs phase2 0.55'],
                             unknowns: [], mode: 'shadow', calibrated: false } },
    ...over,
  })

  it('shows the agreement-based confidence as uncalibrated and the shadow review suggestion', () => {
    render(<DecisionPanel decision={withAssessment({})} />)
    expect(screen.getByText(/Confiance de la décision 0\.43 \(fondée sur l’accord des signaux, non calibrée\)/)).toBeInTheDocument()
    expect(screen.getByRole('note')).toHaveTextContent('Serait signalée pour vérification (mode observation)')
    expect(screen.getByRole('note')).toHaveTextContent('signals disagree')
    expect(screen.getByRole('note')).toHaveTextContent('L’offre reste classée et visible')
  })

  it('says "Flagged for review" once the outcome itself is review, and shows nothing for accept', () => {
    const { rerender } = render(<DecisionPanel decision={withAssessment({ outcome: 'review' })} />)
    expect(screen.getByRole('note')).toHaveTextContent('Signalée pour vérification')
    rerender(<DecisionPanel decision={withAssessment({ signals: { assessment: { state: 'accept', confidence: 0.9, reasons: [],
      unknowns: [], mode: 'shadow', calibrated: false } } })} />)
    expect(screen.queryByRole('note')).not.toBeInTheDocument()
  })
})

describe('DecisionPanel', () => {
  it('shows the headline and groups evidence into supporting / against / unknown / conflicts', () => {
    render(<DecisionPanel decision={DECISION} />)
    expect(screen.getByText(/accepted at ranking/)).toBeInTheDocument()
    expect(screen.getByText('EN FAVEUR (1)')).toBeInTheDocument()
    expect(screen.getByText('EN DÉFAVEUR (1)')).toBeInTheDocument()
    expect(screen.getByText('INCONNU (1)')).toBeInTheDocument()
    expect(screen.getByText('CONFLITS (1)')).toBeInTheDocument()
    expect(screen.getByText(/Too senior/)).toHaveTextContent('5 ans')       // the quoted evidence span
    expect(screen.getByText('[niveau]')).toBeInTheDocument()                // the dimension, in French
    expect(screen.getByText(/No salary data/)).toBeInTheDocument()
    expect(screen.getByText('Remote vs on-site')).toBeInTheDocument()
  })

  it('omits empty groups and shows the decision/run ids', () => {
    render(<DecisionPanel decision={{ ...DECISION, evidence: [ev({})], conflicts: [] }} />)
    expect(screen.queryByText(/EN DÉFAVEUR \(/)).not.toBeInTheDocument()
    expect(screen.queryByText(/CONFLITS \(/)).not.toBeInTheDocument()
    expect(screen.getByText(/Décision abcdef12 · exécution run00000/)).toBeInTheDocument()
  })
})
