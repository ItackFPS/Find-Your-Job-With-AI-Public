import { useTranslation } from 'react-i18next'
import { DataCard } from '../components/settings'

// Settings: the user's data (issue #82). Only Données is left: Sources, background collection,
// daily runs, Apprentissage and Delete all (issue #344) and Effacer mon activité are gone.
export default function Settings() {
  const { t } = useTranslation()
  return (
    <div style={{ display: 'flex', flexDirection: 'column', gap: 'var(--space-4)', maxWidth: '60rem' }}>
      <div>
        <h1 style={{ marginBottom: 'var(--space-1)' }}>{t('settings.title')}</h1>
        <p style={{ margin: 0, color: 'var(--color-muted)' }}>{t('settings.subtitle')}</p>
      </div>
      <DataCard />
    </div>
  )
}
