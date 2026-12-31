// Keep the previous page usable until all of the new page's assets exist.
import { mkdir, readFile, readdir, rename, unlink } from 'node:fs/promises'
import { dirname, join, relative, sep } from 'node:path'

export async function files(root) {
  const entries = await readdir(root, { recursive: true, withFileTypes: true })
  const result = new Map()
  for (const entry of entries) {
    if (entry.isDirectory()) continue
    if (!entry.isFile()) throw new Error('Unexpected entry in the UI bundle: ' + entry.name)
    const path = join(entry.parentPath, entry.name)
    result.set(relative(root, path).split(sep).join('/'), await readFile(path))
  }
  return result
}

// Only retire generated names referenced by the previous page or its styles.
// Other files stay untouched and appear in the bundle comparison.
function generated(bundle) {
  const names = new Set()
  const html = bundle.get('index.html')?.toString() ?? ''
  for (const [, name] of html.matchAll(/(?:src|href)="\/(assets\/[\w.-]+-[\w-]{8}\.(?:js|css))"/g)) {
    names.add(name)
    if (!name.endsWith('.css')) continue
    const css = bundle.get(name)?.toString() ?? ''
    for (const [, font] of css.matchAll(/url\(["']?\/(assets\/[\w.-]+-[\w-]{8}\.woff2)/g)) {
      names.add(font)
    }
  }
  return names
}

export async function install(staging, shipped, expected) {
  const linked = generated(expected)
  if (!expected.get('index.html')?.length || ![...linked].some(name => name.endsWith('.js')) ||
      ![...linked].some(name => name.endsWith('.css')) || [...linked].some(name => !expected.get(name)?.length)) {
    throw new Error('The new UI is incomplete. Kept the previous bundle.')
  }
  await mkdir(shipped, { recursive: true })
  const previous = await files(shipped)
  const names = [...expected.keys()].filter(name => name !== 'index.html')
  for (const name of [...names, 'index.html']) {
    if (previous.get(name)?.equals(expected.get(name))) continue
    const destination = join(shipped, name)
    await mkdir(dirname(destination), { recursive: true })
    await rename(join(staging, name), destination)
  }
  for (const name of generated(previous)) {
    if (previous.has(name) && !expected.has(name)) await unlink(join(shipped, name))
  }
}
