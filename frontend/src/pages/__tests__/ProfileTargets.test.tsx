import { describe, it, expect, vi, beforeEach } from 'vitest'
import { render, screen } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { MemoryRouter } from 'react-router-dom'
import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import { profile as v1Profile, resolveFixture } from '../../test/apiFixtures'
import { ToastProvider } from '../../components'
import type { Profile as ProfileT } from '../../api/client'
import Profile from '../Profile'

const net: { profile: ProfileT; put: unknown[] } = { profile: v1Profile, put: [] }

vi.mock('axios', () => {
  const client = {
    get: async (url: string) => {
      const p = url.replace(/^\/api/, '').split('?')[0]
      return { data: p === '/profile' ? net.profile : resolveFixture(p) ?? [] }
    },
    post: async () => ({ data: {} }),
    put: async (_url: string, body: unknown) => { net.put.push(body); return { data: body } },
    patch: async () => ({ data: {} }),
  }
  return { default: { create: () => client } }
})

function renderPage() {
  const queryClient = new QueryClient({ defaultOptions: { queries: { retry: false } } })
  return render(
    <QueryClientProvider client={queryClient}>
      <MemoryRouter><ToastProvider><Profile /></ToastProvider></MemoryRouter>
    </QueryClientProvider>,
  )
}

const v2: ProfileT = {
  ...v1Profile, profile_version: 2, experiences: [], education: [], review: null,
  targets: { levels: ['junior'], stretch: false, years_override: null },
}

beforeEach(() => { net.put = [] })

describe('Profile career targets', () => {
  it('edits grouped target levels on a v2 profile, without the keyword lists or the stretch switch', async () => {
    net.profile = v2
    renderPage()
    expect(await screen.findByText('Niveaux de carrière visés')).toBeInTheDocument()
    expect(screen.queryByText('Mots-clés de séniorité exclus')).not.toBeInTheDocument()
    expect(screen.queryByText('Afficher les postes un cran au-dessus')).not.toBeInTheDocument()
    // Four choices only: Junior groups graduate + junior, Senior groups mid to manager.
    for (const name of ['Jeune diplômé / débutant', 'Confirmé', 'Lead', 'Manager'])
      expect(screen.queryByRole('button', { name })).not.toBeInTheDocument()
    await userEvent.click(screen.getByRole('button', { name: 'Senior' }))
    await userEvent.click(screen.getByRole('button', { name: 'Enregistrer le profil' }))
    const saved = net.put.at(-1) as ProfileT
    expect(saved.targets).toEqual({ levels: ['graduate', 'junior', 'mid', 'senior', 'lead', 'manager'],
      stretch: false, years_override: null })
  })

  it('keeps the v1 keyword lists for a profile not yet converted', async () => {
    net.profile = v1Profile
    renderPage()
    expect(await screen.findByText('Mots-clés de séniorité exclus')).toBeInTheDocument()
    expect(screen.queryByText('Niveaux de carrière visés')).not.toBeInTheDocument()
  })
})

describe('Profile page sections (France only, #343)', () => {
  it('shows home and distance but no countries, remote scope, remote choices, location priorities or work modes', async () => {
    net.profile = v2
    renderPage()
    expect(await screen.findByText('Domicile')).toBeInTheDocument()
    expect(screen.getByRole('slider')).toBeInTheDocument()
    for (const gone of ['Pays préférés', 'Périmètre du télétravail', 'Télétravail accepté', 'Priorités de lieu', 'Modes de travail']) {
      expect(screen.queryByText(gone)).not.toBeInTheDocument()
    }
  })
})

const edu = (id: string, qualification: string, level: 3 | 4 | 5 | 6 | 7 | 8, in_progress = false) =>
  ({ id, qualification, level, field: null, institution: null, year: null, in_progress, foreign: false })

describe('Profile highest diploma (#343)', () => {
  it('shows the highest held diploma', async () => {
    net.profile = { ...v2, education: [edu('edu-1', 'Licence', 6), edu('edu-2', 'Master', 7, true)] }
    renderPage()
    expect(await screen.findByRole('combobox', { name: 'Diplôme le plus élevé' })).toHaveValue('6')
    expect(screen.queryByRole('button', { name: 'Ajouter un diplôme' })).not.toBeInTheDocument()
  })

  it('saving a chosen level sends one entry', async () => {
    net.profile = { ...v2, education: [edu('edu-1', 'Licence', 6), edu('edu-2', 'BTS', 5)] }
    renderPage()
    await userEvent.selectOptions(await screen.findByRole('combobox', { name: 'Diplôme le plus élevé' }), '7')
    await userEvent.click(screen.getByRole('button', { name: 'Enregistrer le profil' }))
    const saved = net.put.at(-1) as ProfileT
    expect(saved.education).toEqual([edu('edu-1', 'Bac+5', 7)])
  })

  it('leaves the stored diplomas to the save when the level is not changed', async () => {
    // The server keeps the highest held one (with its own name) when the profile is saved.
    const stored = [edu('edu-3', 'Licence pro', 6), edu('edu-4', 'BTS', 5)]
    net.profile = { ...v2, education: stored }
    renderPage()
    expect(await screen.findByRole('combobox', { name: 'Diplôme le plus élevé' })).toHaveValue('6')
    await userEvent.click(screen.getByRole('button', { name: 'Enregistrer le profil' }))
    expect((net.put.at(-1) as ProfileT).education).toEqual(stored)
  })

  it('Non renseigné sends no diploma', async () => {
    net.profile = { ...v2, education: [edu('edu-1', 'Licence', 6)] }
    renderPage()
    await userEvent.selectOptions(await screen.findByRole('combobox', { name: 'Diplôme le plus élevé' }), '')
    await userEvent.click(screen.getByRole('button', { name: 'Enregistrer le profil' }))
    expect((net.put.at(-1) as ProfileT).education).toEqual([])
  })
})

describe('Profile experience card', () => {
  it('has no Parcours professionnel (nothing reads it, #343)', async () => {
    net.profile = v2
    renderPage()
    expect(await screen.findByText('Niveaux de carrière visés')).toBeInTheDocument()
    expect(screen.queryByText('Parcours professionnel')).not.toBeInTheDocument()
    expect(screen.queryByRole('button', { name: 'Ajouter un poste' })).not.toBeInTheDocument()
  })

  it('max years sits in the experience card next to the target levels', async () => {
    net.profile = v2
    renderPage()
    const stretch = await screen.findByText(/Un mot de séniorité dans le titre/)
    const maxYears = screen.getByText('Années d’expérience maximum (facultatif)')
    // The max-years field comes right after the target levels, no other field in between.
    expect(stretch.compareDocumentPosition(maxYears) & Node.DOCUMENT_POSITION_FOLLOWING).toBeTruthy()
    const between = screen.getAllByText(/./).filter(el =>
      (stretch.compareDocumentPosition(el) & Node.DOCUMENT_POSITION_FOLLOWING)
      && (el.compareDocumentPosition(maxYears) & Node.DOCUMENT_POSITION_FOLLOWING)
      && el.tagName === 'SPAN' && el.getAttribute('style')?.includes('font-weight'))
    expect(between).toHaveLength(0)
  })

  it('asks for a home town when none is set', async () => {
    net.profile = { ...v2, geography: { ...v2.geography, home: null } }
    renderPage()
    expect(await screen.findByRole('note')).toHaveTextContent(/votre commune/)
  })
})
