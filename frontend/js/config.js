// Pengaturan aplikasi. Samakan `version` dengan CACHE_VERSION di sw.js setiap rilis.

// Alamat server RataKu online (Render, lihat render.yaml & docs/09 bagian 2.4).
// Dipakai saat aplikasi dibuka dari GitHub Pages, yang tidak punya server sendiri.
// Jika Render memberi alamat lain, ganti baris ini lalu jalankan tools/release.py.
const PUBLIC_SERVER = 'https://rataku-2225250089.onrender.com';

const onGitHubPages = location.hostname.endsWith('github.io');

export const CONFIG = Object.freeze({
  appName: 'RataKu',
  version: '0.9.2',
  // Aktifkan saat uji coba penelitian (F11): log belajar & skala beban kognitif.
  researchMode: false,
  // Kosong = server yang sama (localhost / hosting backend). Di GitHub Pages → server online.
  apiBase: onGitHubPages ? PUBLIC_SERVER : '',
  // Server online paket gratis "tidur" saat sepi; membangunkannya bisa sampai ±1 menit.
  remoteServer: onGitHubPages,
});
