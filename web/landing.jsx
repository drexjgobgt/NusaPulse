import React, { useEffect, useState } from 'react';
import { createRoot } from 'react-dom/client';
import './landing.css';

const SOURCES = [
  ['PIHPS', 'Harga eceran harian', 'Lewat agregator harga-pangan.fly.dev, bukan feed langsung Bank Indonesia.'],
  ['Open-Meteo', 'Curah hujan historis', 'Estimasi model grid, bukan pengukuran stasiun lokal.'],
  ['NASA POWER', 'Pembanding cuaca', 'Estimasi grid GEOS/POWER dengan resolusi berbeda.'],
  ['BMKG', 'Prakiraan beberapa hari', 'Dipakai sebagai prakiraan, tidak menggantikan cuaca masa lalu.'],
];

const rupiah = value => value == null
  ? 'Tidak tersedia'
  : `Rp ${new Intl.NumberFormat('id-ID', { maximumFractionDigits: 0 }).format(value)}`;

const shortDate = value => value
  ? new Date(`${String(value).slice(0, 10)}T12:00:00`).toLocaleDateString('id-ID', { day: '2-digit', month: 'short', year: 'numeric' })
  : 'Belum tersedia';

const percent = value => value == null ? 'tanpa pembanding' : `${value > 0 ? '+' : ''}${value.toFixed(1)}% / 7 hari`;

const dateTime = value => value
  ? new Date(value).toLocaleString('id-ID', { day: '2-digit', month: 'short', year: 'numeric', hour: '2-digit', minute: '2-digit' })
  : 'Belum tersedia';

const MARK = (
  <svg viewBox="0 0 64 64" width="30" height="30" aria-hidden="true" focusable="false">
    <path d="M4 33h15l3.4-8 4.6 17 4.6-9H60" fill="none" stroke="currentColor" strokeWidth="5" strokeLinecap="round" strokeLinejoin="round" />
  </svg>
);

