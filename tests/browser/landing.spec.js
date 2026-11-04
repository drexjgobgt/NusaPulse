import { test, expect } from '@playwright/test';

test('landing page is reachable, honest and links to the console', async ({ page }) => {
  const errors = [];
  page.on('pageerror', error => errors.push(error.message));
  await page.goto('/');
  await expect(page.getByRole('heading', { level: 1 })).toContainText('Harga naik.');
  // Real warehouse numbers, not invented ones.
  await expect(page.getByText('Lonjakan terakhir')).toBeVisible();
  await expect(page.locator('.fragment-sub')).toContainText('Data s.d.');
  await expect(page.getByText(/bukan contoh/)).toBeVisible();

  // Each anomaly row carries its own date: the newest event is often older than the snapshot.
  const rows = page.locator('.fragment-rows li');
  const before = await rows.count();
  expect(before).toBeGreaterThan(0);
  await expect(rows.first().locator('.fragment-region')).toContainText(/\d{2} \w{3} \d{4}/);
  for (const text of await rows.locator('.tag').allTextContents()) {
    expect(Number(text.replace('% / 7 hari', '').replace('+', ''))).toBeGreaterThanOrEqual(15);
  }
  // The old "Semua" filter showed the same anomaly rows twice; it is gone.
  await expect(page.getByRole('button', { name: 'Naik 15%' })).toHaveCount(0);

  // The skip link is the first focusable element on a fresh load.
  await page.reload();
  await expect(page.getByRole('heading', { level: 1 })).toBeVisible();
  await page.keyboard.press('Tab');
  await expect(page.getByRole('link', { name: 'Lewati ke konten' })).toBeFocused();

  // Every nav target exists on the page.
  for (const name of ['Harga', 'Sumber', 'Batasan']) {
    await expect(page.locator(`#${name.toLowerCase()}`)).toHaveCount(1);
  }

  await page.getByRole('link', { name: 'Buka konsol' }).first().click();
  await expect(page).toHaveURL(/\/app$/);
  await expect(page.getByRole('heading', { name: 'Ringkasan', level: 1 })).toBeVisible();
  expect(errors).toEqual([]);
});

test('landing page holds at phone width', async ({ page }) => {
  await page.setViewportSize({ width: 375, height: 812 });
  await page.goto('/');
  await expect(page.getByRole('heading', { level: 1 })).toBeVisible();
  const overflow = await page.evaluate(() => document.documentElement.scrollWidth > innerWidth + 1);
  expect(overflow).toBe(false);
  // Photographs load with real dimensions so nothing shifts late.
  const sized = await page.evaluate(() => [...document.images].every(img => img.getAttribute('width') && img.getAttribute('height')));
  expect(sized).toBe(true);
});
