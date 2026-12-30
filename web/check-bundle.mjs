// Build away from the running lab and compare every distributable asset.
import { mkdtemp, readFile, readdir, rm } from 'node:fs/promises'
import { tmpdir } from 'node:os'
import { join, relative } from 'node:path'
import { fileURLToPath } from 'node:url'
import { build } from 'vite'

const shipped = fileURLToPath(new URL('../incident/static/', import.meta.url))

async function files(root) {
  const entries = await readdir(root, { recursive: true, withFileTypes: true })
  const result = new Map()
  for (const entry of entries) {
    if (entry.isDirectory()) continue
    if (!entry.isFile()) throw new Error('Unexpected entry in the UI bundle: ' + entry.name)
    const path = join(entry.parentPath, entry.name)
    result.set(relative(root, path), await readFile(path))
  }
  return result
}

const staging = await mkdtemp(join(tmpdir(), 'bluedamlab-ui-'))
try {
  await build({ logLevel: 'warn', build: { outDir: staging, emptyOutDir: false } })
  const [expected, actual] = await Promise.all([files(staging), files(shipped)])
  const names = new Set([...expected.keys(), ...actual.keys()])
  const differences = []
  for (const name of [...names].sort()) {
    if (!expected.has(name)) differences.push('Unexpected: ' + name)
    else if (!actual.has(name)) differences.push('Missing: ' + name)
    else if (!expected.get(name).equals(actual.get(name))) differences.push('Changed: ' + name)
  }
  if (differences.length) {
    console.error(differences.join('\n'))
    console.error('The bundled UI differs from the web build. Run npm run build in web/ and review incident/static/.')
    process.exitCode = 1
  } else {
    console.log('Verified ' + names.size + ' bundled UI files.')
  }
} finally {
  await rm(staging, { recursive: true, force: true })
}
