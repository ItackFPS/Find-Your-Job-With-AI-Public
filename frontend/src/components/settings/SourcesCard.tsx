import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { useTranslation } from 'react-i18next'
import {
  getCollectionStatus, getSourcesOverview, reactivateCollector, resetSourceBreaker, setSourceChoice,
  type CollectionCollector, type SourceOverview,
} from '../../api/client'
import { COLLECTION_STATUS_QUERY_KEY } from '../../hooks/useCollectionFrozen'
import { formatDateTime } from '../../utils/formatDate'
import { Button } from '../Button'
import { Card } from '../Card'
import { Chip } from '../Chip'
import { ErrorState } from '../ErrorState'
import { LoadingState } from '../LoadingState'
import { SourceStatus } from '../SourceStatus'
import { Switch } from '../Switch'
import { useToast } from '../toastContext'
import { SCHEDULER_QUERY_KEY, SOURCES_QUERY_KEY } from './queryKeys'

/** The collection freeze state of one source (owner decision D7, #320): a validated, paused
 *  collector offers "turn back on"; one not validated says why it cannot be. */
function FreezeState({ collector, onReactivate, busy }: {
  collector: CollectionCollector
  onReactivate: () => void
  busy: boolean
}) {
  const { t } = useTranslation()
  if (collector.allowed) {
    return collector.reactivated_at ? (
      <div style={{ fontSize: 'var(--font-size-xs)', color: 'var(--color-muted)' }}>
        {t('settings.sources.freeze.reactivatedOn', { when: formatDateTime(collector.reactivated_at) })}
      </div>
    ) : null
  }
  return (
    <div role="status" style={{ display: 'flex', alignItems: 'center', gap: 'var(--space-3)', flexWrap: 'wrap', fontSize: 'var(--font-size-sm)', color: 'var(--color-warning)' }}>
      {collector.validated ? (
        <>
          {t('settings.sources.freeze.pausedValidated')}
          <Button variant="secondary" disabled={busy} onClick={onReactivate}>{t('settings.sources.freeze.reactivate')}</Button>
        </>
      ) : t('settings.sources.freeze.pausedNotValidated')}
    </div>
  )
}

function SourceRow({ source, collector, onChoice, onReset, onReactivate, busy }: {
  source: SourceOverview
  collector: CollectionCollector | undefined
  onChoice: (enabled: boolean) => void
  onReset: () => void
  onReactivate: () => void
  busy: boolean
}) {
  const { t } = useTranslation()
  const name = t(`settings.sources.names.${source.name}`, { defaultValue: source.name })
  const last = source.last_run
  // While the breaker pauses the source, its line below says so: the last run's reason would
  // repeat it (#274, owner), so only the badge and counts stay.
  const breakerPaused = Boolean(source.breaker?.paused)
  // A configured source whose collector the freeze does not allow is paused, not collected (#324).
  const label = !source.collected
    ? 'settings.sources.notCollected'
    : collector && !collector.allowed ? 'settings.sources.pausedLabel' : 'settings.sources.collected'
  return (
    <li aria-label={name} style={{ borderTop: '1px solid var(--color-border)', paddingTop: 'var(--space-3)', display: 'flex', flexDirection: 'column', gap: 'var(--space-2)' }}>
      <div style={{ display: 'flex', alignItems: 'center', gap: 'var(--space-2)', flexWrap: 'wrap' }}>
        <span style={{ fontWeight: 'var(--font-weight-semibold)' }}>{name}</span>
        {source.access_class && <Chip>{t(`settings.sources.access.${source.access_class}`)}</Chip>}
        <span style={{ fontSize: 'var(--font-size-sm)', color: 'var(--color-muted)' }}>
          {t(label)}
        </span>
      </div>
      {collector && <FreezeState collector={collector} onReactivate={onReactivate} busy={busy} />}
      {source.choice && (
        <div>
          <Switch
            checked={source.choice.enabled}
            disabled={busy || !source.available}
            onChange={onChoice}
            label={t('settings.sources.choose', { name })}
            description={t(`settings.sources.risk.${source.name}`, { defaultValue: t('settings.sources.risk.default') })}
          />
          <div style={{ fontSize: 'var(--font-size-xs)', color: 'var(--color-muted)', marginTop: 'var(--space-1)' }}>
            {source.choice.chosen_at
              ? t(source.choice.enabled ? 'settings.sources.chosenOn' : 'settings.sources.declinedOn', { when: formatDateTime(source.choice.chosen_at) })
              : t('settings.sources.neverChosen')}
            {!source.available && ` · ${t('settings.sources.unavailable')}`}
          </div>
        </div>
      )}
      <div style={{ display: 'flex', alignItems: 'flex-start', gap: 'var(--space-3)', flexWrap: 'wrap', fontSize: 'var(--font-size-sm)' }}>
        <span style={{ color: 'var(--color-muted)' }}>{t('settings.sources.lastSearch')}</span>
        {last ? (
          <>
            {breakerPaused
              ? <SourceStatus status={last.status} reason={null} reasonKey={null} />
              : <SourceStatus status={last.status} reason={last.reason} reasonKey={last.reason_key}
                  pausedUntil={last.paused_until} consecutiveFailures={last.consecutive_failures} lastError={last.last_failure_reason} />}
            {last.collected != null && (
              <span>{t('settings.sources.counts', { collected: last.collected, accepted: last.accepted ?? 0 })}</span>
            )}
          </>
        ) : (
          <span style={{ color: 'var(--color-muted)' }}>{t('settings.sources.noResult')}</span>
        )}
      </div>
      {source.breaker?.paused && (
        <div role="status" style={{ display: 'flex', alignItems: 'center', gap: 'var(--space-3)', flexWrap: 'wrap', color: 'var(--color-warning)', fontSize: 'var(--font-size-sm)' }}>
          {source.breaker.paused_until
            ? t('settings.sources.pausedUntil', { when: formatDateTime(source.breaker.paused_until), count: source.breaker.consecutive_failures })
            : t('settings.sources.paused')}
          <Button variant="ghost" disabled={busy} onClick={onReset}>{t('settings.sources.retryNow')}</Button>
          {source.breaker.last_failure_reason && (
            <div style={{ flexBasis: '100%', fontSize: 'var(--font-size-xs)', color: 'var(--color-muted)' }}>
              {t('settings.sources.lastError', { error: source.breaker.last_failure_reason })}
            </div>
          )}
        </div>
      )}
    </li>
  )
}

