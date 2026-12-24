// What an offer card says: distance or place, remote mode, yearly salary, contract, age.
import { describe, expect, it } from 'vitest'
import i18n from '../../i18n'
import type { Job } from '../../api/client'
import { job } from '../../test/apiFixtures'
import { jobFacts } from '../jobFacts'

const bare: Job = {
  ...job, location: null, employment_type: null, salary_min: null, salary_max: null, published_at: null,
}
const facts = (extra: Partial<Job>) => jobFacts({ ...bare, ...extra }, i18n.t)
const daysFromNow = (days: number) => new Date(Date.now() + days * 86_400_000).toISOString()

describe('jobFacts', () => {
  it('shows the distance, marked when it is approximate', () => {
    expect(facts({ distance_km: 12 })).toEqual(['12 km'])
    expect(facts({ distance_km: 0 })).toEqual(['0 km'])
    expect(facts({ distance_km: 40, distance_approximate: true })).toEqual(['≈ 40 km'])
  })

  it('falls back to the resolved place, then to what the source wrote', () => {
    expect(facts({ distance_km: null, place_name: 'Lyon', location: 'B8 Lyon' })).toEqual(['Lyon'])
    expect(facts({ distance_km: null, place_name: null, location: 'Lyon 3e' })).toEqual(['Lyon 3e'])
    expect(facts({})).toEqual([])
  })

  it('names the remote mode', () => {
    expect(facts({ remote_kind: 'hybrid' })).toEqual(['Hybride'])
    expect(facts({ remote_kind: 'remote' })).toEqual(['Télétravail'])
  })

  it('shows a yearly salary in thousands', () => {
    expect(facts({ salary_min: 24000, salary_max: 28000 })).toEqual(['24–28 k€'])
    expect(facts({ salary_min: 25000 })).toEqual(['25 k€'])
    expect(facts({ salary_min: 24500, salary_max: 24500 })).toEqual(['24,5 k€'])
    expect(facts({ salary_max: 30000 })).toEqual(['30 k€'])
  })

  it('hides an amount that is not yearly, or not in euros', () => {
    expect(facts({ salary_min: 2100, salary_max: 2400 })).toEqual([])
    expect(facts({ salary_min: 2100, salary_max: 28000 })).toEqual([])
    expect(facts({ salary_min: 30000, salary_currency: 'CHF' })).toEqual([])
  })

  it('names the contract like the offer page does', () => {
    expect(facts({ employment_type: 'full-time' })).toEqual(['Temps plein'])
    expect(facts({ employment_type: 'CDI' })).toEqual(['CDI'])
  })

  it('gives the age in days, never a negative one', () => {
    expect(facts({ published_at: daysFromNow(-2.5) })).toEqual(['2 j'])
    expect(facts({ published_at: daysFromNow(-0.1) })).toEqual(['aujourd’hui'])
    expect(facts({ published_at: daysFromNow(0.1) })).toEqual(['aujourd’hui'])
  })

  it('keeps one order', () => {
    expect(facts({
      distance_km: 18, remote_kind: 'hybrid', salary_min: 30000, salary_max: 34000,
      employment_type: 'full-time', published_at: daysFromNow(-5.5),
    })).toEqual(['18 km', 'Hybride', '30–34 k€', 'Temps plein', '5 j'])
  })
})
