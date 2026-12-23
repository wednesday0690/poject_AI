// Pilih file / kamera, kirim ke server, tampilkan hasil warna.
const Deteksi = (() => {
  const $ = id => document.getElementById(id);
  let blob = null, stream = null;

  function simpan(b, nama){
    blob = b; blob.nama = nama;
    $('preview').src = URL.createObjectURL(b); $('preview').hidden = false;
    $('btnDeteksi').disabled = false;
  }
  function matikanKamera(){
    if (stream) stream.getTracks().forEach(t => t.stop());
    stream = null; $('video').hidden = true; $('btnKamera').textContent = '📷 Buka Kamera';
  }

  async function kamera(){
    if (!stream) {
      try {
        stream = await navigator.mediaDevices.getUserMedia({ video: { facingMode: 'user' } });
      } catch { alert('Kamera tidak bisa dibuka. Beri izin kamera di browser.'); return; }
      $('video').srcObject = stream; $('video').hidden = false;
      $('btnKamera').textContent = '📸 Ambil Foto';
    } else {
      const v = $('video'), c = document.createElement('canvas');
      c.width = v.videoWidth; c.height = v.videoHeight;
      c.getContext('2d').drawImage(v, 0, 0);
      c.toBlob(b => { simpan(b, 'kamera.jpg'); matikanKamera(); }, 'image/jpeg', 0.92);
    }
  }

  async function deteksi(){
    if (!blob) return;
    const fd = new FormData(); fd.append('image', blob, blob.nama || 'foto.jpg');
    $('btnDeteksi').disabled = true; $('btnDeteksi').textContent = 'Memproses…';
    try {
      const r = await fetch('/api/detect', { method: 'POST', body: fd });
      const d = await r.json();
      if (!r.ok) { $('hasil').textContent = d.error; return; }
      $('hasil').innerHTML = WarnaPelangi.bar(d.colors);
      $('info').textContent = `Tersimpan sebagai deteksi #${d.id}. Total bobot 100%: ${d.valid ? 'valid' : 'tidak valid'}. ` +
        (d.method === 'dlib-face' ? 'Area baju dari posisi wajah (dlib).' : 'Area baju: bagian tengah foto.');
      Database.muat();
    } catch { $('hasil').textContent = 'Gagal menghubungi server. Buka lewat http://127.0.0.1:5000'; }
    finally { $('btnDeteksi').disabled = false; $('btnDeteksi').textContent = 'Deteksi Warna'; }
  }

  function init(){
    $('file').onchange = e => { const f = e.target.files[0]; if (f) { matikanKamera(); simpan(f, f.name); } };
    $('btnKamera').onclick = kamera;
    $('btnDeteksi').onclick = deteksi;
  }
  return { init };
})();
