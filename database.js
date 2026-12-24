// Mengambil riwayat deteksi dari database (lewat app.py -> SQLite/PostgreSQL).
const Database = {
  async muat(){
    const el = document.getElementById('riwayat');
    try {
      const data = await (await fetch('/api/history')).json();
      if (!data.length) { el.textContent = 'Belum ada data tersimpan.'; return; }
      el.innerHTML = data.map(x => `
        <div class="hi"><b>#${x.id} ${WarnaPelangi.esc(x.filename)}</b>
        <small>${x.time}</small><br>${WarnaPelangi.titik(x.colors)}</div>`).join('');
    } catch { el.textContent = 'Gagal membaca database. Pastikan python app.py berjalan.'; }
  }
};