/**
 * Every source: its kind, whether it is collected, its latest result, a paused source's
 * reset, and the choice for an unofficial one (consent recorded with its date, F6.5).
 * Standalone, so the first-run wizard (P3) can reuse it.
 */
export function SourcesCard() {
  const { t } = useTranslation()
  const toast = useToast()
  const queryClient = useQueryClient()
  const { data, isLoading, isError, refetch } = useQuery({ queryKey: SOURCES_QUERY_KEY, queryFn: getSourcesOverview })
  // Same key as useCollectionFrozen, so the freeze notice elsewhere updates after a reactivation.
  const collection = useQuery({ queryKey: COLLECTION_STATUS_QUERY_KEY, queryFn: getCollectionStatus, retry: false })
  const collectorByType = new Map((collection.data?.collectors ?? []).map(c => [c.type, c]))
  const refresh = () => {
    void queryClient.invalidateQueries({ queryKey: SOURCES_QUERY_KEY })
    void queryClient.invalidateQueries({ queryKey: SCHEDULER_QUERY_KEY })
    void queryClient.invalidateQueries({ queryKey: COLLECTION_STATUS_QUERY_KEY })
  }
  const choose = useMutation({
    mutationFn: ({ name, enabled }: { name: string; enabled: boolean }) => setSourceChoice(name, enabled),
    onSuccess: refresh,
    onError: () => toast.show({ message: t('settings.sources.choiceFailed'), tone: 'danger' }),
  })
  const reset = useMutation({
    mutationFn: (name: string) => resetSourceBreaker(name),
    onSuccess: () => { toast.show({ message: t('settings.sources.resetDone'), tone: 'success' }); refresh() },
    onError: () => toast.show({ message: t('settings.sources.resetFailed'), tone: 'danger' }),
  })
  const reactivate = useMutation({
    mutationFn: ({ type }: { type: string; source: SourceOverview }) => reactivateCollector(type),
    onSuccess: (_data, { source }) => {
      // An unofficial source is collected only while its own switch is on too (#320 review):
      // promise collection only when it is, otherwise point at that switch.
      const name = t(`settings.sources.names.${source.name}`, { defaultValue: source.name })
      const message = source.collected
        ? t('settings.sources.freeze.reactivateDone')
        : source.choice && source.available
          ? t('settings.sources.freeze.reactivateDoneChoiceOff', { choose: t('settings.sources.choose', { name }) })
          : t('settings.sources.freeze.reactivateDoneNotCollected')
      toast.show({ message, tone: 'success' })
      refresh()
    },
    onError: () => toast.show({ message: t('settings.sources.freeze.reactivateFailed'), tone: 'danger' }),
  })

  const groups: [string, SourceOverview[]][] = data
    ? [
        ['official', data.sources.filter(s => s.access_class !== 'unofficial')],
        ['unofficial', data.sources.filter(s => s.access_class === 'unofficial')],
      ]
    : []

  return (
    <Card title={t('settings.sources.title')} subtitle={t('settings.sources.subtitle')}>
      {isLoading && <LoadingState />}
      {isError && <ErrorState message={t('settings.loadFailed')} onRetry={() => void refetch()} />}
      {groups.map(([group, rows]) => rows.length > 0 && (
        <section key={group} aria-label={t(`settings.sources.groups.${group}`)} style={{ marginBottom: 'var(--space-4)' }}>
          <h3 style={{ fontSize: 'var(--font-size-md)', margin: '0 0 var(--space-1)' }}>{t(`settings.sources.groups.${group}`)}</h3>
          <p style={{ margin: '0 0 var(--space-2)', fontSize: 'var(--font-size-sm)', color: 'var(--color-muted)' }}>
            {t(`settings.sources.groupHelp.${group}`)}
          </p>
          <ul style={{ listStyle: 'none', margin: 0, padding: 0, display: 'flex', flexDirection: 'column', gap: 'var(--space-3)' }}>
            {rows.map(s => (
              <SourceRow
                key={s.name}
                source={s}
                collector={s.type ? collectorByType.get(s.type) : undefined}
                busy={choose.isPending || reset.isPending || reactivate.isPending}
                onChoice={enabled => choose.mutate({ name: s.name, enabled })}
                onReset={() => reset.mutate(s.name)}
                onReactivate={() => { if (s.type) reactivate.mutate({ type: s.type, source: s }) }}
              />
            ))}
          </ul>
        </section>
      ))}
    </Card>
  )
}
