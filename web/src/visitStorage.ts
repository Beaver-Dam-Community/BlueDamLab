import { workspaceId, type GradeSnapshot } from './model'

// Demo visits belong to a single tab and server run, even when a port is reused.
// Access storage lazily so a blocked browser storage policy cannot prevent startup.
const session = document.documentElement.dataset.demo
export const isDemo = Boolean(session)
export const isKmsDraft = isDemo && document.documentElement.dataset.kmsDraft === 'true'
export const isWorksheet = isDemo && document.documentElement.dataset.worksheet === 'true'
export const reopened = session ? document.documentElement.dataset.reopened : undefined
export const fromBundle = isDemo && document.documentElement.dataset.bundle === 'true'
export const reopenedCases = reopened?.split(' ') ?? []
export const isBaseline = (scenario: string, state: GradeSnapshot) =>
  state.attempt === 1 && !!state.report && (isWorksheet
    ? state.revision === Number(document.documentElement.dataset.worksheetRevision)
    : reopenedCases.includes(scenario) && state.revision === 1)
export const scopedKey = (key: string) => (session ? 'demo/' + session + '/' + key : key)
// A reused port can serve a different practice folder with the same attempt
// number and shift. Only the dashboard receives its workspace separately.
export const workspaceKey = (key: string, workspace = workspaceId) =>
  session || !workspace ? scopedKey(key) : 'visit/' + workspace + '/' + key
export const visitStorage = () => (isDemo ? sessionStorage : localStorage)

// S3, KMS and TRAIL share four steps. A saved visit, including step zero, wins
// over the initial debrief when a learner returns to a reopened demo.
// The dashboard has a score but never receives the learner's submitted answers.
type Visit = GradeSnapshot | { attempt: number; score: number | null }

export function initialStep(key: string, scenario: string, state: Visit) {
  let saved: string | null = null
  try {
    saved = visitStorage().getItem(key)
  } catch { /* Browser storage is optional. */ }
  if (saved === null && 'report' in state && isBaseline(scenario, state)) return 3
  const graded = 'report' in state ? !!state.report : state.score !== null
  if (saved === null && isKmsDraft && scenario === 'kms-001' && state.attempt === 1 && !graded) return 2
  return ['1', '2', '3'].includes(saved ?? '') ? Number(saved) : 0
}
