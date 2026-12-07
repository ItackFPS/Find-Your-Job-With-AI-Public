import { describe, it, expect } from 'vitest'
import { rejectionReasonLabel } from '../rejectionLabels'

// Canonical codes mirror src/pipeline/filter.py's _FILTER_CHECKS and
// src/requirements/models.py's HardRejectionReason.type — the backend keeps
// sending these unchanged; only the display label is presentation-only.
describe('rejectionReasonLabel', () => {
  it('maps known filter-stage codes to human-readable labels', () => {
    expect(rejectionReasonLabel('title_keywords')).toBe('Mots-clés du titre')
    expect(rejectionReasonLabel('seniority')).toBe('Séniorité')
    expect(rejectionReasonLabel('published_age')).toBe('Ancienneté de l’annonce')
    expect(rejectionReasonLabel('location')).toBe('Lieu')
  })

  it('maps known requirements-gate codes to human-readable labels', () => {
    expect(rejectionReasonLabel('experience')).toBe('Expérience')
    expect(rejectionReasonLabel('education')).toBe('Diplôme')
    expect(rejectionReasonLabel('principal_skill')).toBe('Compétence principale')
  })

  it('never includes a stage suffix like "(filter)" or "(requirements gate)"', () => {
    for (const code of ['title_keywords', 'seniority', 'published_age', 'experience', 'education', 'principal_skill', 'location']) {
      const label = rejectionReasonLabel(code)
      expect(label).not.toMatch(/\(/)
      expect(label).not.toMatch(/filter|requirements gate/i)
    }
  })

  it('falls back to "Autre motif" for an unknown code', () => {
    // Issue #345 F2: the app is French-only; an unknown code never shows as title-cased English.
    expect(rejectionReasonLabel('some_new_reason')).toBe('Autre motif')
    expect(rejectionReasonLabel('unknown')).toBe('Autre motif')
  })
})
