import test from 'node:test';
import assert from 'node:assert/strict';
import { selectRows, movement, lagCorrelation } from './analytics.js';

test('filters use latest observation, not browser clock', () => {
  const rows = [{ observation_date: '2026-01-01', commodity_id: 1 }, { observation_date: '2026-01-10', commodity_id: 2 }];
  assert.equal(selectRows(rows, { days: 7 }).length, 1);
  assert.equal(selectRows(rows, { commodity: '1' }).length, 1);
});
test('unchanged values are not counted as falling prices', () => {
  const result = movement([1, -1, 0, null].map(wow_pct => ({ observation_date: '2026-01-01', wow_pct })));
  assert.deepEqual([result[0].Naik, result[0].Turun, result[0].Tetap], [1, 1, 1]);
});
test('rainfall is paired from the full weather series, not only price days', () => {
  // Weekly prices, one week skipped: the row after the gap has no price row at t-7.
  const weeks = ['2026-01-01', '2026-01-08', '2026-01-15', '2026-01-29', '2026-02-05', '2026-02-12', '2026-02-19', '2026-02-26', '2026-03-05', '2026-03-12', '2026-03-19'];
  const prices = weeks.map((date, i) => ({ observation_date: date, price_idr: 10000 + i * 100 }));
  const weather = [];
  for (let i = 0; i < weeks.length; i++) {
    weather.push({ observation_date: weeks[i], rainfall_mm: i % 5 });
    const gap = new Date(`${weeks[i]}T00:00:00Z`); gap.setUTCDate(gap.getUTCDate() - 7);
    weather.push({ observation_date: gap.toISOString().slice(0, 10), rainfall_mm: (i * 3) % 7 });
  }
  // Without the weather series, the skipped week drops the sample below the threshold.
  assert.equal(lagCorrelation(prices, 7), null);
  assert.equal(typeof lagCorrelation(prices, 7, weather), 'number');
});
