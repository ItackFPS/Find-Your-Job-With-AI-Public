import { useQuery } from '@tanstack/react-query'
import { useTranslation } from 'react-i18next'
import { getJobStats, getSkillGraph, type RejectionFacet, type SkillGap, type SkillNode } from '../api/client'
import { Card, Chip, EmptyState, LoadingState } from '../components'
import { rejectionReasonLabel } from '../utils'

// One window, no picker (issue #345 F2): the page answers "what do relevant offers ask for lately".
const WINDOW_DAYS = 90
const TOP_SKILLS = 10
const TOP_GAPS = 5

function Bar({ share, color }: { share: number; color: string }) {
  return (
    <div style={{ background: 'var(--color-bg)', borderRadius: 'var(--radius-sm)', height: '6px', overflow: 'hidden' }}>
      <div style={{ width: `${Math.round(Math.min(1, share) * 100)}%`, height: '100%', background: color }} />
    </div>
  )
}

// Presentational: one development opportunity with the evidence behind it. The sentence is built
// here from the numbers, in the user's language; the server's English ``why`` is not shown.
export function GapCard({ gap, total }: { gap: SkillGap; total: number }) {
  const { t } = useTranslation()
  return (
    <Card compact style={{ marginBottom: 'var(--space-2)' }}>
      <div style={{ display: 'flex', justifyContent: 'space-between', gap: '1rem' }}>
        <strong>{gap.skill}</strong>
        <span style={{ fontSize: '0.8rem', color: 'var(--color-muted)' }}>{t('skills.shareOfRelevant', { percent: Math.round(gap.relevant_share * 100) })}</span>
      </div>
      <div style={{ margin: '0.35rem 0' }}><Bar share={gap.relevant_share} color="var(--color-warning)" /></div>
      <div style={{ fontSize: '0.85rem' }}>
        {t('skills.gapWhy', { count: gap.relevant_demand, total, percent: Math.round(gap.relevant_share * 100) })}
        {gap.adjacent_owned.length > 0 && t('skills.gapAlongside', { skills: gap.adjacent_owned.map(a => a.skill).join(', ') })}
      </div>
      {gap.example_titles.length > 0 && (
        <div style={{ fontSize: '0.78rem', color: 'var(--color-muted)', marginTop: '0.3rem' }}>
          {t('skills.examples', { titles: gap.example_titles.join(' · ') })}
        </div>
      )}
    </Card>
  )
}

// Presentational: the skills relevant offers ask for most (the server ranks them), each marked
// as one the profile has or one to acquire. Owned skills no relevant offer asks for are left out.
export function TopSkills({ nodes }: { nodes: SkillNode[] }) {
  const { t } = useTranslation()
  const top = nodes.filter(n => n.relevant_demand > 0).slice(0, TOP_SKILLS)
  if (top.length === 0) return <EmptyState message={t('skills.topEmpty')} />
  return (
    <ul style={{ listStyle: 'none', margin: 0, padding: 0 }}>
      {top.map(n => (
        <li key={n.skill} style={{ marginBottom: '0.55rem' }}>
          <div style={{ display: 'flex', justifyContent: 'space-between', gap: '0.5rem', fontSize: 'var(--font-size-sm)', marginBottom: '0.2rem' }}>
            <span>{n.skill} {n.owned
              ? <Chip tone="success">{t('skills.have')}</Chip>
              : <Chip tone="warning">{t('skills.toAcquire')}</Chip>}</span>
            <span style={{ color: 'var(--color-muted)' }}>{t('skills.shareOfRelevant', { percent: Math.round(n.relevant_share * 100) })}</span>
          </div>
          <Bar share={n.relevant_share} color={n.owned ? 'var(--color-success)' : 'var(--color-warning)'} />
        </li>
      ))}
    </ul>
  )
}

