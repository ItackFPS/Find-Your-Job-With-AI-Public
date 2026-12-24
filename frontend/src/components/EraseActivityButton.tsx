import { useState } from 'react'
import { useMutation, useQueryClient } from '@tanstack/react-query'
import { useTranslation } from 'react-i18next'
import { eraseActivity } from '../api/client'
import { Button } from './Button'
import { useToast } from './toastContext'

/**
 * "Effacer mon activité" (owner decision 2026-12-08), at the bottom right of the dashboard: after
 * a confirmation, clears every application status, reopens every offer the user reported as
 * no longer available and forgets which offers were opened. Collected offers and the profile stay.
 */
export function EraseActivityButton() {
  const { t } = useTranslation()
  const toast = useToast()
  const queryClient = useQueryClient()
  const [confirming, setConfirming] = useState(false)
  const erase = useMutation({
    mutationFn: eraseActivity,
    onSuccess: result => {
      setConfirming(false)
      void queryClient.invalidateQueries()
      toast.show({ message: t('dashboard.erase.done', { statuses: result.application_statuses, reports: result.reports }), tone: 'success' })
    },
    onError: (err: unknown) => {
      setConfirming(false)
      const status = (err as { response?: { status?: number } }).response?.status
      toast.show({ message: t(status === 409 ? 'dashboard.erase.busy' : 'dashboard.erase.failed'), tone: status === 409 ? 'warning' : 'danger' })
    },
  })

  if (!confirming) {
    return <Button variant="ghost" onClick={() => setConfirming(true)}>{t('dashboard.erase.action')}</Button>
  }
  return (
    <div role="alertdialog" aria-label={t('dashboard.erase.confirmTitle')}
      style={{ display: 'flex', alignItems: 'center', gap: 'var(--space-2)', flexWrap: 'wrap', justifyContent: 'flex-end', maxWidth: '40rem' }}>
      <span style={{ fontSize: 'var(--font-size-sm)' }}>{t('dashboard.erase.confirm')}</span>
      <Button variant="danger" disabled={erase.isPending} onClick={() => erase.mutate()}>{t('dashboard.erase.confirmYes')}</Button>
      <Button variant="ghost" onClick={() => setConfirming(false)}>{t('dashboard.erase.cancel')}</Button>
    </div>
  )
}
