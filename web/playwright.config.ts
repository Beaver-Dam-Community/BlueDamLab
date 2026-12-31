import { defineConfig } from '@playwright/test'
import { existsSync, mkdtempSync, realpathSync, rmSync, statSync } from 'node:fs'
import { tmpdir } from 'node:os'
import { dirname, join } from 'node:path'

// Playwright may stop the Python demo servers before their cleanup runs.
// Contain both demo and practice databases in a directory this process owns.
const root = realpathSync(tmpdir())
const ws = mkdtempSync(join(root, 'bdl-browser-'))
const created = statSync(ws, { bigint: true })
const temp = { TMPDIR: ws, TEMP: ws, TMP: ws }
process.once('exit', () => {
  if (!existsSync(ws)) return
  const current = statSync(ws, { bigint: true })
  if (dirname(ws) !== root || realpathSync(ws) !== ws || current.dev !== created.dev || current.ino !== created.ino) {
    throw new Error('The browser test folder changed. Leaving it untouched.')
  }
  rmSync(ws, { recursive: true, maxRetries: 4, retryDelay: 100 })
})

const baseURL = 'http://127.0.0.1:18772'
export default defineConfig({
  testDir: './tests',
  timeout: 45000,
  outputDir: '../dist/browser-tests',
  use: { baseURL, viewport: { width: 1440, height: 900 }, trace: 'retain-on-failure' },
  webServer: [
    {
      env: temp,
      command: 'python ../lab.py demo --port 18777',
      url: 'http://127.0.0.1:18777',
      timeout: 30000,
    },
    {
      env: { ...temp, CDL_CASE_SEED: '0' },
      command: 'python ../lab.py --workspace "' + join(ws, 'interruptions') + '" web --port 18776',
      url: 'http://127.0.0.1:18776',
      timeout: 30000,
    },
    {
      env: temp,
      command: 'python ../lab.py demo --port 18775',
      url: 'http://127.0.0.1:18775',
      timeout: 30000,
    },
    {
      env: { ...temp, CDL_CASE_SEED: '0' },
      command: 'python ../lab.py --workspace "' + join(ws, 'picker') + '" web --port 18774',
      url: 'http://127.0.0.1:18774',
      timeout: 30000,
    },
    {
      env: { ...temp, CDL_CASE_SEED: '0' },
      command: 'python ../lab.py --workspace "' + ws + '" web --port 18772',
      url: baseURL,
      timeout: 30000,
    },
    {
      env: { ...temp, CDL_CASE_SEED: '' },
      command: 'python ../lab.py --workspace "' + join(ws, 'rotations') + '" web --port 18773',
      url: 'http://127.0.0.1:18773',
      timeout: 30000,
    },
  ],
})
