import { describe, it, expect, afterEach } from 'vitest'
import { act, render, screen } from '@testing-library/react'
import i18n from '../../i18n'
import { SourceStatus } from '../SourceStatus'

describe('SourceStatus', () => {
  afterEach(async () => { await act(async () => { await i18n.changeLanguage('en') }) })

  it('shows a skipped source with what to set up', () => {
    render(<SourceStatus status="skipped" reason="INDEED_API_KEY is not set." />)
    expect(screen.getByText('Ignoré')).toBeInTheDocument()
    expect(screen.getByText('INDEED_API_KEY is not set.')).toBeInTheDocument()
  })

  it('says a fixed skip reason in the interface language, from its key', () => {
    // Phase B B11: the server's English text reached the French UI.
    render(<SourceStatus status="skipped" reason="SERVER TEXT" reasonKey="frozen" />)
    expect(screen.getByText(/Collecte en pause le temps de vérifier chaque source \(temporaire\)\. Vos offres enregistrées, vos offres sauvegardées et vos candidatures sont conservées\. Une source ne revient qu’après avoir passé ses vérifications et que vous l’avez réactivée\./)).toBeInTheDocument()
    expect(screen.queryByText('SERVER TEXT')).not.toBeInTheDocument()
  })

  it('shows the recorded reason when the key is unknown', () => {
    render(<SourceStatus status="skipped" reason="kept as is" reasonKey="no_such_key" />)
    expect(screen.getByText('kept as is')).toBeInTheDocument()
  })

  it('tells a failed source apart from a completed one', () => {
    const { rerender } = render(<SourceStatus status="failed" />)
    expect(screen.getByText('Échec')).toBeInTheDocument()
    rerender(<SourceStatus status="completed" />)
    expect(screen.getByText('Terminé')).toBeInTheDocument()
    expect(screen.queryByText('Échec')).not.toBeInTheDocument()
  })

  it('claims nothing for runs recorded before statuses existed', () => {
    render(<SourceStatus status={undefined} />)
    expect(screen.getByText('-')).toBeInTheDocument()
    expect(screen.queryByText('Terminé')).not.toBeInTheDocument()
  })

  it('says a breaker pause in the interface language with the last error', async () => {
    // #274: the paused row's English text reached the French UI.
    render(<SourceStatus status="paused" reason="SERVER TEXT" reasonKey="breaker_paused" consecutiveFailures={3}
      pausedUntil="2026-12-02T18:00:00+00:00" lastError="HTTP 403" />)
    expect(screen.getByText(/En pause après 3 échecs, nouvel essai le/)).toBeInTheDocument()
    expect(screen.getByText('Dernière erreur : HTTP 403')).toBeInTheDocument()
    expect(screen.queryByText('SERVER TEXT')).not.toBeInTheDocument()

    await act(async () => { await i18n.changeLanguage('fr') })
    expect(screen.getByText(/En pause après 3 échecs, nouvel essai le/)).toBeInTheDocument()
    expect(screen.getByText('Dernière erreur : HTTP 403')).toBeInTheDocument()
  })

  it('shows the recorded reason of an old pause row', () => {
    render(<SourceStatus status="paused" reason="paused after 3 failed runs in a row" reasonKey="breaker_paused" />)
    expect(screen.getByText('paused after 3 failed runs in a row')).toBeInTheDocument()
  })
})
