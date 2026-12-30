export type Policy = { policies: Record<string, string[]>; assignments: Record<string, string[]> }
export type Draft = {
  citations: string[]
  event: string
  sources: string[]
  policy: Policy
  guardrail: string
}
export type Trail = {
  id: string
  time: string
  role: string
  duty: string | null
  decision: string
  service: string
  action: string
  policy: string
  target: string
  record: {
    eventID: string
    eventTime: string
    eventCategory: string
    awsRegion: string
    sourceIPAddress: string
    userIdentity: { arn: string }
    requestParameters: Record<string, string>
    errorCode?: string
  }
}
export type Activity = Trail & { duty: string }
export type CaseFile = {
  seed: number
  desk: {
    reason: string
    approver: string
    requestedBy: string
    scope: string
    exit: string
    versions: { key: string; time: string; version: string; ref: string }[]
    receipts: { time: string; policy: string; note: string; target: string; ref: string }[]
  }
  id: string
  ticket: string
  title: string
  date: string
  reported: string
  team: string
  brief: string
  company: string
  severity: string
  release: string
  deadline: string
  messages: { time: string; by: string; ref: string; body: string }[]
  coaching: { title: string; text: string }[]
  trail: Trail[]
  changes: string[]
  handover: { id: string; window: string; start: string; end: string; note: string }
  bucket: string
  operations: Record<string, { label: string; action: string; key: string }>
  duties: Record<string, string[]>
  roles: Record<string, string>
  events: Activity[]
  original: Policy
  guardrails: { id: string; label: string }[]
}
export type Check = {
  s3?: { operation: string; key: string; response: string }
  role: string
  duty: string
  required: string
  observed: string
  passed: boolean
  events: string[]
  before: string[]
  after: string[]
  evidence: string
}
export type Report = {
  console?: { stack: string; region: string; checked: string; seconds?: number; transport?: string }
  analysis?: {
    ticket: string
    date: string
    summary: string
    cause: string
    exposure: string
    timeline: { time: string; id: string; eventID: string; actor: string; action: string; target: string }[]
    edits: { group: string; name: string; item: string; change: string }[]
    closed: { role: string; duty: string }[]
    followUp: string[]
  }
  score: number
  passed: boolean
  checks: Check[]
  categories: { name: string; points: number; max: number; hint: string }[]
  resolution?: { event: string; time: string; sources: string[] }
}
export type LiveCheck = {
  phase: 'checking' | 'deploying' | 'testing' | 'cleaning' | 'attention' | 'complete' | 'error'
  stack: string
  region: string
  updated: string
  message?: string
  cleanup?: { stack: string; deleted: string[] }
  result?: {
    passed: boolean
    met: number
    matched: number
    total: number
    checks: {
      role: string
      duty: string
      operation: string
      key: string
      before: string
      aws: string
      required: string
      local: string
      response: string
      passed: boolean
      match: boolean
    }[]
  }
}
export const running = (live: LiveCheck | null) =>
  !!live && ['checking', 'deploying', 'testing', 'cleaning'].includes(live.phase)

export type ConsoleAction = 'restore' | 'timer' | 'create' | 'grade' | 'delete'
export type Environment = {
  started?: string
  expires?: number | null
  stage?: string
  ended?: string
  cleanup?: { stack: string; deleted: string[]; buckets_emptied: boolean }
  phase: 'idle' | 'creating' | 'grading' | 'deleting' | 'attention' | 'ready' | 'deleted'
  stack?: string
  accountSuffix?: string
  message?: string
  region?: string
  checked?: string
  bucket?: string
  roles?: Record<string, string>
  policies?: Record<string, string>
}
export type Attempt = {
  previous?: Pick<Report, 'score' | 'checks'> | null
  console?: Environment
  live: LiveCheck | null
  attempt: number
  revision: number
  draft: Draft
  report: Report | null
  history: { revision: number; score: number; time: string }[]
}
export type Data = { case: CaseFile; state: Attempt; awsRegion: string | null }
export type View = { file: CaseFile; draft: Draft; edit: (d: Draft) => void; go: (page: number) => void }

export function toggle(items: string[], key: string) {
  return items.includes(key) ? items.filter((i) => i !== key) : [...items, key]
}

export let workspaceId = ''
export class WorkspaceConflict extends Error {}

// Only a route name crosses tabs. A receiving tab checks its local server
// before acting. The same channel instance never receives its own messages.
let channel: BroadcastChannel | undefined
export function gradeChannel() {
  if (!workspaceId || !window.BroadcastChannel) return
  try {
    return channel ??= new BroadcastChannel('bluedamlab/' + workspaceId)
  } catch {
    // Focus and page restoration still work if cross-tab messaging is blocked.
    return undefined
  }
}

export async function request<T>(path: string, body?: object): Promise<T> {
  const headers = new Headers({ 'Content-Type': 'application/json' })
  if (workspaceId) headers.set('X-Lab-Workspace', workspaceId)
  const res = await fetch(
    '/api/' + path,
    body ? { method: 'POST', headers, body: JSON.stringify(body) } : {},
  )
  const value = await res.json()
  if (res.status === 409) throw new WorkspaceConflict(value.error)
  if (!res.ok) throw new Error(value.error || 'The workspace could not be saved.')
  if (!body && !workspaceId) workspaceId = res.headers.get('X-Lab-Workspace') || ''
  if (body && workspaceId) {
    try {
      gradeChannel()?.postMessage(path === 'trail' || path === 'recovery' ? path : 'incident')
    } catch {
      // A notification failure must never turn a completed write into a retry.
    }
  }
  return value
}
