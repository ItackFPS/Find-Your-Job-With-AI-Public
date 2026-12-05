import { describe, it, expect } from 'vitest'
import { IntlMessageFormat } from 'intl-messageformat'
import i18n from '..'
import { pseudoLocalize } from '../pseudo'

describe('pseudoLocalize', () => {
  it('accents and lengthens text, wrapped in markers', () => {
    const out = pseudoLocalize('Save profile')
    expect(out.startsWith('[!! ') && out.endsWith(' !!]')).toBe(true)
    expect(out).not.toMatch(/[A-Za-z]{2,}/)
    expect(out.length).toBeGreaterThan('Save profile'.length * 1.3)
  })

  it('keeps ICU placeholders, plural keywords, # and tags working', () => {
    const msg = pseudoLocalize('{count, plural, one {# job} other {# jobs}} in <b>{place}</b> <cmd/>')
    const formatted = new IntlMessageFormat(msg, 'en', undefined, { ignoreTag: true }).format({ count: 3, place: 'Toulon' })
    expect(formatted).toContain('3 ĵööƀš')
    expect(formatted).toContain('<b>Toulon</b>')
    expect(formatted).toContain('<cmd/>')
  })
})

describe('French-only interface (#341)', () => {
  it('renders French, with no other language to choose', () => {
    expect(i18n.language).toBe('fr')
    expect(document.documentElement.lang).toBe('fr')
    expect(i18n.t('jobDetail.personalization.feedbackCount', { count: 2 })).toBe(' (2 retours)')
    expect(i18n.options.supportedLngs).not.toContain('en')
  })
})
