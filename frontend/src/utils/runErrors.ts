import type { TFunction } from 'i18next'
import type { PipelineRun } from '../api/client'

// A run left "running" by a process that died is closed as failed by the backend on the next start
// (src/storage/runs.py, recover_stale_runs) with this fixed English reason (issue #345 F4).
const INTERRUPTED_RUN_ERROR = 'Run interrupted:'

export function isInterruptedRun(run: Pick<PipelineRun, 'status' | 'error'>): boolean {
  return run.status === 'failed' && (run.error ?? '').startsWith(INTERRUPTED_RUN_ERROR)
}

export function runErrorText(run: Pick<PipelineRun, 'status' | 'error'>, t: TFunction): string | null {
  return isInterruptedRun(run) ? t('pipeline.interruptedError') : run.error
}
