import React, { useEffect, useRef, useState, useMemo } from 'react';
import { createRoot } from 'react-dom/client';
import { ResponsiveContainer, BarChart, Bar, CartesianGrid, XAxis, YAxis, Tooltip, LineChart, Line, Legend } from 'recharts';
import { dateKey, number, rupiah, shortDate, longDate, dateTime, percent, shiftDate, selectRows, movement, lagCorrelation, latestPerPair } from './analytics.js';
import './styles.css';

const NAV = [['overview', 'Ringkasan', 'dashboard'], ['prices', 'Harga pangan', 'bars'], ['weather', 'Cuaca & korelasi', 'weather'], ['insights', 'Analisis anomali', 'document'], ['sources', 'Sumber data', 'database'], ['ask', 'Tanya data', 'chat']];
const SOURCE_INFO = {
  PIHPS: { name: 'PIHPS Bank Indonesia', url: 'https://www.bi.go.id/hargapangan', kind: 'Harga eceran', note: 'Diakses melalui agregator tidak resmi harga-pangan.fly.dev. Bukan feed langsung BI.' },
  OPEN_METEO: { name: 'Open-Meteo', url: 'https://open-meteo.com/', kind: 'Estimasi cuaca', note: 'Data model cuaca, bukan pengukuran stasiun lokal. Wajib atribusi, ketentuan penggunaan berlaku.' },
  NASA_POWER: { name: 'NASA POWER', url: 'https://power.larc.nasa.gov/', kind: 'Pembanding cuaca', note: 'Estimasi gridded GEOS/POWER. Perbedaan resolusi membuat angka tidak identik dengan stasiun.' },
  BMKG: { name: 'BMKG', url: 'https://data.bmkg.go.id/', kind: 'Prakiraan cuaca', note: 'Prakiraan beberapa hari, bukan observasi historis. Tidak digunakan untuk mengganti cuaca masa lalu.' },
  BAPANAS: { name: 'Badan Pangan Nasional', url: 'https://panelharga.badanpangan.go.id/', kind: 'Harga pangan', note: 'Sumber sekunder. Endpoint mungkin memerlukan izin akses (401); tidak dihitung aktif jika tidak ada data.' },
  SEED: { name: 'Data demonstrasi', kind: 'Sintetis', note: 'Bukan data riil. Hanya tersedia jika pipeline dijalankan dengan --seed.' },
};
const CATEGORIES = { CUACA_EKSTREM: 'Cuaca ekstrem', GANGGUAN_DISTRIBUSI: 'Distribusi', TREN_MUSIMAN: 'Musiman', KENAIKAN_BIAYA_PRODUKSI: 'Biaya produksi', TIDAK_DIKETAHUI: 'Belum terverifikasi' };
const EMPTY = { prices: [], events: [], weather: [], sources: [], runs: [], coverage: {}, quarantine: 0, refresh: {} };

function readFilters() {
  const params = new URLSearchParams(location.search);
  const days = Number(params.get('rentang'));
  return {
    region: params.get('wilayah') || '',
    commodity: params.get('komoditas') || '',
    days: [30, 60, 90].includes(days) ? days : 90,
  };
}

// Same pulse mark as the landing page and favicon, so both entries read as one product.
function BrandMark({ size = 26 }) {
  return (
    <svg viewBox="0 0 64 64" width={size} height={size} aria-hidden="true" focusable="false">
      <circle cx="32" cy="32" r="32" fill="currentColor" />
      <path d="M9 33h14l3-7 4 15 4-8h21" fill="none" stroke="#fff" strokeWidth="4"
            strokeLinecap="round" strokeLinejoin="round" />
    </svg>
  );
}

function Icon({ name, size = 18 }) {
  const paths = {
    dashboard: <><rect x="3" y="3" width="7" height="7" rx="1"/><rect x="14" y="3" width="7" height="7" rx="1"/><rect x="3" y="14" width="7" height="7" rx="1"/><rect x="14" y="14" width="7" height="7" rx="1"/></>,
    bars: <><path d="M3 21h18"/><path d="M6 17V9m6 8V3m6 14v-6"/></>,
    weather: <><path d="M7 16a5 5 0 1 1 8-7 4 4 0 1 1 2 7Z"/><path d="m8 19-1 2m6-2-1 2m6-2-1 2"/></>,
    database: <><ellipse cx="12" cy="5" rx="8" ry="3"/><path d="M4 5v14c0 4 16 4 16 0V5M4 12c0 4 16 4 16 0"/></>,
    document: <><path d="M6 3h9l4 4v14H6Z"/><path d="M10 11h5m-5 4h5"/></>,
    chat: <><path d="M4 4h16v12H9l-5 4Z"/><path d="M8 9h8m-8 3h5"/></>,
    refresh: <><path d="M20 8a8 8 0 1 0 0 8M20 3v5h-5"/></>,
    search: <><circle cx="10" cy="10" r="6"/><path d="m15 15 6 6"/></>,
    menu: <path d="M4 6h16M4 12h16M4 18h16"/>,
    close: <path d="m5 5 14 14M19 5 5 19"/>,
    download: <><path d="M12 3v12m-4-4 4 4 4-4M4 16v5h16v-5"/></>,
    arrow: <path d="m8 5 7 7-7 7"/>,
  };
  return <svg width={size} height={size} viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.7" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true">{paths[name] || paths.document}</svg>;
}

async function request(url, options) {
  const response = await fetch(url, options);
  if (!response.ok) {
    const error = await response.json().catch(() => ({}));
    throw new Error(typeof error.detail === 'string' ? error.detail : 'Server belum dapat memproses permintaan.');
  }
  return response.json();
}

function Empty({ title = 'Belum ada data', children }) {
  return <div className="empty"><Icon name="database" size={28}/><h3>{title}</h3><p>{children || 'Ubah filter atau perbarui data dari sumber.'}</p></div>;
}

function Panel({ title, detail, action, children, className = '' }) {
  return <section className={`panel ${className}`}><div className="panel-head"><div><h2>{title}</h2>{detail && <p>{detail}</p>}</div>{action}</div>{children}</section>;
}

function Chart({ children, height = 260 }) {
  return <div className="chart" style={{ height }}><ResponsiveContainer width="100%" height="100%">{children}</ResponsiveContainer></div>;
}