// Presentational: why the latest search set offers aside, in French. Rows sharing a label (the
// same code from two stages, or several unknown codes) are added up. The local-AI stage stores a
// free-form detail, so its rows are labelled by stage.
export function RejectionReasons({ rejections }: { rejections: RejectionFacet[] }) {
  const { t } = useTranslation()
  const counts = new Map<string, number>()
  for (const r of rejections) {
    const label = r.stage === 'llm_eligibility' ? t('rejectionReasons.llm_eligibility') : rejectionReasonLabel(r.detail)
    counts.set(label, (counts.get(label) ?? 0) + r.count)
  }
  const rows = [...counts].sort((a, b) => b[1] - a[1])
  const total = rows.reduce((sum, [, count]) => sum + count, 0)
  if (rows.length === 0) return <EmptyState message={t('skills.rejections.empty')} />
  return (
    <ul style={{ listStyle: 'none', margin: 0, padding: 0 }}>
      {rows.map(([label, count]) => (
        <li key={label} style={{ marginBottom: '0.55rem' }}>
          <div style={{ display: 'flex', justifyContent: 'space-between', gap: '0.5rem', fontSize: 'var(--font-size-sm)', marginBottom: '0.2rem' }}>
            <span>{label}</span>
            <span style={{ color: 'var(--color-muted)' }}>{t('skills.rejections.count', { count, percent: Math.round((count / total) * 100) })}</span>
          </div>
          <Bar share={count / total} color="var(--color-error)" />
        </li>
      ))}
    </ul>
  )
}

function RejectionsCard() {
  const { t } = useTranslation()
  const { data, isLoading, isError } = useQuery({ queryKey: ['job-stats'], queryFn: getJobStats, staleTime: 30_000 })
  return (
    <Card title={t('skills.rejections.title')} subtitle={t('skills.rejections.subtitle')} style={{ marginBottom: 'var(--space-4)' }}>
      {isLoading && <LoadingState />}
      {isError && <EmptyState message={t('skills.rejections.unavailable')} />}
      {data && <RejectionReasons rejections={data.rejections} />}
    </Card>
  )
}

export default function Skills() {
  const { t } = useTranslation()
  const { data, isLoading, isError } = useQuery({ queryKey: ['skill-graph', WINDOW_DAYS], queryFn: () => getSkillGraph(WINDOW_DAYS) })
  return (
    <div>
      <h1 style={{ marginBottom: '0.3rem' }}>{t('skills.title')}</h1>
      <p style={{ color: 'var(--color-muted)', marginTop: 0, fontSize: '0.9rem' }}>
        {t('skills.intro')}
      </p>
      {data && <p style={{ fontSize: '0.8rem', color: 'var(--color-muted)' }}>
        {t('skills.relevantOf', { relevant: data.n_relevant, total: data.n_jobs })}</p>}
      {isLoading && <LoadingState />}
      {isError && <EmptyState message={t('skills.unavailable')} />}
      {data && data.nodes.length === 0 && <EmptyState message={t('skills.empty')} />}
      {data && data.nodes.length > 0 && (
        <>
          <Card title={t('skills.top')} subtitle={t('skills.relevantDefinition', { score: data.relevant_score ?? 0.65 })} style={{ marginBottom: 'var(--space-4)' }}>
            <TopSkills nodes={data.nodes} />
          </Card>
          <Card title={t('skills.opportunities')} style={{ marginBottom: 'var(--space-4)' }}>
            {data.gaps.length === 0
              ? <EmptyState message={t('skills.noGaps')} />
              : data.gaps.slice(0, TOP_GAPS).map(g => <GapCard key={g.skill} gap={g} total={data.n_relevant} />)}
          </Card>
        </>
      )}
      <RejectionsCard />
      <Card title={t('skills.limits')}>
        <ul style={{ margin: 0, paddingLeft: '1.1rem', fontSize: '0.85rem', color: 'var(--color-muted)' }}>
          {(['tags', 'profile', 'kept'] as const).map(k => <li key={k}>{t(`skills.limitation.${k}`)}</li>)}
        </ul>
      </Card>
    </div>
  )
}
