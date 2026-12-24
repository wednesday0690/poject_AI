// Daftar warna + fungsi menampilkan bar warna & titik warna.
const WarnaPelangi = {
  daftar: {
    "Merah":"#e63946","Oranye":"#f77f00","Kuning":"#ffd60a","Hijau Muda":"#9ef01a",
    "Hijau":"#2d9c4a","Tosca":"#1fb8b0","Biru Muda":"#4cc9f0","Biru":"#2f5fd0",
    "Ungu":"#7b3fbf","Magenta":"#c2189f","Pink":"#ff8fb1","Coklat":"#8a5a3b",
    "Hitam":"#1a1a1a","Abu-abu":"#8d8d8d","Putih":"#f5f5f5"
  },
  esc(s){ return String(s).replace(/[&<>"]/g, c => ({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;'}[c])); },
  bar(colors){
    return colors.map(c => `
      <div class="row"><span>${this.esc(c.color)}</span>
      <div class="bar" style="width:${Math.max(c.weight,1.5)}%;background:${c.hex}"></div>
      <b>${c.weight}%</b></div>`).join('');
  },
  titik(colors){
    return colors.map(c => `<span class="sw" style="background:${c.hex}"></span>${this.esc(c.color)} ${c.weight}%`).join(' ');
  }
};