function AnomalyTable({ rows, query = '', onSelect }) {
  const selected = rows.filter(r => r.is_anomaly && `${r.regency_name} ${r.commodity_name}`.toLowerCase().includes(query.toLowerCase())).sort((a, b) => b.observation_date.localeCompare(a.observation_date));
  const [page, setPage] = useState(0);
  const maxPage = Math.max(0, Math.ceil(selected.length / 8) - 1);
  const current = Math.min(page, maxPage);
  if (!selected.length) return <Empty title="Tidak ada anomali dalam pilihan ini">Coba rentang atau kata kunci lain. Tidak ada data bukan berarti harga selalu stabil.</Empty>;
  return <><ul className="mobile-cards" aria-label="Daftar anomali terbaru">{selected.slice(current * 8, current * 8 + 8).map(row => <li key={`${row.regency_bps_code}-${row.commodity_id}-${row.observation_date}`}><button className="mobile-row" onClick={() => onSelect?.(row)} aria-label={`Detail ${row.commodity_name} ${row.regency_name} ${shortDate(row.observation_date)}`}><span className="mobile-row-top"><strong>{row.commodity_name}</strong><span className="mobile-price">{rupiah(row.price_idr)}</span></span><span className="mobile-row-meta">{row.regency_name} · {shortDate(row.observation_date)} · per {row.standard_unit}</span><span className="mobile-row-foot"><span className={`badge ${row.z_score >= 4 ? 'solid' : ''}`}>{row.z_score >= 4 ? 'Penyimpangan tinggi' : 'Perlu dicek'}</span><span className="numeric">{percent(row.wow_pct)} / 7 hari</span></span></button></li>)}</ul><div className="table-scroll" tabIndex={0} role="region" aria-label="Tabel anomali, geser untuk kolom selanjutnya"><table><thead><tr><th scope="col">Wilayah</th><th scope="col">Komoditas</th><th scope="col" className="col-secondary">Tanggal</th><th scope="col">Harga</th><th scope="col">Perubahan 7h</th><th scope="col" className="col-secondary">Status</th><th scope="col"><span className="sr-only">Detail</span></th></tr></thead><tbody>{selected.slice(current * 8, current * 8 + 8).map(row => <tr key={`${row.regency_bps_code}-${row.commodity_id}-${row.observation_date}`}><td><div className="region-cell"><span className="initial">{row.regency_name.replace(/Kota |Kab\. /g, '').slice(0, 2).toUpperCase()}</span><span>{row.regency_name}<small>{row.province_name}</small></span></div></td><td>{row.commodity_name}<small>{row.standard_unit} · {row.price_source}</small></td><td className="col-secondary">{shortDate(row.observation_date)}</td><td className="numeric">{rupiah(row.price_idr)}</td><td className="numeric">{percent(row.wow_pct)}</td><td className="col-secondary"><span className={`badge ${row.z_score >= 4 ? 'solid' : ''}`}>{row.z_score >= 4 ? 'Penyimpangan tinggi' : 'Perlu dicek'}</span></td><td><button className="link-button" onClick={() => onSelect?.(row)} aria-label={`Detail ${row.commodity_name} ${row.regency_name}`}>Detail<Icon name="arrow" size={12}/></button></td></tr>)}</tbody></table></div><div className="table-footer"><span>{number(selected.length)} kejadian · halaman {current + 1} / {maxPage + 1}</span><div className="button-group"><button className="small-button" disabled={current === 0} onClick={() => setPage(current - 1)}>Sebelumnya</button><button className="small-button" disabled={current === maxPage} onClick={() => setPage(current + 1)}>Berikutnya</button></div></div></>;
}

function Overview({ rows, data, query, setQuery, days, setDays }) {
  const [detail, setDetail] = useState(null);
  const filtered = selectRows(rows, { days: 30 });
  const anomalies = filtered.filter(r => r.is_anomaly);
  const regions = [...new Set(rows.map(r => r.regency_name))];
  const ranked = regions.map(name => ({ region: name.replace(/Kota |Kab\. /g, ''), kejadian: anomalies.filter(r => r.regency_name === name).length }))
    .sort((a, b) => b.kejadian - a.kejadian);
  const movements = movement(rows, days);
  useEffect(() => {
    if (!detail) return;
    const escape = e => { if (e.key === 'Escape') setDetail(null); };
    window.addEventListener('keydown', escape);
    return () => window.removeEventListener('keydown', escape);
  }, [detail]);
  return <><div className="kpis">{[
    { name: 'Observasi harga', value: number(rows.length), sub: 'Data yang lolos validasi', icon: 'database' },
    { name: 'Anomali 30 hari', value: number(anomalies.length), sub: 'Naik ≥15% / 7 hari, di luar rentang 30 hari', icon: 'bars', focus: true },
    { name: 'Wilayah terpantau', value: regions.length, sub: 'Kabupaten / kota', icon: 'dashboard' },
    { name: 'Komoditas', value: new Set(rows.map(r => r.commodity_id)).size, sub: 'Harga eceran pangan', icon: 'document' },
    { name: 'Baris karantina', value: number(data.quarantine), sub: 'Dikeluarkan dari analisis', icon: 'database' },
  ].map(card => <article className={`kpi ${card.focus ? 'focus' : ''}`} key={card.name}><span className="metric-icon"><Icon name={card.icon}/></span><strong>{card.value}</strong><h2>{card.name}</h2><p>{card.sub}</p></article>)}</div>
  <div className="chart-pair"><Panel title="Pergerakan harga" detail="Jumlah pasangan wilayah-komoditas, dibanding 7 hari sebelumnya" action={<label className="compact-select"><span className="sr-only">Rentang grafik</span><select value={days} onChange={e => setDays(Number(e.target.value))}>{[7, 14, 30].map(d => <option key={d} value={d}>{d} hari</option>)}</select></label>}><div className="chart-legend"><span><i className="black"/>Naik</span><span><i className="gray"/>Turun</span><span><i className="light"/>Tetap</span></div><Chart><BarChart data={movements} barGap={4}><CartesianGrid vertical={false} stroke="#efefee"/><XAxis dataKey="label" tickLine={false} axisLine={false} fontSize={11} minTickGap={16}/><YAxis tickLine={false} axisLine={false} fontSize={11} width={28}/><Tooltip contentStyle={{ borderRadius: 12, borderColor: '#e5e5e2' }}/><Bar dataKey="Naik" fill="#222522" radius={[2, 2, 0, 0]} maxBarSize={12} isAnimationActive={false}/><Bar dataKey="Turun" fill="#92978f" radius={[2, 2, 0, 0]} maxBarSize={12} isAnimationActive={false}/><Bar dataKey="Tetap" fill="#d2d5ce" radius={[2, 2, 0, 0]} maxBarSize={12} isAnimationActive={false}/></BarChart></Chart></Panel>
  <Panel title="Wilayah paling sering bergejolak" detail="Jumlah kejadian 30 hari terakhir, terbanyak di atas"><Chart height={285}><BarChart data={ranked} layout="vertical" margin={{ left: 4, right: 16 }}><CartesianGrid horizontal={false} stroke="#efefee"/><XAxis type="number" allowDecimals={false} tickLine={false} axisLine={false} fontSize={10}/><YAxis type="category" dataKey="region" width={82} tickLine={false} axisLine={false} fontSize={10}/><Tooltip/><Bar dataKey="kejadian" name="Kejadian" fill="#252924" radius={[0, 3, 3, 0]} maxBarSize={14} isAnimationActive={false}/></BarChart></Chart></Panel></div>
  <Panel title="Anomali terbaru" detail="Kejadian berdasarkan observasi terakhir" action={<div className="search-field"><Icon name="search"/><label className="sr-only" htmlFor="anomaly-search">Cari wilayah atau komoditas</label><input id="anomaly-search" placeholder="Cari wilayah atau komoditas" value={query} onChange={e => setQuery(e.target.value)}/></div>}><AnomalyTable rows={rows} query={query} onSelect={setDetail}/></Panel>
  {detail && <AnomalyDetail row={detail} rows={rows} events={data.events} onClose={() => setDetail(null)}/>}</>;
}

