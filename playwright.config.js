import { defineConfig } from '@playwright/test';

export default defineConfig({
  testDir: './tests/browser',
  use: {
    baseURL: process.env.NUSAPULSE_URL || 'http://127.0.0.1:8000',
    channel: 'chrome',
    headless: true,
  },
  reporter: 'list',
});
