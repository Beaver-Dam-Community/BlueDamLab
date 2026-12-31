// Build away from the running lab and compare every distributable asset.
import { mkdir, mkdtemp, rm } from 'node:fs/promises'
import { tmpdir } from 'node:os'
import { dirname, join } from 'node:path'
import { fileURLToPath } from 'node:url'
import { build } from 'vite'
import { files, install } from './bundle-files.mjs'

const shipped = fileURLToPath(new URL('../incident/static', import.meta.url))
const write = process.argv.includes('--write')
// Rename files on the same volume. A read-only bundle check still uses the OS temp folder.
if (write) await mkdir(dirname(shipped), { recursive: true })
const staging = await mkdtemp(join(write ? dirname(shipped) : tmpdir(), '.bluedamlab-ui-'))
try {
  await build({ logLevel: 'warn', build: { outDir: staging, emptyOutDir: false } })
  const expected = await files(staging)
  if (write) await install(staging, shipped, expected)
  const actual = await files(shipped)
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