function AnomalyDetail({ row, rows, events, onClose }) {
  const panelRef = useRef(null);
  const closeRef = useRef(onClose);
  closeRef.current = onClose;
  const same = rows.filter(r => r.regency_bps_code === row.regency_bps_code
    && r.commodity_id === row.commodity_id
    && dateKey(r.observation_date) <= dateKey(row.observation_date))
    .sort((a, b) => a.observation_date.localeCompare(b.observation_date)).slice(-30)
    .map(r => ({ ...r, label: shortDate(r.observation_date) }));
  const event = events.find(e => e.regency_bps_code === row.regency_bps_code
    && e.commodity_id === row.commodity_id
    && dateKey(e.observation_date) === dateKey(row.observation_date));
  // Match the calendar date, not "8 rows back": missing observations made that wrong.
  const previousDate = shiftDate(row.observation_date, 7);
  const previous = rows.find(r => r.regency_bps_code === row.regency_bps_code
    && r.commodity_id === row.commodity_id
    && dateKey(r.observation_date) === previousDate);
  useEffect(() => {
    const panel = panelRef.current;
    const restore = document.activeElement;
    const bodyOverflow = document.body.style.overflow;
    document.body.style.overflow = 'hidden';
    const focusables = () => [...panel.querySelectorAll('button, [href], input, select, textarea, [tabindex]:not([tabindex="-1"])')].filter(el => el.getClientRects().length);
    focusables()[0]?.focus();
    const keydown = e => {
      if (e.key === 'Escape') { e.stopPropagation(); closeRef.current(); return; }
      if (e.key !== 'Tab') return;
      const items = focusables();
      if (!items.length) return;
      const first = items[0], last = items.at(-1);
      if (e.shiftKey && document.activeElement === first) { e.preventDefault(); last.focus(); }
      else if (!e.shiftKey && document.activeElement === last) { e.preventDefault(); first.focus(); }
    };
    panel.addEventListener('keydown', keydown);
    return () => {
      panel.removeEventListener('keydown', keydown);
      document.body.style.overflow = bodyOverflow;
      if (restore instanceof HTMLElement) restore.focus();
    };
  // Runs once per opened row; a new inline onClose identity must not re-steal focus.
  }, [row]);
  return <div className="detail-backdrop" role="presentation" onClick={onClose}>
    <aside className="detail-panel" role="dialog" aria-modal="true" aria-labelledby="detail-title" ref={panelRef} onClick={e => e.stopPropagation()}>
      <div className="detail-head"><div><p className="eyebrow">DETAIL KEJADIAN</p><h2 id="detail-title">{row.commodity_name}</h2><span className="detail-sub">{row.regency_name} · {shortDate(row.observation_date)}</span></div><button className="icon-button" aria-label="Tutup detail" onClick={onClose}><Icon name="close"/></button></div>
      <dl className="detail-stats">
        <div><dt>Harga tercatat</dt><dd>{rupiah(row.price_idr)}<small>per {row.standard_unit}</small></dd></div>
        <div><dt>Perubahan 7 hari</dt><dd>{percent(row.wow_pct)}</dd></div>
        <div><dt>Simpangan (z)</dt><dd>{row.z_score == null ? 'Riwayat datar' : Number(row.z_score).toFixed(2)}</dd></div>
        <div><dt>Harga pada {shortDate(previousDate)}</dt><dd>{previous ? rupiah(previous.price_idr) : 'Tidak tersedia'}<small>{previous ? '7 hari sebelum kejadian' : 'Tidak ada observasi tepat 7 hari sebelumnya'}</small></dd></div>
        <div><dt>Sumber harga</dt><dd>{row.price_source}</dd></div>
        <div><dt>Hujan 14 hari</dt><dd>{row.rainfall_14d == null ? 'Tidak tersedia' : `${Number(row.rainfall_14d).toFixed(0)} mm`}</dd></div>
      </dl>
      <h3 className="detail-title">Pergerakan 30 observasi</h3>
      <Chart height={220}><LineChart data={same}><CartesianGrid vertical={false} stroke="#efefee"/><XAxis dataKey="label" fontSize={10} axisLine={false} tickLine={false} minTickGap={24}/><YAxis fontSize={10} axisLine={false} tickLine={false} width={46} tickFormatter={v => `${Math.round(v / 1000)}k`}/><Tooltip formatter={v => rupiah(v)}/><Line dataKey="price_idr" name="Harga" stroke="#222522" strokeWidth={2} dot={false} isAnimationActive={false}/></LineChart></Chart>
      <h3 className="detail-title">Mengapa ditandai</h3>
      <p className="fine-print">Perubahan mingguan {percent(row.wow_pct)} melewati ambang 15%, dan harga berada di luar rentang 30 hari sebelumnya (z &gt; 2,5) atau riwayatnya datar. Ambang ini aturan tetap, bukan probabilitas.</p>
      <h3 className="detail-title">Penjelasan tersimpan</h3>
      {event ? <><p className="detail-explanation">{event.summary_explanation_id}</p><p className="fine-print">{event.recommended_action} · {event.ai_provider === 'gemini' ? 'Gemini, hipotesis' : 'Ringkasan aturan'}</p></> : <p className="fine-print">Belum ada penjelasan untuk kejadian ini. Jalankan pipeline dengan AI untuk membuatnya.</p>}
    </aside>
  </div>;
}

