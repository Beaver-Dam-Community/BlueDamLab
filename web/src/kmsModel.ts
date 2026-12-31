import { downloadJson } from './downloadJson'
import type { ScoreRecord } from './scoreHistory'

export type Grant = 'recovery' | 'bridge' | 'legacy' | 'writer'
export type Plan = Record<Grant, boolean> & { match: 'subset' | 'equals'; desk: boolean; kind: boolean }
export type Answers = Plan & { event: string; grant: Grant | '' }
type Labels = { Desk: string; Kind: string; Part?: string }
export type Outcome = 'Opened' | 'Sealed' | 'Denied' | 'Context mismatch'
export type Receipt = {
  id: string
  time: string
  actor: 'Restore' | 'Exporter' | 'Writer'
  operation: 'Encrypt' | 'Decrypt'
  context: Labels
  stored: Labels
  duty: 'full' | 'part' | 'neighbor' | 'manifest' | 'export' | 'write' | 'retry'
  label: string
  grants: Grant[]
  outcome: Outcome
}

export type Explanation = {
  paths: { grant: Grant; matched: boolean; detail: string }[]
  result: string
}

export type Grade = {
  checked: string
  score: number
  passed: boolean
  checks: { name: string; passed: boolean; points: number; max: number; detail: string }[]
  results: (Receipt & { expected: Outcome | null })[]
}
export type KeyShift = {
  seed: number
  batch?: number
  batchOffset?: number
  attempt: number
  revision: number
  desk: string
  alias: string
  starter: Plan
  draft: Answers
  grants: Record<Grant, string>
  caseFile: {
    request: string
    alias: string
    receipts: Pick<Receipt, 'id' | 'time' | 'actor' | 'operation' | 'context' | 'stored' | 'outcome'>[]
    originalGrants: { name: string; active: boolean; scope: string }[]
  }
  baseline: Receipt[]
  preview: Receipt[]
  citationNote: string
  explanations: Record<string, Explanation>
  effects: {
    setting: keyof Plan
    score: number
    misses: Pick<Receipt, 'id' | 'outcome' | 'grants'>[]
  }[]
  lastMisses: string[]
  needsReview?: boolean
  partialHistory?: boolean
  history: (ScoreRecord & { points: number[] })[]
  report: Grade | null
}
export type EditProps = { s: KeyShift; edit: (patch: Partial<Answers>) => void }

export const grantIds: Grant[] = ['recovery', 'bridge', 'legacy', 'writer']

export function grantScope(id: Grant, plan: Plan, desk: string) {
  if (id === 'writer') return 'Writer · Encrypt'
  if (id === 'legacy') return 'Exporter · Decrypt · Any context'
  if (id === 'bridge') return 'Restore · Decrypt · Any context'
  const labels = [plan.desk && 'Desk=' + desk, plan.kind && 'Kind=backup'].filter(Boolean)
  const match = plan.match === 'equals' ? 'Exactly' : 'Includes'
  return 'Restore · Decrypt · ' + (labels.length ? match + ' ' + labels.join(' and ') : 'Any context')
}

export function snapshot(s: KeyShift) {
  const { attempt, revision, seed, batch, draft, report } = s
  return { schema: 'bluedamlab.kms.v1', scenario: 'kms-001', mode: 'local', attempt, revision, seed, batch, draft, report }
}

export function grantDraft(seed: number, draft: object) {
  return { scenario: 'kms-001', seed, draft }
}

export function downloadPlan(s: KeyShift) {
  const filename = 'kms-001-draft-a' + s.attempt + '-r' + s.revision + '.json'
  downloadJson(grantDraft(s.seed, s.draft), filename)
  return filename
}
