import { useEffect, useId, useRef, useState, type ReactNode } from 'react'
import { useQuery } from '@tanstack/react-query'
import { useTranslation } from 'react-i18next'
import { getAllDepartments, type CountriesResponse } from '../../api/client'
import { Button } from '../../components'
import { JOB_TIERS, type JobsParams } from './useJobsParams'

const fieldStyle: React.CSSProperties = {
  background: 'var(--color-surface)', border: '1px solid var(--color-border)', borderRadius: 'var(--radius-sm)',
  padding: '0.4rem 0.75rem', color: 'var(--color-text)', fontSize: '0.85rem', width: '100%',
}

function Field({ label, children }: { label: string; children: ReactNode }) {
  return (
    <label style={{ display: 'grid', gap: 'var(--space-1)', fontSize: '0.8rem', color: 'var(--color-muted)' }}>
      {label}
      {children}
    </label>
  )
}

/** The "Filtres" button and its panel. Escape or a click outside closes it. */
export function FiltersMenu({ params, set, activeFilters, countries }: {
  params: JobsParams
  set: (patch: Partial<JobsParams>) => void
  activeFilters: number
  countries: CountriesResponse | undefined
}) {
  const { t } = useTranslation()
  const [open, setOpen] = useState(false)
  const panelId = useId()
  const root = useRef<HTMLDivElement>(null)
  const button = useRef<HTMLButtonElement>(null)
  const isFrance = params.country.toLowerCase() === 'france'
  const { data: departments } = useQuery({
    queryKey: ['departments-all'], queryFn: getAllDepartments, staleTime: Infinity,
  })

  useEffect(() => {
    if (!open) return
    const onPointerDown = (e: PointerEvent) => {
      if (!root.current?.contains(e.target as Node)) setOpen(false)
    }
    document.addEventListener('pointerdown', onPointerDown)
    return () => document.removeEventListener('pointerdown', onPointerDown)
  }, [open])

  return (
    <div
      ref={root}
      style={{ position: 'relative' }}
      onKeyDown={e => {
        if (!open) return
        e.stopPropagation()   // the review keys must not act behind the open menu
        if (e.key !== 'Escape') return
        setOpen(false)
        button.current?.focus()
      }}
    >
      <Button ref={button} aria-expanded={open} aria-controls={open ? panelId : undefined} onClick={() => setOpen(o => !o)}>
        {activeFilters > 0 ? t('jobs.filters.buttonActive', { count: activeFilters }) : t('jobs.filters.button')}
      </Button>
      {open && (
        <div
          id={panelId}
          role="group"
          aria-label={t('jobs.filters.button')}
          style={{
            position: 'absolute', right: 0, top: 'calc(100% + var(--space-1))', zIndex: 20, width: '300px',
            display: 'grid', gap: 'var(--space-3)', padding: 'var(--space-4)', background: 'var(--color-surface)',
            border: '1px solid var(--color-border)', borderRadius: 'var(--radius-md)', boxShadow: 'var(--shadow-md)',
          }}
        >
          <Field label={t('jobs.filters.tier')}>
            <select value={params.tier} title={t('jobs.minTierTitle')} style={fieldStyle} onChange={e => set({ tier: e.target.value })}>
              {JOB_TIERS.map(tier => <option key={tier} value={tier}>{t(`jobs.minTier.${tier}`)}</option>)}
            </select>
          </Field>
          <Field label={t('jobs.filters.workMode')}>
            <select
              value={params.remote === undefined ? '' : String(params.remote)}
              style={fieldStyle}
              onChange={e => set({ remote: e.target.value === '' ? undefined : e.target.value === 'true' })}
            >
              <option value="">{t('jobs.allModes')}</option>
              <option value="true">{t('jobs.remoteOnly')}</option>
              <option value="false">{t('jobs.onsiteOnly')}</option>
            </select>
          </Field>
          <Field label={t('jobs.filters.country')}>
            <select value={params.country} style={fieldStyle} onChange={e => set({ country: e.target.value, department: '' })}>
              <option value="">
                {countries ? t('jobs.allCountriesCount', { count: countries.total }) : t('jobs.allCountries')}
              </option>
              {/* A country from the address stays selectable while its count loads or is zero. */}
              {params.country && !countries?.facets.some(f => f.name === params.country) && (
                <option value={params.country}>{params.country}</option>
              )}
              {countries?.facets.map(f => (
                <option key={f.name} value={f.name}>
                  {f.name === '_worldwide' ? t('jobs.worldwide', { count: f.count }) : t('jobs.countryCount', { name: f.name, count: f.count })}
                </option>
              ))}
            </select>
          </Field>
          <Field label={t('jobs.filters.department')}>
            <select
              value={params.department}
              disabled={!isFrance}
              title={isFrance ? t('jobs.departmentTitle') : t('jobs.departmentDisabledTitle')}
              style={{ ...fieldStyle, opacity: isFrance ? 1 : 0.45, cursor: isFrance ? 'pointer' : 'not-allowed' }}
              onChange={e => set({ department: e.target.value })}
            >
              <option value="">{t('jobs.allDepartments')}</option>
              {departments?.map(d => <option key={d.code} value={d.code}>{d.name} ({d.code})</option>)}
            </select>
          </Field>
          <label style={{ display: 'flex', alignItems: 'center', gap: 'var(--space-2)', fontSize: '0.85rem' }}>
            <input type="checkbox" checked={params.expired} onChange={e => set({ expired: e.target.checked })} />
            {t('jobs.includeExpired')}
          </label>
        </div>
      )}
    </div>
  )
}
