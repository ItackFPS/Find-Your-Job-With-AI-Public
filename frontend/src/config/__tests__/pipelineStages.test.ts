import { describe, it, expect } from 'vitest'
import { PIPELINE_STAGES, findPipelineStage, stageLabel } from '../pipelineStages'
import type { RunStats } from '../../api/client'

function baseStats(overrides: Partial<RunStats> = {}): RunStats {
  return {
    collected: 0,
    validated: 0,
    deduplicated: 0,
    filtered: 0,
    scored: 0,
    semantically_matched: 0,
    personalized: 0,
    duration_seconds: 0,
    by_source: {},
    by_country: {},
    by_work_mode: {},
    errors: [],
    profile_hash: '',
    model_name: '',
    scoring_config_hash: '',
    current_stage: '',
    ...overrides,
  }
}

describe('PIPELINE_STAGES', () => {
  it('includes llm_eligibility between requirements_gate and score', () => {
    const keys = PIPELINE_STAGES.map(s => s.key)
    const rgIndex = keys.indexOf('requirements_gate')
    const eligIndex = keys.indexOf('llm_eligibility')
    const scoreIndex = keys.indexOf('score')
    expect(eligIndex).toBeGreaterThan(-1)
    expect(eligIndex).toBeGreaterThan(rgIndex)
    expect(eligIndex).toBeLessThan(scoreIndex)
  })

  it('has no duplicate stage keys', () => {
    const keys = PIPELINE_STAGES.map(s => s.key)
    expect(new Set(keys).size).toBe(keys.length)
  })

  it('matches the backend orchestrator stage order', () => {
    // Mirrors src/pipeline/orchestrator.py's stage sequence — see that
    // module's docstring. Update both places together if the order changes.
    expect(PIPELINE_STAGES.map(s => s.key)).toEqual([
      'collect', 'validate', 'deduplicate', 'filter', 'requirements_gate',
      'llm_eligibility', 'score', 'phase2', 'semantic', 'personalize',
    ])
  })

  it("llm_eligibility's input/done accessors read the matching RunStats fields when the stage ran", () => {
    const stage = findPipelineStage('llm_eligibility')!
    const stats = baseStats({ llm_eligibility_input: 120, llm_eligibility_passed: 97, llm_eligibility: { ran: true } })
    expect(stage.input(stats)).toBe(120)
    expect(stage.done(stats)).toBe(97)
  })

  it('a skipped eligibility stage shows nothing, not "N / N" (P-016, Phase B B7-C)', () => {
    const stage = findPipelineStage('llm_eligibility')!
    const skipped = baseStats({ llm_eligibility_input: 206, llm_eligibility_passed: 206, llm_eligibility: { ran: false } })
    expect(stage.input(skipped)).toBeUndefined()
    expect(stage.done(skipped)).toBeUndefined()
    // a run recorded before "ran" existed: it ran only with AI on
    const old = baseStats({ llm_eligibility_input: 206, llm_eligibility_passed: 206, use_ai: false })
    expect(stage.input(old)).toBeUndefined()
    expect(stage.input({ ...old, use_ai: true })).toBe(206)
  })

  it('validation receives the collected offers plus the carried ones (issue #345 F1a)', () => {
    // Issue #253 reports carried offers apart from `collected`, but they are validated too: a run
    // that collected 11,561 and carried 4,370 validated 15,931 out of 15,931, not "15,931 / 11,561".
    const stage = findPipelineStage('validate')!
    const run = baseStats({ collected: 11561, carried: 4370, validated: 15931 })
    expect(stage.input(run)).toBe(15931)
    expect(stage.done(run)).toBe(15931)
    // a run recorded before carried existed
    expect(stage.input(baseStats({ collected: 1240, validated: 1198 }))).toBe(1240)
  })

  it('scoring counts what the eligibility gates passed on, not the hard filter output', () => {
    const stage = findPipelineStage('score')!
    const run = baseStats({ hard_filter_passed: 259, requirements_gate_passed: 174, llm_eligibility_passed: 174, scored: 174 })
    expect(stage.input(run)).toBe(174)
    expect(stage.done(run)).toBe(174)
    // before the eligibility stage has reported, the requirements gate's survivors
    expect(stage.input(baseStats({ hard_filter_passed: 259, requirements_gate_passed: 170 }))).toBe(170)
  })

  it('every stage input/done accessor runs without throwing on minimal stats', () => {
    const stats = baseStats()
    for (const stage of PIPELINE_STAGES) {
      expect(() => stage.input(stats)).not.toThrow()
      expect(() => stage.done(stats)).not.toThrow()
    }
  })
})

describe('findPipelineStage', () => {
  it('returns the stage definition for a known key', () => {
    expect(findPipelineStage('filter')?.label).toBe('Filtre strict')
  })

  it('returns undefined for an unknown key', () => {
    expect(findPipelineStage('not_a_real_stage')).toBeUndefined()
  })
})

describe('stageLabel', () => {
  it('returns the activity-phrase label for a known stage', () => {
    expect(stageLabel('llm_eligibility')).toBe('Vérification de l’éligibilité (IA)')
    expect(stageLabel('requirements_gate')).toBe('Vérification des exigences')
  })

  it('returns a label for the preflight pseudo-stage even though it has no funnel row', () => {
    expect(findPipelineStage('preflight')).toBeUndefined()
    expect(stageLabel('preflight')).toBe('Préparation de l’exécution')
  })

  it('falls back to "Working" for an empty stage', () => {
    expect(stageLabel('')).toBe('En cours')
  })

  it('falls back to the raw key for an unrecognized stage', () => {
    expect(stageLabel('some_future_stage')).toBe('some_future_stage')
  })
})
