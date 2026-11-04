export const dateKey = value => String(value || '').slice(0, 10);
export const number = value => new Intl.NumberFormat('id-ID', { maximumFractionDigits: 0 }).format(value ?? 0);
export const rupiah = value => `Rp ${number(value)}`;
export const shortDate = value => value ? new Date(`${dateKey(value)}T12:00:00`).toLocaleDateString('id-ID', { day: '2-digit', month: 'short' }) : '-';
export const percent = value => value == null ? 'Tidak tersedia' : `${value > 0 ? '+' : ''}${value.toFixed(1)}%`;

export const shiftDate = (value, days) => {
  const day = new Date(`${dateKey(value)}T00:00:00Z`);
  day.setUTCDate(day.getUTCDate() - days);
  return day.toISOString().slice(0, 10);
};

export const longDate = value => value ? new Date(`${dateKey(value)}T12:00:00`).toLocaleDateString('id-ID', { day: '2-digit', month: 'short', year: 'numeric' }) : '-';

export const dateTime = value => value ? new Date(value).toLocaleString('id-ID', { day: '2-digit', month: 'short', hour: '2-digit', minute: '2-digit' }) : '-';

/** Latest row per region-commodity pair. A single global "latest date" would drop pairs that lag by a day. */
export function latestPerPair(rows) {
  const latest = new Map();
  for (const row of rows) {
    const key = `${row.regency_bps_code}-${row.commodity_id}`;
    const current = latest.get(key);
    if (!current || dateKey(row.observation_date) > dateKey(current.observation_date)) latest.set(key, row);
  }
  return [...latest.values()];
}

export function selectRows(rows, { region = '', commodity = '', days = 90, source = '' } = {}) {
  const latest = rows.reduce((max, row) => dateKey(row.observation_date) > max ? dateKey(row.observation_date) : max, '');
  if (!latest) return [];
  const cutoff = new Date(`${latest}T00:00:00Z`);
  cutoff.setUTCDate(cutoff.getUTCDate() - days + 1);
  return rows.filter(row => (!region || row.regency_bps_code === region)
    && (!commodity || String(row.commodity_id) === commodity)
    && (!source || row.price_source === source)
    && dateKey(row.observation_date) >= cutoff.toISOString().slice(0, 10));
}

export function movement(rows, days = 14) {
  const groups = new Map();
  for (const row of selectRows(rows, { days })) {
    const date = dateKey(row.observation_date);
    if (!groups.has(date)) groups.set(date, { date, label: shortDate(date), Naik: 0, Turun: 0, Tetap: 0 });
    if (row.wow_pct != null) groups.get(date)[row.wow_pct > 0 ? 'Naik' : row.wow_pct < 0 ? 'Turun' : 'Tetap']++;
  }
  return [...groups.values()].sort((a, b) => a.date.localeCompare(b.date));
}

export function lagCorrelation(rows, lag, weatherRows = rows) {
  // Rain is looked up in the full regional series, so a missing price day does not
  // silently drop that day's rainfall from the pair count.
  const rainByDate = new Map();
  for (const row of weatherRows) {
    const date = dateKey(row.observation_date);
    if (row.rainfall_mm != null) rainByDate.set(date, row.rainfall_mm);
  }
  const pairs = rows.flatMap(row => {
    const day = new Date(`${dateKey(row.observation_date)}T00:00:00Z`);
    day.setUTCDate(day.getUTCDate() - lag);
    const rain = rainByDate.get(day.toISOString().slice(0, 10));
    return rain != null && row.price_idr != null ? [[rain, row.price_idr]] : [];
  });
  if (pairs.length < 10) return null;
  const xMean = pairs.reduce((s, p) => s + p[0], 0) / pairs.length;
  const yMean = pairs.reduce((s, p) => s + p[1], 0) / pairs.length;
  let covariance = 0, xVariance = 0, yVariance = 0;
  for (const [x, y] of pairs) {
    covariance += (x - xMean) * (y - yMean);
    xVariance += (x - xMean) ** 2;
    yVariance += (y - yMean) ** 2;
  }
  return xVariance && yVariance ? covariance / Math.sqrt(xVariance * yVariance) : null;
}
