import { describe, it, expect, vi, beforeEach } from 'vitest'
import { render, screen, waitFor } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { MemoryRouter } from 'react-router-dom'
import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import { profile as v1Profile, resolveFixture } from '../../test/apiFixtures'
import { ToastProvider } from '../../components'
import type { Profile as ProfileT } from '../../api/client'
import Onboarding from '../Onboarding'

// Like the shipped example: a Licence (level 6) and a 3-year limit the new user never chose.
const v2: ProfileT = {
  ...v1Profile, profile_version: 2, target_domains: [], experiences: [], review: null,
  education: [{ id: 'edu-1', qualification: 'Licence', level: 6, field: null, institution: null, year: null,
    in_progress: false, foreign: false }],
  experience: { ...v1Profile.experience, max_years: 3 },
  targets: { levels: [], stretch: false, years_override: null },
}
const home = { name: 'Lyon', insee: '69123', lat: 45.76, lon: 4.83, department: '69', precision: 'commune' }

const net = {
  onboarding: { started: false, step: 0, completed: false } as Record<string, unknown>,
  profile: v2,
  puts: [] as { url: string; body: Record<string, unknown> }[],
  posts: [] as string[],
}

vi.mock('axios', () => {
  const path = (url: string) => url.replace(/^\/api/, '').split('?')[0]
  const client = {
    get: async (url: string) => {
      const p = path(url)
      if (p === '/settings/onboarding') return { data: net.onboarding }
      if (p === '/profile') return { data: net.profile }
      if (p === '/geo/places') return { data: [{ ...home, department_name: 'Rhône' }] }
      return { data: resolveFixture(p) ?? [] }
    },
    post: async (url: string) => { net.posts.push(path(url)); return { data: { run_id: 'r', status: 'started' } } },
    put: async (url: string, body: Record<string, unknown>) => {
      net.puts.push({ url: path(url), body })
      if (path(url) === '/settings/onboarding') {
        net.onboarding = { ...net.onboarding, started: true, ...body }
        return { data: net.onboarding }
      }
      return { data: body }
    },
    patch: async () => ({ data: {} }),
  }
  return { default: { create: () => client } }
})

function show() {
  const queryClient = new QueryClient({ defaultOptions: { queries: { retry: false } } })
  return render(
    <QueryClientProvider client={queryClient}>
      <MemoryRouter><ToastProvider><Onboarding /></ToastProvider></MemoryRouter>
    </QueryClientProvider>,
  )
}
const next = () => userEvent.click(screen.getByRole('button', { name: 'Suivant' }))
const onboardingPuts = () => net.puts.filter(p => p.url === '/settings/onboarding').map(p => p.body)
const profilePut = () => net.puts.filter(p => p.url === '/profile').at(-1)?.body as ProfileT | undefined

async function fillTheProfileStep() {
  await userEvent.type(await screen.findByPlaceholderText(/Rechercher un domaine ou un métier/), 'Infirmier{Enter}')
  await userEvent.type(screen.getByRole('textbox', { name: 'Domicile' }), 'Lyon')
  await userEvent.click(await screen.findByRole('option', { name: /Lyon/ }))
}

beforeEach(() => {
  net.onboarding = { started: false, step: 0, completed: false }
  net.profile = v2
  net.puts = []
  net.posts = []
})

describe('Onboarding', () => {
  it('states that any line of work can be searched and marks the setup as begun at once', async () => {
    show()
    expect(await screen.findByText(/La recherche part de votre profil : tous les métiers peuvent être cherchés\./)).toBeInTheDocument()
    await waitFor(() => expect(onboardingPuts()).toContainEqual({ step: 0 }))
  })

  it('shows three steps, without Sources, Rapprochement and the daily search', async () => {
    // Issue #344 (owner Q8, 2026-12-05): the wizard drops the Sources and Modèle steps;
    // owner Q9: nothing runs on its own, so the daily-search step goes too.
    show()
    await screen.findByText(/La recherche part de votre profil/)
    for (const label of ['Bienvenue', 'Votre recherche', 'Terminer']) {
      expect(screen.getAllByText(label).length).toBeGreaterThan(0)
    }
    expect(screen.queryByText('Recherche quotidienne')).not.toBeInTheDocument()
    expect(screen.queryByText('Rapprochement')).not.toBeInTheDocument()
    expect(screen.queryByText('Sources')).not.toBeInTheDocument()
  })

  it('resumes at the stored step', async () => {
    net.onboarding = { started: true, step: 2, completed: false }
    show()
    expect(await screen.findByRole('button', { name: 'Lancer ma première recherche' })).toBeInTheDocument()
  })

  it('will not leave the profile step without a field and a home town', async () => {
    net.onboarding = { started: true, step: 1, completed: false }
    show()
    expect(await screen.findByRole('button', { name: 'Suivant' })).toBeDisabled()
    expect(net.puts.some(p => p.url === '/profile')).toBe(false)
  })

  it('never offers the shipped example as the search', async () => {
    net.onboarding = { started: true, step: 1, completed: false, profile_saved: false }
    net.profile = { ...v2, target_domains: ['software_development'], geography: { ...v2.geography, home } as ProfileT['geography'] }
    show()
    expect(await screen.findByRole('button', { name: 'Suivant' })).toBeDisabled()
    expect(screen.queryByRole('button', { name: /software_development/ })).not.toBeInTheDocument()
  })

  it('saves the profile only on Next', async () => {
    net.onboarding = { started: true, step: 1, completed: false, profile_saved: true }
    net.profile = { ...v2, target_domains: ['healthcare'], geography: { ...v2.geography, home } as ProfileT['geography'] }
    show()
    await screen.findByRole('button', { name: 'Suivant' })
    expect(net.puts.some(p => p.url === '/profile')).toBe(false)
    await next()
    await waitFor(() => expect(net.puts.some(p => p.url === '/profile')).toBe(true))
    await waitFor(() => expect(onboardingPuts()).toContainEqual({ step: 2 }))
  })

  it('the profile step starts with no diploma and no years limit', async () => {
    net.onboarding = { started: true, step: 1, completed: false, profile_saved: false }
    show()
    await fillTheProfileStep()
    expect(screen.getByRole('combobox', { name: 'Diplôme le plus élevé' })).toHaveValue('')
    await next()
    await waitFor(() => expect(profilePut()).toBeDefined())
    expect(profilePut()?.education).toEqual([])
    expect(profilePut()?.experience.max_years).toBeNull()
  })

  it('choosing a diploma in the wizard saves it', async () => {
    net.onboarding = { started: true, step: 1, completed: false, profile_saved: false }
    show()
    await fillTheProfileStep()
    await userEvent.selectOptions(screen.getByRole('combobox', { name: 'Diplôme le plus élevé' }), '7')
    await next()
    await waitFor(() => expect(profilePut()).toBeDefined())
    expect(profilePut()?.education?.map(e => [e.qualification, e.level, e.in_progress])).toEqual([['Bac+5', 7, false]])
  })

  it('skipping completes the setup and starts no search', async () => {
    show()
    await userEvent.click(await screen.findByRole('button', { name: 'Ignorer la configuration' }))
    await waitFor(() => expect(onboardingPuts()).toContainEqual({ completed: true }))
    expect(net.posts).not.toContain('/pipeline/run')
  })

  it('the last step can start the first search', async () => {
    net.onboarding = { started: true, step: 2, completed: false }
    show()
    await userEvent.click(await screen.findByRole('button', { name: 'Lancer ma première recherche' }))
    await waitFor(() => expect(net.posts).toContain('/pipeline/run'))
    expect(onboardingPuts()).toContainEqual({ completed: true })
  })
})
