// Capture the documentation at the same checkpoints used by the browser tests.
import { spawnSync } from 'node:child_process'
import { mkdir, mkdtemp, readdir, stat } from 'node:fs/promises'
import { join } from 'node:path'
import { fileURLToPath } from 'node:url'

const dist = fileURLToPath(new URL('../dist/', import.meta.url))
await mkdir(dist, { recursive: true })
const directory = await mkdtemp(join(dist, 'BlueDamLab-guide-'))
const cli = fileURLToPath(import.meta.resolve('@playwright/test/cli'))
const result = spawnSync(process.execPath, [cli, 'test', '--grep', '@guide', '--workers=2', '--reporter=dot',
  '--timeout=90000'], {
  cwd: fileURLToPath(new URL('.', import.meta.url)),
  stdio: 'inherit',
  env: { ...process.env, CDL_SCREENSHOTS: '', BDL_GUIDE_DIR: directory },
})
if (result.error) throw result.error
if (result.status !== 0) {
  console.error('Guide capture failed. Ignore any partial files in ' + directory)
  process.exitCode = result.status ?? 1
} else {
  const expected = ['dashboard.png', 'iam-changes.png', 's3-debrief.png', 'trail-replay.png', 'kms-grants.png', 'worksheet.png',
    'BlueDamLab-questions.pdf', 'BlueDamLab-answers.pdf', 'BlueDamLab-demo-reports.zip']
  const names = await readdir(directory)
  for (const name of expected) {
    if (!names.includes(name) || !(await stat(join(directory, name))).size) {
      throw new Error('Missing guide file ' + name + '. Check the @guide tests.')
    }
  }
  const check = spawnSync('python', ['-E', '-S', '-B', '-m', 'tools.check_materials', directory], {
    cwd: fileURLToPath(new URL('../', import.meta.url)),
    stdio: 'inherit',
  })
  if (check.error) throw check.error
  if (check.status !== 0) throw new Error('Teaching files did not pass verification in ' + directory)
  console.log('Review six screenshots, two handouts and the worksheet ZIP in ' + directory)
}