function LatestPrices({ rows, onOpen }) {
  const [query, setQuery] = useState('');
  const [sort, setSort] = useState('commodity');
  const [page, setPage] = useState(0);
  // One row per pair: using a single global latest date silently hid pairs that lag a day.
  const latest = useMemo(() => latestPerPair(rows), [rows]);
  const newestDate = latest.reduce((max, row) => dateKey(row.observation_date) > max ? dateKey(row.observation_date) : max, '');
  const matched = latest.filter(r => `${r.commodity_name} ${r.regency_name} ${r.commodity_category}`.toLowerCase().includes(query.toLowerCase()));
  const sorted = [...matched].sort((a, b) => {
    if (sort === 'wow-desc') return (b.wow_pct ?? -Infinity) - (a.wow_pct ?? -Infinity);
    if (sort === 'wow-asc') return (a.wow_pct ?? Infinity) - (b.wow_pct ?? Infinity);
    if (sort === 'price-desc') return b.price_idr - a.price_idr;
    if (sort === 'region') return a.regency_name.localeCompare(b.regency_name) || a.commodity_name.localeCompare(b.commodity_name);
    return a.commodity_name.localeCompare(b.commodity_name) || a.regency_name.localeCompare(b.regency_name);
  });
  const maxPage = Math.max(0, Math.ceil(sorted.length / 20) - 1);
  const current = Math.min(page, maxPage);
  return <Panel title="Semua harga terbaru" detail={`${number(matched.length)} dari ${number(latest.length)} wilayah-komoditas · observasi terakhir per pasangan`} action={<div className="panel-tools"><div className="search-field"><Icon name="search"/><label className="sr-only" htmlFor="price-search">Cari komoditas atau wilayah</label><input id="price-search" placeholder="Cari komoditas atau wilayah" value={query} onChange={e => { setQuery(e.target.value); setPage(0); }}/></div><label className="compact-select"><span className="sr-only">Urutkan harga</span><select value={sort} onChange={e => { setSort(e.target.value); setPage(0); }}><option value="commodity">Nama komoditas</option><option value="region">Wilayah</option><option value="wow-desc">Kenaikan terbesar</option><option value="wow-asc">Penurunan terbesar</option><option value="price-desc">Harga tertinggi</option></select></label></div>}>
    {!sorted.length ? <Empty title="Tidak ada harga yang cocok">Coba kata kunci lain atau perbarui data.</Empty> : <><div className="table-scroll" tabIndex={0} role="region" aria-label="Tabel semua harga terbaru, geser untuk kolom lain"><table><thead><tr><th scope="col">Komoditas</th><th scope="col" className="col-secondary">Kategori</th><th scope="col">Wilayah</th><th scope="col">Tanggal</th><th scope="col">Harga</th><th scope="col" className="col-secondary">Satuan</th><th scope="col">Perubahan 7h</th></tr></thead><tbody>{sorted.slice(current * 20, current * 20 + 20).map(row => <tr key={`${row.regency_bps_code}-${row.commodity_id}`}><td><button className="cell-link" onClick={() => onOpen?.(row)} aria-label={`Lihat tren ${row.commodity_name} ${row.regency_name}`}>{row.commodity_name}</button><small>{row.price_source}</small></td><td className="col-secondary">{row.commodity_category}</td><td>{row.regency_name}<small>{row.province_name}</small></td><td className="col-secondary">{shortDate(row.observation_date)}{dateKey(row.observation_date) !== newestDate && <small>belum diperbarui</small>}</td><td className="numeric">{rupiah(row.price_idr)}<small>per {row.standard_unit} · {shortDate(row.observation_date)}</small></td><td className="col-secondary">{row.standard_unit}</td><td className="numeric">{percent(row.wow_pct)}</td></tr>)}</tbody></table></div><div className="table-footer"><span>halaman {current + 1} / {maxPage + 1}{sorted.length > 20 && ' · geser tabel untuk kolom lain'}</span><div className="button-group"><button className="small-button" disabled={current === 0} onClick={() => setPage(current - 1)}>Sebelumnya</button><button className="small-button" disabled={current === maxPage} onClick={() => setPage(current + 1)}>Berikutnya</button></div></div></>}
  </Panel>;
}

function DataHealth({ data }) {
  const STATUS = { ok: 'Terbarui', partial: 'Sebagian', empty: 'Kosong', gagal: 'Gagal', kedaluwarsa: 'Kedaluwarsa' };
  const coverage = data.coverage || {};
  return <Panel title="Kesehatan data" detail="Hasil percobaan terakhir per sumber, bukan hanya tanggal observasi">
    <div className="health-grid">
      <div><span>Status harga</span><strong className={data.food_status === 'ok' ? '' : 'warn'}>{STATUS[data.food_status] || 'Belum tercatat'}</strong></div>
      <div><span>Harga terbaru</span><strong>{coverage.latest_date ? shortDate(coverage.latest_date) : 'Tidak tersedia'}</strong></div>
      <div><span>Cakupan</span><strong>{number(coverage.commodities)} komoditas · {number(coverage.regions)} wilayah</strong></div>
      <div><span>Baris karantina</span><strong>{number(data.quarantine)}</strong></div>
      <div><span>Pembaruan berhasil</span><strong>{data.refresh.last_success ? shortDate(data.refresh.last_success) : 'Belum ada'}</strong></div>
    </div>
    {!data.runs?.length ? <p className="fine-print">Riwayat percobaan belum tercatat. Jalankan pembaruan sekali untuk mengisinya.</p> : <div className="table-scroll" tabIndex={0} role="region" aria-label="Percobaan pengambilan data terakhir"><table><thead><tr>{['Sumber', 'Domain', 'Diambil', 'Valid', 'Tanggal data', 'Status', 'Waktu'].map(h => <th key={h} scope="col">{h}</th>)}</tr></thead><tbody>{data.runs.map(run => <tr key={`${run.domain}-${run.source_system}`}><td>{run.source_system}</td><td>{run.domain}</td><td className="numeric">{number(run.rows_fetched)}</td><td className="numeric">{number(run.rows_valid)}</td><td>{run.latest_date ? shortDate(run.latest_date) : '-'}</td><td><span className={`badge ${run.status === 'ok' ? 'active' : run.status === 'empty' || run.status === 'gagal' ? 'solid' : ''}`}>{STATUS[run.status] || run.status}</span></td><td>{shortDate(run.run_at)}</td></tr>)}</tbody></table></div>}
    <p className="fine-print">Sumber yang gagal tidak menghapus data lama. Karena itu, tanggal observasi saja tidak cukup untuk menyatakan data masih segar.</p>
  </Panel>;
}

function Prices({ rows, data, filters, setFilters }) {
  const openPair = row => {
    setFilters({ ...filters, region: row.regency_bps_code, commodity: String(row.commodity_id) });
    location.hash = 'prices';
  };
  return <><Trends rows={rows} data={data} filters={filters} setFilters={setFilters}/><LatestPrices rows={rows} onOpen={openPair}/></>;
}

