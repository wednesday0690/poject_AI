// Chatbot: pertanyaan -> server -> database (konteks) -> Ollama -> jawaban.
const Ollama = (() => {
  const $ = id => document.getElementById(id);
  function tambah(teks, kelas){
    const d = document.createElement('div'); d.className = 'm ' + kelas; d.textContent = teks;
    $('log').appendChild(d); $('log').scrollTop = $('log').scrollHeight; return d;
  }
  function init(){
    $('chatForm').onsubmit = async e => {
      e.preventDefault();
      const q = $('q').value.trim(); if (!q) return;
      tambah(q, 'u'); $('q').value = '';
      const tunggu = tambah('Mengetik…', 'b');
      try {
        const r = await fetch('/api/chat', { method: 'POST',
          headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ message: q }) });
        const d = await r.json(); tunggu.textContent = d.answer || d.error;
      } catch { tunggu.textContent = 'Gagal menghubungi server.'; }
    };
  }
  return { init };
})();
