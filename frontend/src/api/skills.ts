import { api } from './http'

// ---- Career Skill Graph (read-only; src/skillgraph/graph.py) ----
export interface SkillNode { skill: string; demand: number; relevant_demand: number; relevant_share: number; owned: boolean }
export interface SkillEdge { source: string; target: string; weight: number }
export interface SkillGap {
  skill: string; relevant_demand: number; demand: number; relevant_share: number
  adjacent_owned: { skill: string; jobs: number }[]; example_titles: string[]; why: string
}
export interface SkillGraph {
  window_days: number; relevant_score?: number; relevant_definition: string; n_jobs: number; n_relevant: number
  nodes: SkillNode[]; edges: SkillEdge[]; gaps: SkillGap[]; owned: string[]; limitations: string[]
}
export const getSkillGraph = (days = 90) =>
  api.get<SkillGraph>('/skills/graph', { params: { days } }).then(r => r.data)
