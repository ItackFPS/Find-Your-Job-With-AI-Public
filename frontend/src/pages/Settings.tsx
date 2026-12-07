import { useTranslation } from 'react-i18next'
import { DataCard, DeleteAllCard, EraseCard, LearningCard } from '../components/settings'

// Settings: the user's data (issue #82). Issue #344 removed Sources, then the background
// collection and daily-run cards: nothing runs on its own any more (owner Q9).
export default function Settings() {
  const { t } = useTranslation()
  return (
    <div style={{ display: 'flex', flexDirection: 'column', gap: 'var(--space-4)', maxWidth: '60rem' }}>
      <div>
        <h1 style={{ marginBottom: 'var(--space-1)' }}>{t('settings.title')}</h1>
        <p style={{ margin: 0, color: 'var(--color-muted)' }}>{t('settings.subtitle')}</p>
      </div>
      <DataCard />
      <LearningCard />
      <EraseCard />
      <DeleteAllCard />
    </div>
  )
}