function SourceView({ data }) {
  const names = [...new Set([...Object.keys(SOURCE_INFO), ...data.sources.map(s => s.source_system)])];
  return <><div className="notice"><Icon name="database"/><p><b>Banyak sumber, bukan rata-rata sembarang.</b> Harga dari agregator PIHPS tidak dihitung sebagai dua sumber independen dari BI. Data NASA dan Open-Meteo adalah estimasi model; BMKG di sini adalah prakiraan. Angka berbeda tetap disimpan terpisah.</p></div><div className="source-grid">{names.map(name => {
    const info = SOURCE_INFO[name] || { name, kind: 'Lainnya', note: '' };
    const matching = data.sources.filter(s => s.source_system === name);
    const compared = data.weather.filter(w => w.source_system === name);
    const count = compared.length || matching.reduce((s, r) => s + r.rows, 0);
    const latest = compared.map(w => w.observation_date).sort().at(-1) || matching.map(s => s.latest_date).sort().at(-1);
    return <Panel key={name} title={info.name} detail={info.kind} action={<span className={`badge ${count && name !== 'SEED' ? 'active' : ''}`}>{count ? name === 'SEED' ? 'Demonstrasi' : 'Tersimpan' : 'Belum tersedia'}</span>}><p className="source-note">{info.note}</p><div className="source-meta"><span>{number(count)} observasi</span><span>s.d. {shortDate(latest)}</span></div>{info.url && <a className="text-link" href={info.url} target="_blank" rel="noreferrer">Periksa sumber <Icon name="arrow" size={14}/></a>}</Panel>;
  })}</div></>;
}

function Sources({ data }) {
  return <><DataHealth data={data}/><SourceView data={data}/></>;
}

function Trends({ rows, data, weatherMode, filters, setFilters }) {
  const regions = [...new Map(rows.map(r => [r.regency_bps_code, r.regency_name]))];
  const commodities = [...new Map(rows.map(r => [String(r.commodity_id), { name: r.commodity_name, category: r.commodity_category || 'Lainnya' }]))];
  const groups = [...new Set(commodities.map(([, c]) => c.category))].sort();
  const region = regions.some(([id]) => id === filters.region) ? filters.region : (regions[0]?.[0] || '');
  const commodity = commodities.some(([id]) => id === filters.commodity) ? filters.commodity : (commodities[0]?.[0] || '');
  const days = filters.days;
  const setRegion = value => setFilters({ ...filters, region: value });
  const setCommodity = value => setFilters({ ...filters, commodity: value });
  const setDays = value => setFilters({ ...filters, days: value });
  const reset = () => setFilters({ region: regions[0]?.[0] || '', commodity: commodities[0]?.[0] || '', days });
  const filtered = (filters.region && region !== filters.region) || (filters.commodity && commodity !== filters.commodity);
  const series = selectRows(rows, { region, commodity, days }).map(r => ({ ...r, label: shortDate(r.observation_date) }));
  const latest = series.at(-1);
  const started = series[0];
  const change = started && latest && started.price_idr ? (latest.price_idr / started.price_idr - 1) * 100 : null;
  const prices = series.map(r => r.price_idr).filter(v => v != null);
  const summary = prices.length ? { min: Math.min(...prices), max: Math.max(...prices) } : null;
  const comparisons = data.weather.filter(r => r.regency_bps_code === region && ['NASA_POWER', 'OPEN_METEO'].includes(r.source_system));
  const firstDate = series.length ? dateKey(series[0].observation_date) : '';
  const lastDate = series.length ? dateKey(series.at(-1).observation_date) : '';
  const compareMap = new Map();
  const rainByDate = new Map();
  for (const item of comparisons) {
    const date = dateKey(item.observation_date);
    // Correlation needs rain from before the range too: a 21-day lag on a
    // 30-day window would otherwise lose most of its pairs.
    if (!rainByDate.has(date) || item.source_system === 'OPEN_METEO') rainByDate.set(date, item.rainfall_mm);
    // Forecast rows beyond the price range would suggest a comparison that has no price yet.
    if (date < firstDate || date > lastDate) continue;
    if (!compareMap.has(date)) compareMap.set(date, { date, label: shortDate(date) });
    compareMap.get(date)[item.source_system] = item.rainfall_mm;
  }
  const comparison = [...compareMap.values()].sort((a, b) => a.date.localeCompare(b.date));
  const regionalRain = [...rainByDate.entries()].map(([date, rainfall_mm]) => ({ observation_date: date, rainfall_mm }));
  const lags = [3, 7, 14, 21].map(lag => ({ label: `${lag} hari`, r: lagCorrelation(series, lag, regionalRain) }));
  const csv = () => {
    const content = ['tanggal,wilayah,komoditas,harga_idr,sumber,hujan_mm', ...series.map(r => [dateKey(r.observation_date), JSON.stringify(r.regency_name), JSON.stringify(r.commodity_name), r.price_idr, r.price_source, r.rainfall_mm ?? ''].filter(v => v !== null && v !== undefined).join(','))].join('\n');
    const url = URL.createObjectURL(new Blob([content], { type: 'text/csv;charset=utf-8' }));
    const link = document.createElement('a'); link.href = url; link.download = 'nusapulse-observasi.csv'; link.click(); URL.revokeObjectURL(url);
  };
  return <><div className="filters"><label>Wilayah<select value={region} onChange={e => setRegion(e.target.value)}>{regions.map(([id, name]) => <option key={id} value={id}>{name}</option>)}</select></label><label>Komoditas<select value={commodity} onChange={e => setCommodity(e.target.value)}>{groups.map(group => <optgroup key={group} label={group}>{commodities.filter(([, c]) => c.category === group).map(([id, c]) => <option key={id} value={id}>{c.name}</option>)}</optgroup>)}</select></label><label>Rentang<select value={days} onChange={e => setDays(Number(e.target.value))}>{[30, 60, 90].map(d => <option key={d} value={d}>{d} hari</option>)}</select></label><button className="secondary" onClick={csv} disabled={!series.length}><Icon name="download"/>Unduh CSV</button>{filtered && <button className="small-button" onClick={reset}>Pakai pilihan pertama</button>}</div>{!series.length ? <Empty title="Tidak ada observasi untuk pilihan ini">Wilayah dan komoditas ini tidak punya data pada rentang tersebut.</Empty> : <><Panel title={weatherMode ? 'Harga & curah hujan' : latest.commodity_name} detail={`${latest.regency_name} · ${series.length} observasi · ${latest.price_source}`} action={<strong className="panel-price">{rupiah(latest.price_idr)}<small>per {latest.standard_unit}</small></strong>}><div className="series-summary"><div><span>Awal rentang</span><strong>{rupiah(started?.price_idr)}<small>{longDate(started?.observation_date)}</small></strong></div><div><span>Terakhir</span><strong>{rupiah(latest.price_idr)}<small>{longDate(latest.observation_date)}</small></strong></div><div><span>Perubahan rentang</span><strong>{percent(change)}</strong></div><div><span>Terendah sampai tertinggi</span><strong>{summary ? `${rupiah(summary.min)} sampai ${rupiah(summary.max)}` : 'Tidak tersedia'}</strong></div></div><Chart height={300}><LineChart data={series}><CartesianGrid vertical={false} stroke="#efefee"/><XAxis dataKey="label" tickLine={false} axisLine={false} fontSize={11} minTickGap={35}/><YAxis yAxisId="price" domain={['auto', 'auto']} tickLine={false} axisLine={false} tickFormatter={v => `${Math.round(v / 1000)}k`} fontSize={11} width={42}/><Tooltip formatter={(v, key) => [key === 'Harga (Rp)' ? rupiah(v) : `${v} mm`, key]}/><Line yAxisId="price" type="monotone" dataKey="price_idr" name="Harga (Rp)" stroke="#222522" dot={false} strokeWidth={2} isAnimationActive={false}/>{weatherMode && <YAxis yAxisId="rain" orientation="right" tickLine={false} axisLine={false} fontSize={11} width={35}/>} {weatherMode && <Line yAxisId="rain" dataKey="rainfall_mm" name="Hujan (mm)" stroke="#74846b" dot={false} strokeDasharray="4 4" isAnimationActive={false}/>}<Legend/></LineChart></Chart><p className="fine-print">Sumbu harga mengikuti data otomatis, sehingga selisih kecil tampak lebih besar. Angka pasti ada pada ringkasan di atas.</p></Panel>{weatherMode && <div className="chart-pair"><Panel title="Pembanding sumber cuaca" detail="Model berbeda, bukan dua pengukuran stasiun">{comparison.length ? <Chart><LineChart data={comparison}><XAxis dataKey="label" fontSize={10} minTickGap={40} axisLine={false} tickLine={false}/><YAxis fontSize={10} width={30}/><Tooltip/><Line dataKey="OPEN_METEO" name="Open-Meteo (mm)" stroke="#222522" dot={false} isAnimationActive={false}/><Line dataKey="NASA_POWER" name="NASA POWER (mm)" stroke="#7a8a71" dot={false} isAnimationActive={false}/><Legend/></LineChart></Chart> : <Empty title="Pembanding belum tersedia">Jalankan pembaruan untuk mengambil NASA POWER.</Empty>}</Panel><Panel title="Korelasi jeda waktu" detail="Hujan t-k terhadap harga t, berdasarkan tanggal kalender"><Chart><BarChart data={lags}><XAxis dataKey="label" fontSize={11} axisLine={false} tickLine={false}/><YAxis domain={[-1, 1]} width={28} fontSize={11}/><Tooltip/><Bar dataKey="r" fill="#252924" maxBarSize={35} isAnimationActive={false}/></BarChart></Chart><p className="fine-print">Korelasi bukan kausalitas. Nilai kosong berarti kurang dari 10 pasangan atau seri konstan.</p></Panel></div>}</>}</>;
}

