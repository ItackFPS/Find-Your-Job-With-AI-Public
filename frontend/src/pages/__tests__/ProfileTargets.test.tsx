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
  it('edits target levels and stretch on a v2 profile, without the keyword lists', async () => {
    net.profile = v2
    renderPage()
    expect(await screen.findByText('Niveaux de carrière visés')).toBeInTheDocument()
    expect(screen.queryByText('Mots-clés de séniorité exclus')).not.toBeInTheDocument()
    await userEvent.click(screen.getByRole('button', { name: 'Confirmé' }))
    await userEvent.click(screen.getByText('Afficher les postes un cran au-dessus'))
    await userEvent.click(screen.getByRole('button', { name: 'Enregistrer le profil' }))
    const saved = net.put.at(-1) as ProfileT
    expect(saved.targets).toEqual({ levels: ['junior', 'mid'], stretch: true, years_override: null })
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

describe('Profile education levels', () => {
  it('derives the level from a French qualification and lets a foreign degree pick one', async () => {
    net.profile = { ...v2, education: [] }
    renderPage()
    await userEvent.click(await screen.findByRole('button', { name: 'Ajouter un diplôme' }))
    await userEvent.selectOptions(screen.getByLabelText('Diplôme'), 'BUT')
    expect(screen.getByText('niveau 6')).toBeInTheDocument()
    expect(screen.queryByText('Niveau de diplôme maximum (Bac+N)')).not.toBeInTheDocument()
    await userEvent.click(screen.getByRole('button', { name: 'Ajouter un diplôme' }))
    const second = screen.getAllByLabelText('Diplôme')[1]
    await userEvent.selectOptions(second, 'Autre / diplôme étranger')
    const name = screen.getByLabelText('Intitulé du diplôme')
    expect(name).toHaveValue('Licence')               // never left empty
    await userEvent.clear(name)
    await userEvent.type(name, 'MSc')
    await userEvent.selectOptions(screen.getByLabelText('Niveau'), '7')
    await userEvent.click(screen.getByRole('button', { name: 'Enregistrer le profil' }))
    const saved = net.put.at(-1) as ProfileT
    expect(saved.education?.map(e => [e.qualification, e.level, e.foreign])).toEqual([['BUT', 6, false], ['MSc', 7, true]])
  })
})

describe('Profile education levels (migrated entry)', () => {
  it('recognises a migrated lower-case qualification name', async () => {
    net.profile = { ...v2, education: [{ id: 'edu-1', qualification: 'master', level: 7, field: null,
      institution: null, year: null, in_progress: false, foreign: false }] }
    renderPage()
    expect(await screen.findByLabelText('Diplôme')).toHaveValue('Master')
    expect(screen.queryByLabelText('Intitulé du diplôme')).not.toBeInTheDocument()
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
    const stretch = await screen.findByText('Afficher les postes un cran au-dessus')
    const maxYears = screen.getByText('Années d’expérience maximum (facultatif)')
    // The max-years field comes right after the stretch switch, no other field in between.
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
