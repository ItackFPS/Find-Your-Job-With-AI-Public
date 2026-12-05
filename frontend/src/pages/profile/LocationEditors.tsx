import { useState, useEffect } from 'react'
import { searchPlaces, type HomePlace, type PlaceSuggestion } from '../../api/client'
import { useTranslation } from 'react-i18next'
import { inputStyle } from './shared'

export function HomePicker({ value, onChange }: { value: HomePlace | null; onChange: (v: HomePlace | null) => void }) {
  const { t } = useTranslation()
  const [query, setQuery] = useState('')
  const [results, setResults] = useState<PlaceSuggestion[]>([])
  const searchable = query.trim().length >= 2
  const shown = searchable ? results : []
  useEffect(() => {
    if (!searchable) return
    let cancelled = false
    const timer = setTimeout(() => {
      searchPlaces(query.trim()).then(r => { if (!cancelled) setResults(r) }).catch(() => { if (!cancelled) setResults([]) })
    }, 200)
    return () => { cancelled = true; clearTimeout(timer) }
  }, [query, searchable])
  const pick = (p: PlaceSuggestion) => {
    onChange({ name: p.name, insee: p.insee, lat: p.lat, lon: p.lon, department: p.department, precision: 'commune' })
    setQuery('')
    setResults([])
  }
  return (
    <div>
      <div style={{ fontSize: '0.85rem', marginBottom: '0.5rem' }}>
        {value
          ? <>{value.name}{value.department ? ` (${value.department})` : ''}
              {value.precision === 'department' && (
                <span style={{ color: 'var(--color-muted)' }}> — {t('profile.fields.homeDepartmentCentre')}</span>
              )}
              <button
                type="button"
                onClick={() => onChange(null)}
                style={{ marginLeft: '0.6rem', background: 'none', border: '1px solid var(--color-border)',
                         borderRadius: '6px', padding: '0.1rem 0.5rem', color: 'var(--color-muted)',
                         cursor: 'pointer', fontSize: '0.8rem' }}
              >
                {t('profile.fields.homeClear')}
              </button></>
          : <span style={{ color: 'var(--color-muted)' }}>{t('profile.fields.homeNotSet')}</span>}
      </div>
      <input
        style={inputStyle}
        value={query}
        onChange={e => setQuery(e.target.value)}
        placeholder={t('profile.fields.homePlaceholder')}
        aria-label={t('profile.fields.home')}
      />
      {shown.length > 0 && (
        <div role="listbox" style={{ border: '1px solid var(--color-border)', borderRadius: '7px', marginTop: '0.3rem' }}>
          {shown.map(p => (
            <button
              key={p.insee}
              role="option"
              aria-selected={false}
              onClick={() => pick(p)}
              style={{ display: 'block', width: '100%', textAlign: 'left', background: 'none', border: 'none',
                       padding: '0.4rem 0.8rem', color: 'var(--color-text)', cursor: 'pointer', fontSize: '0.87rem' }}
            >
              {p.name} <span style={{ color: 'var(--color-muted)' }}>{p.department_name ?? p.department}</span>
            </button>
          ))}
        </div>
      )}
    </div>
  )
}