function Insights({ events, onOpenPair }) {
  const [provider, setProvider] = useState('semua');
  const [category, setCategory] = useState('semua');
  const [query, setQuery] = useState('');
  const categories = [...new Set(events.map(e => e.root_cause_category).filter(Boolean))];
  const shown = events.filter(e => (provider === 'semua' || e.ai_provider === provider)
    && (category === 'semua' || e.root_cause_category === category)
    && `${e.commodity_name} ${e.regency_name}`.toLowerCase().includes(query.toLowerCase()));
  return <>{!events.length ? <Empty title="Belum ada analisis tersimpan">Pembaruan data tidak otomatis memakai kuota Gemini. Jalankan pipeline dengan AI untuk membuat analisis baru.</Empty> : <><div className="notice"><Icon name="document"/><p>Penjelasan model adalah hipotesis, bukan temuan kausal. Skor keyakinan berasal dari model, bukan probabilitas yang terkalibrasi. Periksa berita dan data sebelum mengambil keputusan.</p></div><div className="filters insight-filters"><label>Jenis penjelasan<select value={provider} onChange={e => setProvider(e.target.value)}><option value="semua">Semua</option><option value="gemini">Gemini</option><option value="rule-based-fallback">Ringkasan aturan</option></select></label><label>Kategori<select value={category} onChange={e => setCategory(e.target.value)}><option value="semua">Semua kategori</option>{categories.map(c => <option key={c} value={c}>{CATEGORIES[c] || c}</option>)}</select></label><label className="search-label">Cari<div className="search-field"><Icon name="search"/><input aria-label="Cari komoditas atau wilayah" placeholder="Komoditas atau wilayah" value={query} onChange={e => setQuery(e.target.value)}/></div></label><span className="filter-count">{shown.length} dari {events.length} kejadian</span></div>{!shown.length ? <Empty title="Tidak ada penjelasan yang cocok">Ubah filter atau kata kunci.</Empty> : <div className="insights">{shown.map(e => {
    let links = []; try { links = typeof e.news_links === 'string' ? JSON.parse(e.news_links) : e.news_links || []; } catch { /* malformed legacy references are not rendered */ }
    return <article className="panel insight" key={e.event_id}><div className="insight-meta"><span>{shortDate(e.observation_date)}</span><span className="badge">{e.ai_provider === 'gemini' ? 'Gemini · hipotesis' : 'Ringkasan aturan'}</span></div><h2>{e.commodity_name}<span>{e.regency_name}</span></h2><p>{e.summary_explanation_id}</p><div className="recommendation"><b>Tindak lanjut</b><p>{e.recommended_action}</p></div><div className="insight-bottom"><span className="badge">{CATEGORIES[e.root_cause_category] || e.root_cause_category}</span><span>Skor model {Number(e.confidence_score).toFixed(2)}</span></div><button className="small-button insight-action" onClick={() => onOpenPair?.(e)}>Lihat tren harga<Icon name="arrow" size={12}/></button><div className="references">{links.filter(link => /^https?:\/\//.test(link)).map((link, i) => <a key={link} href={link} target="_blank" rel="noreferrer">Sumber berita {i + 1}</a>)}{!links.length && <span>Tidak ada referensi berita tersimpan.</span>}</div></article>;
  })}</div>}</>}</>;
}

function Ask({ available }) {
  const [question, setQuestion] = useState('');
  const [result, setResult] = useState(null);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState('');
  async function submit(e) {
    e.preventDefault();
    if (question.trim().length < 3) { setError('Tulis pertanyaan minimal 3 karakter.'); return; }
    setBusy(true); setError(''); setResult(null);
    try { setResult(await request('/api/ask', { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ question: question.trim() }) })); }
    catch (e) { setError(e.message); }
    finally { setBusy(false); }
  }
  return <><Panel title="Mulai dari pertanyaan" detail="Bahasa Indonesia, dengan hasil yang bisa diperiksa"><form onSubmit={submit}><label htmlFor="question">Apa yang ingin kamu ketahui?</label><textarea id="question" maxLength={1000} value={question} onChange={e => setQuestion(e.target.value)} placeholder="Di wilayah mana harga cabai merah paling tinggi pada tanggal terakhir?" rows={4}/><div className="form-footer"><span>SELECT saja · maksimal 200 baris</span><button className="primary" disabled={busy || !available}>{busy ? 'Menganalisis pertanyaan…' : 'Jalankan pertanyaan'}<Icon name="arrow" size={16}/></button></div></form>{!available && <p className="error">Gemini belum dikonfigurasi di server. API key tidak pernah dikirim ke browser.</p>}{error && <p className="error" role="alert">{error}</p>}</Panel><div className="suggestions">{['Tampilkan 10 harga tertinggi pada tanggal terbaru.', 'Berapa jumlah anomali per wilayah?', 'Wilayah mana yang kenaikan harga mingguannya paling tinggi?'].map(q => <button key={q} onClick={() => setQuestion(q)}>{q}<Icon name="arrow" size={14}/></button>)}</div>{busy && <div className="loading" role="status">Menghasilkan query dan membaca warehouse…</div>}{result && <Panel title="Hasil query" detail={`${result.rows.length} baris`}><details><summary>Lihat SQL yang dijalankan</summary><pre>{result.sql}</pre></details>{result.rows.length ? <div className="table-scroll" tabIndex={0}><table><thead><tr>{result.columns.map(c => <th key={c}>{c}</th>)}</tr></thead><tbody>{result.rows.map((row, i) => <tr key={i}>{result.columns.map(c => <td key={c}>{String(row[c] ?? '-')}</td>)}</tr>)}</tbody></table></div> : <Empty title="Query berhasil, tidak ada hasil"/>}</Panel>}</>;
}

