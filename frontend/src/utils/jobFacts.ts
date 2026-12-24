import type { TFunction } from 'i18next'
import type { Job } from '../api/client'
import { daysAgo } from './formatDate'

// Canonical Job.employment_type values (src/pipeline/normalize.py), shown in French.
const EMPLOYMENT_TYPES = new Set(['full-time', 'part-time', 'contract', 'internship'])

/** The contract in French, or as the source wrote it when it is not a canonical value. */
export function contractLabel(type: string, t: TFunction): string {
  return EMPLOYMENT_TYPES.has(type) ? t(`jobDetail.employmentTypes.${type}`) : type
}

// Some sources give monthly, daily or hourly amounts without saying so: below this, an amount
// cannot be a yearly full-time salary in France and is not shown.
const MIN_YEARLY_SALARY = 12_000

function salaryLabel(job: Job): string | null {
  const amounts = [job.salary_min, job.salary_max].filter((n): n is number => typeof n === 'number' && n > 0)
  if (amounts.length === 0 || job.salary_currency !== 'EUR' || Math.min(...amounts) < MIN_YEARLY_SALARY) return null
  const thousands = [...new Set(amounts.sort((a, b) => a - b).map(n =>
    (n / 1000).toLocaleString('fr-FR', { maximumFractionDigits: 1 })))]
  return `${thousands.join('–')} k€`
}

/** The place an offer names: the resolved one, else what the source wrote. */
export const placeLabel = (job: Job): string | null => job.place_name ?? job.location

export function distanceLabel(job: Job): string | null {
  if (typeof job.distance_km !== 'number') return null
  return `${job.distance_approximate ? '≈ ' : ''}${job.distance_km} km`
}

/** What decides whether an offer is worth opening, in a fixed order; unknown facts are left out. */
export function jobFacts(job: Job, t: TFunction): string[] {
  const age = daysAgo(job.published_at)
  return [
    distanceLabel(job) ?? placeLabel(job),
    job.remote_kind ? t(`jobs.facts.${job.remote_kind}`) : null,
    salaryLabel(job),
    job.employment_type ? contractLabel(job.employment_type, t) : null,
    age === null ? null : age <= 0 ? t('jobs.facts.today') : t('jobs.facts.days', { days: age }),
  ].filter((fact): fact is string => !!fact)
}
