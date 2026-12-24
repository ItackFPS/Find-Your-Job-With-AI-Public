import { useTranslation } from 'react-i18next'
import type { JobsParams } from './useJobsParams'

type View = JobsParams['view']

/** The offer views, each with the number of offers it holds. Arrow keys move between them. */
export function ViewTabs({ view, counts, panelId, onSelect }: {
  view: View
  counts: Record<View, number | undefined>
  panelId: string
  onSelect: (view: View) => void
}) {
  const { t, i18n } = useTranslation()
  const tabs: [View, string][] = [['all', t('jobs.views.all')], ['tracked', t('jobs.views.tracked')]]

  function onKeyDown(e: React.KeyboardEvent<HTMLDivElement>) {
    const step = e.key === 'ArrowRight' ? 1 : e.key === 'ArrowLeft' ? -1 : 0
    if (!step) return
    e.preventDefault()
    const at = tabs.findIndex(([key]) => key === view)
    const next = (at + step + tabs.length) % tabs.length
    onSelect(tabs[next][0])
    e.currentTarget.querySelectorAll<HTMLButtonElement>('[role=tab]')[next].focus()
  }

  return (
    <div role="tablist" aria-label={t('jobs.views.label')} onKeyDown={onKeyDown} style={{ display: 'flex', gap: 'var(--space-1)' }}>
      {tabs.map(([key, label]) => {
        const selected = key === view
        const count = counts[key]
        return (
          <button
            key={key}
            type="button"
            role="tab"
            aria-selected={selected}
            aria-controls={panelId}
            tabIndex={selected ? 0 : -1}
            onClick={() => onSelect(key)}
            style={{
              minHeight: 'var(--target-min)', padding: '0 var(--space-3)', border: 'none', background: 'transparent',
              borderBottom: `2px solid ${selected ? 'var(--color-accent)' : 'transparent'}`, font: 'inherit', cursor: 'pointer',
              color: selected ? 'var(--color-text)' : 'var(--color-muted)',
              fontWeight: selected ? 'var(--font-weight-semibold)' : undefined,
            }}
          >
            {label}
            {count !== undefined && <span style={{ color: 'var(--color-muted)' }}> {count.toLocaleString(i18n.language)}</span>}
          </button>
        )
      })}
    </div>
  )
}
