import { useTranslation } from 'react-i18next'
import type { EducationEntry } from '../../api/client'
import { inputStyle } from './shared'

type Level = NonNullable<EducationEntry['level']>

// One "Diplôme le plus élevé" (#343, owner answers 2026-12-05 Q4–Q6): the six French/EQF levels
// the education check compares (src/models/levels.py), each saved under one canonical name.
// tests/test_education_levels_v2.py checks this table against the backend.
const CANONICAL: Record<Level, string> = {
  3: 'CAP/BEP',
  4: 'Bac',
  5: 'Bac+2',
  6: 'Bac+3',
  7: 'Bac+5',
  8: 'Doctorat',
}
const LEVELS = [3, 4, 5, 6, 7, 8] as const

/** The highest obtained diploma: in-progress or unlevelled entries are not held. */
function highestHeldLevel(entries: EducationEntry[]): Level | null {
  const held = entries.filter(e => e.level !== null && !e.in_progress).map(e => e.level as Level)
  return held.length ? (Math.max(...held) as Level) : null
}

/** Shows the highest held level. Choosing a level writes exactly one entry (none for
 *  "Non renseigné"); the server also keeps only the highest held one when the profile is saved. */
export function HighestDiplomaSelect({ entries, onChange }: {
  entries: EducationEntry[]
  onChange: (entries: EducationEntry[]) => void
}) {
  const { t } = useTranslation()
  const current = highestHeldLevel(entries)
  const choose = (raw: string) => {
    if (raw === '') return onChange([])
    const level = Number(raw) as Level
    const held = entries.find(e => e.level === level && !e.in_progress)
    onChange([held ?? { id: 'edu-1', qualification: CANONICAL[level], level, field: null, institution: null,
      year: null, in_progress: false, foreign: false }])
  }
  return (
    <label style={{ display: 'flex', flexDirection: 'column', gap: '0.4rem' }}>
      <span style={{ fontWeight: 600, fontSize: '0.87rem' }}>{t('profile.education.highest.label')}</span>
      <select
        aria-label={t('profile.education.highest.label')}
        value={current === null ? '' : String(current)}
        onChange={e => choose(e.target.value)}
        style={{ ...inputStyle, maxWidth: '360px' }}
      >
        <option value="">{t('profile.education.highest.none')}</option>
        {LEVELS.map(level => (
          <option key={level} value={String(level)}>{t(`profile.education.highest.options.${level}`)}</option>
        ))}
      </select>
      <span style={{ fontSize: '0.8rem', color: 'var(--color-muted)' }}>{t('profile.education.hint')}</span>
    </label>
  )
}
