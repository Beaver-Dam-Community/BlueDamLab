import { defineConfig } from '@playwright/test'
import { mkdtempSync } from 'node:fs'
import { tmpdir } from 'node:os'
import { join } from 'node:path'
const ws = mkdtempSync(join(tmpdir(), 'cdl-iam-'))
const baseURL = 'http://127.0.0.1:18772'
export default defineConfig({
  testDir: './tests',
  timeout: 45000,
  outputDir: '../dist/browser-tests',
  use: { baseURL, viewport: { width: 1440, height: 900 }, trace: 'retain-on-failure' },
  webServer: [
    {
      env: { CDL_CASE_SEED: '0' },
      command: 'python ../lab.py --workspace "' + join(ws, 'interruptions') + '" web --port 18776',
      url: 'http://127.0.0.1:18776',
      timeout: 30000,
    },
    {
      command: 'python ../lab.py demo --port 18775',
      url: 'http://127.0.0.1:18775',
      timeout: 30000,
    },
    {
      env: { CDL_CASE_SEED: '0' },
      command: 'python ../lab.py --workspace "' + join(ws, 'picker') + '" web --port 18774',
      url: 'http://127.0.0.1:18774',
      timeout: 30000,
    },
    {
      env: { CDL_CASE_SEED: '0' },
      command: 'python ../lab.py --workspace "' + ws + '" web --port 18772',
      url: baseURL,
      timeout: 30000,
    },
    {
      env: { CDL_CASE_SEED: '' },
      command: 'python ../lab.py --workspace "' + join(ws, 'rotations') + '" web --port 18773',
      url: 'http://127.0.0.1:18773',
      timeout: 30000,
    },
  ],
})
