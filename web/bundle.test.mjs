import assert from 'node:assert/strict'
import { mkdir, mkdtemp, readFile, rm, unlink, writeFile } from 'node:fs/promises'
import { tmpdir } from 'node:os'
import { join } from 'node:path'
import { test } from 'node:test'
import { files, install } from './bundle-files.mjs'

async function fixture(t) {
  const root = await mkdtemp(join(tmpdir(), 'bluedamlab-test-'))
  t.after(() => rm(root, { recursive: true, force: true, maxRetries: 3 }))
  const previous = join(root, 'static')
  const staging = join(root, 'stage')
  for (const [folder, hash] of [[previous, 'a1234567'], [staging, '-b1234_c']]) {
    await mkdir(join(folder, 'assets'), { recursive: true })
    const base = 'assets/index-' + hash
    await writeFile(join(folder, base + '.js'), 'console.log("sample")')
    await writeFile(join(folder, base + '.css'), 'body { color: #173; }')
    await writeFile(join(folder, 'index.html'),
      '<link href="/' + base + '.css"><script src="/' + base + '.js"></script>')
  }
  return { previous, staging }
}

test('publish the new bundle and retire only assets used by the old page', async t => {
  const { previous, staging } = await fixture(t)
  const keep = join(previous, 'assets/index-custom01.js')
  await writeFile(keep, 'user content')
  const expected = await files(staging)
  await install(staging, previous, expected)
  assert.equal(await readFile(keep, 'utf8'), 'user content')
  const installed = await files(previous)
  installed.delete('assets/index-custom01.js')
  assert.deepEqual(installed, expected)
})

test('an incomplete build leaves every previous file intact', async t => {
  const { previous, staging } = await fixture(t)
  const before = await files(previous)
  await unlink(join(staging, 'assets/index--b1234_c.css'))
  await assert.rejects(install(staging, previous, await files(staging)), /incomplete/)
  assert.deepEqual(await files(previous), before)
})

test('an interruption before replacing the page leaves the old lab usable', async t => {
  const { previous, staging } = await fixture(t)
  const before = await files(previous)
  const expected = await files(staging)
  await unlink(join(staging, 'index.html'))
  await assert.rejects(install(staging, previous, expected), { code: 'ENOENT' })
  for (const [name, bytes] of before) assert.deepEqual(await readFile(join(previous, name)), bytes)
})

test('a rebuild can recover a missing old asset', async t => {
  const { previous, staging } = await fixture(t)
  await unlink(join(previous, 'assets/index-a1234567.js'))
  const expected = await files(staging)
  await install(staging, previous, expected)
  assert.deepEqual(await files(previous), expected)
})
