import { useState } from 'react'
import { useMutation } from '@tanstack/react-query'
import { useTranslation } from 'react-i18next'
import { markAllSeen } from '../../api/client'
import { Button, useToast } from '../../components'

/** "Tout marquer comme vu", after a confirmation. `openedAt`: when the list was loaded; the server
 *  marks nothing stored after it, and refuses when a search finished since. */
export function MarkAllSeen({ count, openedAt, minTier, onListChanged }: {
  count: number
  openedAt: string
  minTier: string
  onListChanged: () => void
}) {
  const { t } = useTranslation()
  const toast = useToast()
  const [confirming, setConfirming] = useState(false)
  const { mutate, isPending } = useMutation({
    mutationFn: () => markAllSeen(openedAt, minTier),
    onSuccess: () => {
      setConfirming(false)   // some offers may stay new
      onListChanged()
    },
    onError: (err: unknown) => {
      setConfirming(false)
      const refused = (err as { response?: { status?: number } }).response?.status === 409
      toast.show({ message: t(refused ? 'jobs.markAll.newArrived' : 'jobs.markAll.failed'), tone: refused ? 'warning' : 'danger' })
      if (refused) onListChanged()
    },
  })
  if (!confirming) {
    return <Button variant="ghost" onClick={() => setConfirming(true)}>{t('jobs.markAll.action', { count })}</Button>
  }
  return (
    <div role="alertdialog" aria-label={t('jobs.markAll.title')} style={{ display: 'flex', alignItems: 'center', gap: 'var(--space-2)', flexWrap: 'wrap' }}>
      <span style={{ fontSize: 'var(--font-size-sm)' }}>{t('jobs.markAll.confirm', { count })}</span>
      <Button disabled={isPending} onClick={() => mutate()}>{t('jobs.markAll.confirmYes')}</Button>
      <Button variant="ghost" onClick={() => setConfirming(false)}>{t('jobs.markAll.cancel')}</Button>
    </div>
  )
}