function App() {
  const [data, setData] = useState(null);
  const [error, setError] = useState('');

  useEffect(() => {
    let alive = true;
    fetch('/api/summary')
      .then(response => {
        if (!response.ok) throw new Error('ringkasan tidak tersedia');
        return response.json();
      })
      .then(payload => { if (alive) setData(payload); })
      .catch(() => { if (alive) setError('Ringkasan belum bisa dibaca. Konsol tetap dapat dibuka.'); });
    return () => { alive = false; };
  }, []);

  useEffect(() => {
    const reduce = window.matchMedia('(prefers-reduced-motion: reduce)').matches;
    if (reduce) {
      document.querySelectorAll('[data-reveal]').forEach(el => el.classList.add('is-in'));
      return;
    }
    const observer = new IntersectionObserver(entries => {
      entries.forEach(entry => {
        if (entry.isIntersecting) {
          entry.target.classList.add('is-in');
          observer.unobserve(entry.target);
        }
      });
    }, { rootMargin: '0px 0px -12% 0px' });
    document.querySelectorAll('[data-reveal]').forEach(el => observer.observe(el));
    return () => observer.disconnect();
  }, [data]);

  const rows = data?.top ?? [];

  return <>
    <a className="skip-link" href="#atas">Lewati ke konten</a>
    <header className="masthead">
      <a className="wordmark" href="#atas" aria-label="NusaPulse, ke awal halaman">
        {MARK}
        <span>NusaPulse</span>
      </a>
      <nav aria-label="Bagian halaman">
        <a href="#harga">Harga</a>
        <a href="#sumber">Sumber</a>
        <a href="#batasan">Batasan</a>
      </nav>
      <a className="primary" href="/app">Buka konsol</a>
    </header>

    <main id="atas">
      <section className="hero" aria-labelledby="hero-title">
        <h1 id="hero-title">
          <span className="line"><span>Harga naik.</span></span>
          <span className="line"><span>Cek sebabnya.</span></span>
        </h1>
        <p className="hero-lead">
          NusaPulse membandingkan harga eceran harian dari PIHPS dengan curah hujan, lalu menandai
          lonjakan yang perlu diperiksa. Angka yang tidak tersedia ditulis tidak tersedia.
        </p>

        <div className="fragment" data-ui aria-labelledby="fragment-title">
          <div className="fragment-head">
            <div>
              <p className="fragment-title" id="fragment-title">Lonjakan terakhir</p>
              <p className="fragment-sub">
                {data ? `Data s.d. ${shortDate(data.latest_date)} · ringkasan dibuat ${shortDate(data.generated_at)}` : 'Membaca ringkasan warehouse'}
              </p>
            </div>
          </div>

          {error && <p className="fragment-note" role="status">{error}</p>}
          {!error && !data && <p className="fragment-note" role="status">Memuat ringkasan…</p>}
          {!error && data && !rows.length && (
            <p className="fragment-note" role="status">Belum ada anomali tersimpan. Itu bukan berarti harga selalu stabil.</p>
          )}
          {rows.length > 0 && (
            <ul className="fragment-rows">
              {rows.map(row => (
                <li key={`${row.region}-${row.commodity}-${row.date}`}>
                  <span className="fragment-name">{row.commodity}</span>
                  <span className="fragment-region">{row.region} · {shortDate(row.date)}</span>
                  <span className="fragment-price">{rupiah(row.price)}<small>per {row.unit}</small></span>
                  <span className={(row.wow ?? 0) >= 15 ? 'tag flag' : 'tag'}>{percent(row.wow)}</span>
                </li>
              ))}
            </ul>
          )}
          <p className="fragment-foot">
            Sumber: {data?.top?.[0]?.source ?? 'PIHPS'} · {data ? `${data.observations.toLocaleString('id-ID')} observasi dari ${data.regions} wilayah dan ${data.commodities} komoditas` : 'menunggu ringkasan'}.
            Ambang anomali 15% / 7 hari dan z &gt; 2,5. Angka ini data nyata dari warehouse lokal, bukan contoh.
          </p>
        </div>
      </section>

      <section className="photo-band" id="harga" aria-labelledby="photo-title">
        <div className="photo-copy" data-reveal data-part>
          <h2 id="photo-title">Yang dipantau.</h2>
          <p>
            Dua puluh satu komoditas di delapan kabupaten dan kota. Beras, cabai, bawang, telur,
            daging, minyak, dan gula. Harga dicatat per tanggal, per wilayah, per satuan.
          </p>
          <p className="photo-credit">
            Foto: pasar di Jombang, Mojokerto, dan Jakarta. Bukan foto pelanggan NusaPulse.
          </p>
        </div>
        <figure>
          <img src="/photos/pasar-tanjung-anyar-152806.jpg" width="1920" height="1440"
               alt="Karung plastik berisi cabai merah dan hijau di Pasar Tanjung Anyar, Mojokerto" loading="lazy" decoding="async" />
          <figcaption>Cabai di Pasar Tanjung Anyar, Mojokerto.</figcaption>
        </figure>
      </section>

      <section className="cells" aria-labelledby="cells-title">
        <h2 id="cells-title">Bagaimana angkanya dibaca</h2>
        <div className="cell-grid">
          <article className="cell" data-reveal data-part>
            <div className="cell-text">
              <h3>Harga per satuan</h3>
              <p>Setiap baris menyimpan satuannya sendiri. Minyak goreng dilaporkan per kg oleh sumber, dan ditampilkan per kg.</p>
            </div>
            <div className="cell-frag" data-ui>
              <span className="frag-label">Contoh baris</span>
              <strong>Minyak Goreng Curah</strong>
              <span className="frag-num">{rupiah(22000)}<small>per kg</small></span>
            </div>
          </article>

          <article className="cell" data-reveal data-part>
            <div className="cell-text">
              <h3>Cakupan per sumber</h3>
              <p>Tanggal pengambilan terakhir dicatat terpisah dari tanggal observasi. Sumber yang gagal tidak menghapus data lama.</p>
            </div>
            <div className="cell-frag" data-ui>
              <span className="frag-label">Diambil</span>
              <strong>{data ? dateTime(data.generated_at) : 'Belum tersedia'}</strong>
              <span className="frag-num">{data ? `${data.observations.toLocaleString('id-ID')}` : '-'}<small> baris harga</small></span>
            </div>
          </article>

          <article className="cell" data-reveal data-part>
            <div className="cell-text">
              <h3>Anomali, bukan ramalan</h3>
              <p>Perubahan 15% dalam tujuh hari, dan harga di luar rentang 30 hari sebelumnya. Aturan tetap, bukan probabilitas.</p>
            </div>
            <div className="cell-frag" data-ui>
              <span className="frag-label">Terdeteksi</span>
              <strong>{data ? `${data.anomalies}` : '-'}</strong>
              <span className="frag-num">kejadian<small> sepanjang data tersimpan</small></span>
            </div>
          </article>

          <article className="cell" data-reveal data-part>
            <div className="cell-text">
              <h3>Cuaca sebagai pembanding</h3>
              <p>Tiga sumber cuaca disimpan terpisah dan tidak dirata-rata. Korelasi ditampilkan sebagai korelasi, bukan sebab.</p>
            </div>
            <div className="cell-frag" data-ui>
              <span className="frag-label">Sumber cuaca</span>
              <strong>3 sumber</strong>
              <span className="frag-num">Open-Meteo<small> · NASA POWER · BMKG</small></span>
            </div>
          </article>
        </div>
      </section>

      <section className="photo-split">
        <figure>
          <img src="/photos/pagi-pagi-belanja-ke-pasar-legi-citra.jpg" width="1920" height="1440"
               alt="Ember berisi beras putih, beras hitam, dan beras merah di Pasar Legi Citra Niaga, Jombang" loading="lazy" decoding="async" />
          <figcaption>Beras putih, hitam, dan merah di Pasar Legi, Jombang.</figcaption>
        </figure>
        <div className="photo-split-copy" data-reveal data-part>
          <h2>Grade bukan barang sama.</h2>
          <p>
            Beras medium I dan beras super I punya harga berbeda, jadi keduanya disimpan sebagai
            komoditas terpisah. Perbandingan hanya dilakukan pada grade, wilayah, satuan, dan tanggal
            yang sama.
          </p>
          <a className="text-link" href="/app#prices">Lihat perbandingan harga di konsol</a>
        </div>
      </section>

      <section className="wide-photo" aria-labelledby="wide-title">
        <figure>
          <img src="/photos/indonesian-rice-vendor.jpg" width="1920" height="1440"
               alt="Karung beras berbagai jenis dengan papan harga tulisan tangan di Pasar Mandiri Kelapa Gading, Jakarta" loading="lazy" decoding="async" />
        </figure>
        <div className="wide-copy" data-reveal data-part>
          <h2 id="wide-title">Nama di papan harga.</h2>
          <p>
            Setiap karung punya label sendiri: medium, super, bawah, pandan wangi, setra ramos.
            NusaPulse menyimpan perbedaan itu apa adanya, karena mencampurnya menghasilkan
            perbandingan yang tidak berarti.
          </p>
          <p className="wide-credit">Pasar Mandiri Kelapa Gading, Jakarta.</p>
        </div>
      </section>

      <section className="sources" id="sumber" aria-labelledby="sources-title">
        <h2 id="sources-title">Sumber</h2>
        <div className="source-rows">
          {SOURCES.map(([name, role, note]) => (
            <div className="source-row" key={name} data-reveal>
              <span className="source-name">{name}</span>
              <span className="source-role">{role}</span>
              <p className="source-note">{note}</p>
            </div>
          ))}
        </div>
        <p className="source-foot">
          Harga berasal dari satu feed operasional. Tiga sumber cuaca tidak membuat harga terverifikasi
          silang. Foto pasar berlisensi Creative Commons, kredit tercantum di footer.
        </p>
      </section>

      <section className="limits" id="batasan" aria-labelledby="limits-title">
        <div data-reveal data-part>
          <h2 id="limits-title">Batas yang perlu kamu tahu</h2>
        </div>
        <ul>
          <li>Data cuaca adalah estimasi model grid, bukan pengukuran stasiun di tiap kota.</li>
          <li>Penjelasan AI adalah hipotesis dengan referensi berita, bukan bukti kausal.</li>
          <li>Pembaruan harian berjalan selama server aktif pada 06.30 WIB.</li>
          <li>Konsol ini berjalan lokal dan belum punya autentikasi pengguna.</li>
        </ul>
      </section>

      <section className="close" aria-labelledby="close-title">
        <h2 id="close-title">Mulai dari tabelnya.</h2>
        <a className="primary" href="/app">Buka konsol NusaPulse</a>
      </section>
    </main>

    <footer className="site-foot">
      <div className="foot-tile foot-mark">
        <span className="foot-mark-name">NusaPulse</span>
        <span className="foot-mark-mark">{MARK}</span>
      </div>
      <div className="foot-tile">
        <p className="foot-label">Bagian</p>
        <a href="#harga">Harga</a>
        <a href="#sumber">Sumber</a>
        <a href="#batasan">Batasan</a>
        <a href="/app">Konsol</a>
      </div>
      <div className="foot-tile">
        <p className="foot-label">Foto</p>
        <p className="foot-credit">
          “Indonesian rice vendor” oleh Midori, CC BY-SA 3.0.
          “Pagi-pagi Belanja ke Pasar Legi Citra Niaga Jombang-5” oleh Indonesiagood, CC BY 4.0.
          “Pasar Tanjung Anyar 152806” oleh Abdul Hanif Arromy, CC BY 4.0.
          Semua lewat Wikimedia Commons.
        </p>
      </div>
      <div className="foot-tile foot-meta">
        <p className="foot-label">Data</p>
        <p>PIHPS, Open-Meteo, NASA POWER, BMKG</p>
        <p>Diperbarui {data ? shortDate(data.latest_date) : 'belum tersedia'}</p>
      </div>
    </footer>
  </>;
}

createRoot(document.getElementById('landing')).render(<App />);
