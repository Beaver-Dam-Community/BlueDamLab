// Local visit preferences are independent of the draft and grade in SQLite.
export type SearchState = {
  query: string
  service: string
  late: boolean
  denied: boolean
  id: string
  linked: string
  desk: string
}
export const cleanSearch: SearchState = {
  query: '',
  service: 'All',
  late: false,
  denied: false,
  id: '',
  linked: '',
  desk: 'Change ticket',
}
export type Support = 'Easy' | 'Medium' | 'Hard'
export type Visit = {
  page: number
  opened: boolean
  started: number
  finished: number
  support: Support
  hints: number
  note: string
  handoff: string
  reflection: string
  search: SearchState
  previous?: SearchState
  view: string
}
export const empty = (): Visit => ({
  page: 0,
  opened: false,
  started: Date.now(),
  finished: 0,
  support: 'Easy',
  hints: 0,
  note: '',
  handoff: '',
  reflection: '',
  search: cleanSearch,
  view: 'Overview',
})

function record(value: unknown): value is Record<string, unknown> {
  return value !== null && typeof value === 'object' && !Array.isArray(value)
}

const text = (value: unknown, fallback = '') => typeof value === 'string' ? value : fallback
const number = (value: unknown, fallback = 0) =>
  typeof value === 'number' && Number.isSafeInteger(value) && value >= 0 ? value : fallback

function search(value: unknown): SearchState {
  if (!record(value)) return cleanSearch
  const { service, desk } = value
  return {
    query: text(value.query),
    service: service === 'IAM' || service === 'S3' ? service : cleanSearch.service,
    late: value.late === true,
    denied: value.denied === true,
    id: text(value.id),
    linked: text(value.linked),
    desk: desk === 'Policy history' || desk === 'Object versions' ? desk : cleanSearch.desk,
  }
}

export function restoreVisit(raw: string): Visit {
  const saved: unknown = JSON.parse(raw)
  if (!record(saved)) throw new Error('Unreadable browser visit')
  const page = number(saved.page)
  return {
    page: page <= 4 ? page : 0,
    opened: saved.opened === true,
    started: number(saved.started, Date.now()),
    finished: number(saved.finished),
    support: saved.support === 'Medium' || saved.support === 'Hard' ? saved.support : 'Easy',
    hints: number(saved.hints),
    note: text(saved.note),
    handoff: text(saved.handoff),
    reflection: text(saved.reflection),
    search: search(saved.search),
    previous: record(saved.previous) ? search(saved.previous) : undefined,
    view: text(saved.view, 'Overview'),
  }
}