function App() {
  const [data, setData] = useState(EMPTY);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState('');
  const [notice, setNotice] = useState('');
  const [dismissedError, setDismissedError] = useState('');
  const [refreshStartedAt, setRefreshStartedAt] = useState(null);
  const [view, setView] = useState(location.hash.slice(1) || 'overview');
  const [menu, setMenu] = useState(false);
  const [query, setQuery] = useState('');
  const [days, setDays] = useState(14);
  const [online, setOnline] = useState(true);
  // Shared by the price and weather views so switching tabs no longer resets the filters.
  const [filters, setFilters] = useState(readFilters);
  const firstWrite = useRef(true);
  useEffect(() => {
    // Only persist a non-default selection, so the console URL stays clean on first open.
    const params = new URLSearchParams(location.search);
    const set = (key, value) => value ? params.set(key, value) : params.delete(key);
    set('wilayah', filters.region);
    set('komoditas', filters.commodity);
    set('rentang', filters.days === 90 ? '' : String(filters.days));
    const query = params.toString();
    const url = `${location.pathname}${query ? `?${query}` : ''}${location.hash}`;
    if (`${location.pathname}${location.search}${location.hash}` === url) { firstWrite.current = false; return; }
    // The first write replaces the entry; later filter changes add one so Back
    // restores the previous selection instead of leaving the console.
    if (firstWrite.current) history.replaceState(null, '', url);
    else history.pushState(null, '', url);
    firstWrite.current = false;
  }, [filters]);
  useEffect(() => {
    const sync = () => setFilters(readFilters());
    window.addEventListener('popstate', sync);
    return () => window.removeEventListener('popstate', sync);
  }, []);
  useEffect(() => {
    let alive = true;
    let loaded = null;
    const controller = new AbortController();
    let inFlight = false;
    async function load(first = false) {
      if (inFlight) return;
      inFlight = true;
      try {
        // Poll a tiny status first; the ~6 MB snapshot is re-read only when it changed.
        const status = await request('/api/version', { signal: controller.signal });
        const changed = !loaded || loaded.generated_at !== status.generated_at;
        let result = loaded;
        if (first || changed) {
          result = await request('/api/dashboard', { signal: controller.signal });
          loaded = result;
        }
        if (alive) {
          setData({ ...EMPTY, ...result, refresh: status.refresh, ai_available: status.ai_available });
          setError('');
          setOnline(true);
        }
      } catch (e) {
        if (alive && e.name !== 'AbortError') {
          setOnline(false);
          setError('Koneksi ke server terputus. Data terakhir tetap ditampilkan.');
        }
      } finally {
        inFlight = false;
        if (alive) setLoading(false);
      }
    }
    load(true);
    const timer = setInterval(() => load(false), 15000);
    return () => { alive = false; controller.abort(); clearInterval(timer); };
  }, []);
  useEffect(() => { const change = () => setView(location.hash.slice(1) || 'overview'); window.addEventListener('hashchange', change); return () => window.removeEventListener('hashchange', change); }, []);
  useEffect(() => {
    if (!menu) return;
    const sidebar = document.querySelector('.sidebar');
    const controls = [...sidebar.querySelectorAll('a, button')].filter(el => el.getClientRects().length);
    controls[0]?.focus();
    const keydown = e => {
      if (e.key === 'Escape') { setMenu(false); document.getElementById('menu-toggle')?.focus(); }
      if (e.key === 'Tab') {
        const first = controls[0], last = controls.at(-1);
        if (e.shiftKey && document.activeElement === first) { e.preventDefault(); last?.focus(); }
        else if (!e.shiftKey && document.activeElement === last) { e.preventDefault(); first?.focus(); }
      }
    };
    window.addEventListener('keydown', keydown);
    return () => window.removeEventListener('keydown', keydown);
  }, [menu]);
  useEffect(() => {
    if (!refreshStartedAt || data.refresh.running) return;
    setNotice(data.refresh.last_error
      ? data.refresh.last_error
      : `Pembaruan selesai. Data terbaru s.d. ${data.coverage?.latest_date ? longDate(data.coverage.latest_date) : 'sekarang'}.`);
    setRefreshStartedAt(null);
  }, [data.refresh.running, data.refresh.last_error, data.coverage, refreshStartedAt]);
  useEffect(() => {
    if (!data.refresh.last_error) setDismissedError('');
  }, [data.refresh.last_error]);
  const latest = data.prices.at(-1)?.observation_date;
  const selectedView = NAV.find(item => item[0] === view) || NAV[0];
  const liveRows = useMemo(() => data.prices.filter(r => r.price_source !== 'SEED'), [data.prices]);
  async function refresh() {
    try {
      await request('/api/refresh', { method: 'POST' });
      setNotice('Pembaruan sedang berjalan. Data baru muncul otomatis.');
      setRefreshStartedAt(Date.now());
      setData(d => ({ ...d, refresh: { ...d.refresh, running: true } }));
    } catch (e) { setNotice(e.message); }
  }
  async function retry() {
    setLoading(true);
    try {
      const result = await request('/api/dashboard');
      setData({ ...EMPTY, ...result });
      setOnline(true);
      setError('');
    } catch {
      setOnline(false);
      setError('Koneksi ke server terputus. Data terakhir tetap ditampilkan.');
    } finally {
      setLoading(false);
    }
  }
  const refreshError = data.refresh.last_error && data.refresh.last_error !== dismissedError ? data.refresh.last_error : '';
  return <div className="app-shell"><a className="skip-link" href="#content">Lewati navigasi</a>{menu && <button className="menu-backdrop" aria-label="Tutup navigasi" onClick={() => setMenu(false)}/>}<aside className={`sidebar ${menu ? 'open' : ''}`} aria-label="Navigasi utama"><div className="brand"><a className="brand-link" href="/" aria-label="NusaPulse, kembali ke beranda"><BrandMark size={30}/><span className="brand-name">NusaPulse<span className="brand-dot">.</span></span></a><small>MONITOR PANGAN INDONESIA</small><button className="icon-button close-menu" aria-label="Tutup navigasi" onClick={() => { setMenu(false); document.getElementById('menu-toggle')?.focus(); }}><Icon name="close"/></button></div><nav>{NAV.map(([id, label, icon]) => <a href={`#${id}`} key={id} className={selectedView[0] === id ? 'selected' : ''} aria-current={selectedView[0] === id ? 'page' : undefined} onClick={() => { setView(id); setMenu(false); }}><Icon name={icon}/><span>{label}</span></a>)}</nav><div className="sidebar-bottom"><div className="briefing"><span className="briefing-label">CATATAN DATA</span><p>Harga bercerita.<br/>Periksa konteksnya.</p><small>Korelasi cuaca tidak selalu menjelaskan perubahan harga.</small><svg width="150" height="44" viewBox="0 0 150 44" aria-hidden="true"><path d="m0 31 22-2 12 4 15-17 13 5 17-16 13 14 18-5 12 7 28-6" fill="none" stroke="currentColor" strokeWidth="1.5"/></svg></div><div className="sidebar-foot"><span>Warehouse lokal</span><span className={`connection-dot ${online ? '' : 'offline'}`}/> <span>{online ? (data.prices.length ? 'Terhubung' : 'Menunggu data') : 'Koneksi terputus'}</span></div></div></aside>
  <div className="workspace"><header className="topbar"><div className="topbar-left"><button id="menu-toggle" className="icon-button menu-toggle" aria-label="Buka navigasi" aria-expanded={menu} onClick={() => setMenu(!menu)}><Icon name="menu"/></button><span>Data publik / <b>{selectedView[1]}</b></span></div><div className="topbar-right"><span className="last-updated">{latest ? `Data s.d. ${shortDate(latest)}` : 'Belum ada observasi'}</span><span className="divider"/><span className="workspace-label"><span className="workspace-avatar"><BrandMark size={22}/></span><span>NusaPulse<small>Ruang analisis</small></span></span></div></header>
  <main id="content"><div className="page-heading"><div><p className="eyebrow">PANGAN, DALAM KONTEKS</p><h1>{selectedView[1]}</h1><p>{({ overview: 'Pantau pergerakan harga. Temukan perubahan yang perlu diperiksa.', prices: 'Harga riil per komoditas, wilayah, dan tanggal pengamatan.', weather: 'Bandingkan estimasi cuaca dan cari hubungan dengan harga.', insights: 'Hipotesis penyebab anomali, lengkap dengan batasannya.', sources: 'Asal, cakupan, dan keterbatasan setiap sumber.', ask: 'Tanyakan data dalam bahasa sehari-hari. Periksa query-nya.' })[selectedView[0]]}</p></div><button className="secondary refresh-button" disabled={data.refresh.running} onClick={refresh}><Icon name="refresh"/>{data.refresh.running ? 'Memperbarui…' : 'Perbarui data'}</button></div>
  {(notice || refreshError) && <div className="notice" role="status"><p>{refreshError || notice}</p><button className="icon-button" aria-label="Tutup pemberitahuan" onClick={() => { setNotice(''); if (refreshError) setDismissedError(refreshError); }}><Icon name="close" size={16}/></button></div>}
  {data.prices.some(r => r.price_source === 'SEED') && <div className="notice"><p>Data demonstrasi ditemukan dan dikeluarkan dari visualisasi live. Jalankan pembaruan untuk mengambil data riil.</p></div>}
  {error && <div className="error" role="alert"><span>{error}</span><button className="small-button" onClick={retry}>Coba lagi</button></div>}
  {loading ? <div className="loading" role="status"><span className="spinner"/>Membaca snapshot warehouse…</div> : selectedView[0] === 'sources' ? <Sources data={data}/> : selectedView[0] === 'ask' ? <Ask available={data.ai_available}/> : !liveRows.length ? <Empty title="Belum ada data live">Klik Perbarui data. Data sintetis tidak ditampilkan sebagai fakta.</Empty> : selectedView[0] === 'overview' ? <Overview rows={liveRows} data={data} query={query} setQuery={setQuery} days={days} setDays={setDays}/> : selectedView[0] === 'prices' ? <Prices rows={liveRows} data={data} filters={filters} setFilters={setFilters}/> : selectedView[0] === 'weather' ? <Trends rows={liveRows} data={data} weatherMode filters={filters} setFilters={setFilters}/> : <Insights events={data.events} onOpenPair={row => { setFilters(f => ({ ...f, region: row.regency_bps_code, commodity: String(row.commodity_id) })); location.hash = 'prices'; }}/>}
  <footer className="page-footer"><span>PIHPS (agregator) · BMKG · Open-Meteo · NASA POWER</span><span>Refresh 06.30 WIB saat server aktif · {data.refresh.last_success ? `berhasil ${shortDate(data.refresh.last_success)}` : 'belum ada refresh tercatat'}</span></footer></main></div></div>;
}

createRoot(document.getElementById('root')).render(<App/>);
