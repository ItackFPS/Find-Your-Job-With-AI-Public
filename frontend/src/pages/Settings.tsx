import { useTranslation } from 'react-i18next'
import { BackgroundCard, DailyRunsCard, DataCard, DeleteAllCard, EraseCard, LearningCard, ModelDownloadCard } from '../components/settings'

// Settings: background collection and the user's data (issue #82; Sources removed by #344):
// everything about collection, without a terminal or a settings file.
export default function Settings() {
  const { t } = useTranslation()
  return (
    <div style={{ display: 'flex', flexDirection: 'column', gap: 'var(--space-4)', maxWidth: '60rem' }}>
      <div>
        <h1 style={{ marginBottom: 'var(--space-1)' }}>{t('settings.title')}</h1>
        <p style={{ margin: 0, color: 'var(--color-muted)' }}>{t('settings.subtitle')}</p>
      </div>
      <BackgroundCard />
      <DailyRunsCard />
      <ModelDownloadCard />
      <DataCard />
      <LearningCard />
      <EraseCard />
      <DeleteAllCard />
    </div>
  )
}
