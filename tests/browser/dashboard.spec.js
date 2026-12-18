import { test, expect } from '@playwright/test';

for (const width of [375, 768, 1024, 1440]) {
  test(`navigation, filters and responsive layout at ${width}px`, async ({ page }) => {
    await page.setViewportSize({ width, height: 900 });
    const errors = [];
    page.on('pageerror', error => errors.push(error.message));
    await page.goto('/app');
    await expect(page.getByRole('heading', { name: 'Observasi harga', exact: true })).toBeVisible();
    // The product mark is in the sidebar (visible on desktop) and in the top bar on a phone.
    const brand = page.getByRole('link', { name: 'NusaPulse, kembali ke beranda' });
    if (width > 950) await expect(brand.locator('svg')).toBeVisible();
    await expect(page.locator('.workspace-avatar svg')).toBeVisible();
    const nav = page.getByRole('navigation');
    const open = async () => { if (width <= 950) await page.getByRole('button', { name: 'Buka navigasi' }).click(); };
    if (width <= 950) {
      await open();
      await expect(nav.getByRole('link', { name: 'Ringkasan' })).toBeVisible();
      await page.keyboard.press('Escape');
      await expect(page.getByRole('button', { name: 'Buka navigasi' })).toBeFocused();
      await open();
      await nav.getByRole('link', { name: 'Harga pangan' }).click();
      await open();
      await nav.getByRole('link', { name: 'Ringkasan' }).click();
    }
    await page.getByLabel('Cari wilayah atau komoditas').fill('wilayah-tidak-ada');
    await expect(page.getByRole('heading', { name: 'Tidak ada anomali dalam pilihan ini' })).toBeVisible();
    await page.getByLabel('Cari wilayah atau komoditas').fill('');
    const next = page.getByRole('button', { name: 'Berikutnya' });
    if (await next.isEnabled()) {
      await next.click();
      await expect(page.getByText(/halaman 2 \//)).toBeVisible();
      await page.getByRole('button', { name: 'Sebelumnya' }).click();
    }
    await page.getByLabel('Rentang grafik').selectOption('7');
    await page.getByRole('heading', { name: 'Ringkasan', level: 1 }).click();
    await page.mouse.move(0, 0);
    await expect(page.locator('.recharts-bar-rectangle').first()).toBeVisible();
    await page.waitForFunction(() => !document.getAnimations().some(a => a.playState === 'running'));
    await page.screenshot({ path: `artifacts/overview-${width}.png`, fullPage: true });
    for (const name of ['Harga pangan', 'Cuaca & korelasi', 'Analisis anomali', 'Sumber data', 'Tanya data']) {
      await open();
      await nav.getByRole('link', { name, exact: true }).click();
      await expect(page.getByRole('heading', { name, exact: true, level: 1 })).toBeVisible();
      const overflow = await page.evaluate(() => document.documentElement.scrollWidth > innerWidth);
      expect(overflow, `page overflow in ${name}`).toBe(false);
    }
    await page.getByRole('button', { name: 'Jalankan pertanyaan' }).click();
    await expect(page.getByRole('alert')).toContainText('minimal 3 karakter');
    await page.route('**/api/ask', route => route.fulfill({ json: { sql: 'SELECT 1 AS hasil', columns: ['hasil'], rows: [{ hasil: 1 }] } }));
    await page.getByLabel('Apa yang ingin kamu ketahui?').fill('Jumlah wilayah?');
    await page.getByRole('button', { name: 'Jalankan pertanyaan' }).click();
    await expect(page.getByRole('heading', { name: 'Hasil query' })).toBeVisible();
    await page.getByText('Lihat SQL yang dijalankan').click();
    await expect(page.locator('pre')).toContainText('SELECT 1');
    expect(errors).toEqual([]);
    await page.screenshot({ path: `artifacts/react-${width}.png`, fullPage: true });
  });
}

test('latest prices, data health and anomaly detail', async ({ page }) => {
  await page.goto('/app#prices');
  await expect(page.getByRole('heading', { name: 'Semua harga terbaru' })).toBeVisible();
  await page.getByLabel('Cari komoditas atau wilayah').fill('Cabai');
  await expect(page.getByLabel('Tabel semua harga terbaru').locator('tbody tr').first()).toContainText('Cabai');
  await page.getByLabel('Cari komoditas atau wilayah').fill('tidak-ada-barang');
  await expect(page.getByRole('heading', { name: 'Tidak ada harga yang cocok' })).toBeVisible();

  await page.goto('/app#sources');
  await expect(page.getByRole('heading', { name: 'Kesehatan data' })).toBeVisible();
  await expect(page.getByRole('region', { name: 'Percobaan pengambilan data terakhir' })).toContainText('PIHPS');

  await page.goto('/app#overview');
  await page.getByRole('button', { name: /^Detail / }).first().click();
  const dialog = page.getByRole('dialog');
  await expect(dialog).toBeVisible();
  await expect(dialog).toContainText('Harga tercatat');
  await expect(dialog).toContainText('Mengapa ditandai');
  await page.keyboard.press('Escape');
  await expect(dialog).toBeHidden();
});

test('snapshot is downloaded only when its version changes', async ({ page }) => {
  let dashboards = 0;
  let versions = 0;
  page.on('request', req => {
    if (req.url().includes('/api/dashboard')) dashboards++;
    if (req.url().includes('/api/version')) versions++;
  });
  await page.goto('/app#overview');
  await expect(page.getByRole('heading', { name: 'Observasi harga', exact: true })).toBeVisible();
  await page.waitForTimeout(2000);
  const firstDashboards = dashboards;
  const firstVersions = versions;
  expect(firstDashboards).toBe(1);
  expect(firstVersions).toBeGreaterThanOrEqual(1);
  await page.waitForTimeout(16000);
  // Another poll happened, but the snapshot was served from memory.
  expect(versions).toBeGreaterThan(firstVersions);
  expect(dashboards).toBe(firstDashboards);
});

test('filters survive navigation and are stored in the URL', async ({ page }) => {
  await page.goto('/app#prices');
  await page.locator('.filters select').first().waitFor();
  const picks = page.locator('.filters select');
  await picks.nth(0).selectOption({ index: 2 });
  await picks.nth(1).selectOption({ index: 3 });
  await picks.nth(2).selectOption('30');
  const region = await picks.nth(0).inputValue();
  const commodity = await picks.nth(1).inputValue();
  await page.getByRole('navigation').getByRole('link', { name: 'Cuaca & korelasi', exact: true }).click();
  await page.locator('.filters select').first().waitFor();
  const weatherPicks = page.locator('.filters select');
  expect(await weatherPicks.nth(0).inputValue()).toBe(region);
  expect(await weatherPicks.nth(1).inputValue()).toBe(commodity);
  expect(await weatherPicks.nth(2).inputValue()).toBe('30');
  const url = new URL(page.url());
  expect(url.searchParams.get('wilayah')).toBe(region);
  expect(url.searchParams.get('rentang')).toBe('30');
  await page.reload();
  await page.locator('.filters select').first().waitFor();
  expect(await page.locator('.filters select').nth(2).inputValue()).toBe('30');
});

test('back button restores the previous filter selection', async ({ page }) => {
  await page.goto('/app#prices');
  const picks = page.locator('.filters select');
  await picks.first().waitFor();
  const first = await picks.nth(0).inputValue();
  const firstCommodity = await picks.nth(1).inputValue();
  await picks.nth(0).selectOption({ index: 2 });
  const second = await picks.nth(0).inputValue();
  expect(second).not.toBe(first);
  expect(new URL(page.url()).searchParams.get('wilayah')).toBe(second);
  await page.goBack();
  await expect.poll(async () => picks.nth(0).inputValue()).toBe(first);
  expect(await picks.nth(1).inputValue()).toBe(firstCommodity);
});

test('anomaly detail uses the real 7-day date and traps focus', async ({ page }) => {
  await page.goto('/app#overview');
  await page.getByRole('button', { name: /^Detail / }).first().click();
  const dialog = page.getByRole('dialog');
  await expect(dialog).toBeVisible();
  // The label must name a concrete date, not an arbitrary earlier row.
  await expect(dialog).toContainText('7 hari sebelum kejadian');
  const focusInside = await page.evaluate(() => !!document.activeElement.closest('[role=dialog]'));
  expect(focusInside).toBe(true);
  expect(await page.evaluate(() => document.body.style.overflow)).toBe('hidden');
  await page.keyboard.press('Escape');
  await expect(dialog).toBeHidden();
  await expect(page.getByRole('button', { name: /^Detail / }).first()).toBeFocused();
});

test('latest prices show one row per pair, with sorting and trend jump', async ({ page }) => {
  await page.goto('/app#prices');
  await expect(page.getByRole('heading', { name: 'Semua harga terbaru' })).toBeVisible();
  const rowCount = await page.getByRole('region', { name: /Tabel semua harga terbaru/ }).locator('tbody tr').count();
  expect(rowCount).toBe(20);
  await page.getByLabel('Urutkan harga').selectOption('wow-desc');
  const firstCell = page.getByRole('region', { name: /Tabel semua harga terbaru/ }).locator('tbody tr').first();
  await firstCell.getByRole('button').first().click();
  await expect(page.getByRole('heading', { level: 1, name: 'Harga pangan' })).toBeVisible();
  expect(new URL(page.url()).searchParams.get('komoditas')).toBeTruthy();
});

test('fresh price view hides reset and invalid filters preserve range on reset', async ({ page }) => {
  await page.goto('/app#prices');
  await page.locator('.filters select').first().waitFor();
  await expect(page.getByRole('button', { name: 'Pakai pilihan pertama' })).toHaveCount(0);

  await page.goto('/app?wilayah=TIDAK-ADA&rentang=30#prices');
  await page.locator('.filters select').first().waitFor();
  const reset = page.getByRole('button', { name: 'Pakai pilihan pertama' });
  await expect(reset).toBeVisible();
  await reset.click();
  expect(await page.locator('.filters select').nth(2).inputValue()).toBe('30');
  expect(new URL(page.url()).searchParams.get('rentang')).toBe('30');
});

test('dismissed refresh error does not return on the next poll', async ({ page }) => {
  await page.route('**/api/version', async route => {
    const response = await route.fetch();
    const json = await response.json();
    json.refresh = { ...json.refresh, last_error: 'Sumber harga gagal diuji.', running: false };
    await route.fulfill({ json });
  });
  await page.goto('/app#prices');
  const banner = page.locator('.notice[role="status"]');
  await expect(banner).toContainText('Sumber harga gagal diuji.');
  await page.getByRole('button', { name: 'Tutup pemberitahuan' }).click();
  await expect(banner).toHaveCount(0);
  await page.waitForTimeout(16000);
  await expect(banner).toHaveCount(0);
});

test('downloads, refresh, loading and error feedback', async ({ page }) => {
  await page.goto('/app#prices');
  await page.locator('.filters').waitFor();
  const selects = page.locator('.filters select');
  await selects.nth(0).selectOption({ index: 1 });
  await selects.nth(1).selectOption({ index: 1 });
  await selects.nth(2).selectOption('30');
  const downloadPromise = page.waitForEvent('download');
  await page.getByRole('button', { name: 'Unduh CSV' }).click();
  expect((await downloadPromise).suggestedFilename()).toBe('nusapulse-observasi.csv');
  await page.route('**/api/refresh', route => route.fulfill({ status: 202, json: { message: 'accepted' } }));
  await page.getByRole('button', { name: 'Perbarui data', exact: true }).click();
  await expect(page.getByRole('status')).toContainText('Pembaruan sedang berjalan');
  await expect(page.getByRole('button', { name: 'Memperbarui…' })).toBeDisabled();
  await page.getByRole('button', { name: 'Tutup pemberitahuan' }).click();
  await page.route('**/api/version', route => route.fulfill({ status: 503, json: { detail: 'offline' } }));
  await page.reload();
  await expect(page.getByRole('alert')).toContainText('Koneksi ke server terputus');
});
