// Demo visits belong to a single tab and server run, even when a port is reused.
// Access storage lazily so a blocked browser storage policy cannot prevent startup.
const session = document.documentElement.dataset.demo
export const isDemo = Boolean(session)
export const scopedKey = (key: string) => (session ? 'demo/' + session + '/' + key : key)
export const visitStorage = () => (isDemo ? sessionStorage : localStorage)
