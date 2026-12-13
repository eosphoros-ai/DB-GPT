import { defineConfig } from '@playwright/test';
import { tmpdir } from 'node:os';
import { join } from 'node:path';

export default defineConfig({
  testDir: './tests/semantic-e2e',
  outputDir: join(tmpdir(), 'dbgpt-semantic-e2e-results'),
  workers: 1,
  timeout: 60_000,
  expect: { timeout: 10_000 },
  use: {
    baseURL: process.env.SEMANTIC_E2E_BASE_URL || 'http://localhost:3000',
    channel: 'chrome',
    actionTimeout: 10_000,
    trace: 'retain-on-failure',
    screenshot: 'only-on-failure',
  },
});
