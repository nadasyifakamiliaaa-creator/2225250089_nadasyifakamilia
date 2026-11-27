# 10 — Asisten AI (DeepSeek) untuk Guru/Peneliti

Tugas Pertemuan ke-11 nomor 5: menambahkan API key DeepSeek agar aplikasi memiliki kecerdasan.

## 1. Keputusan desain

| Keputusan | Alasan |
|---|---|
| **AI hanya dipakai guru/peneliti** di dasbor guru (`/guru`). Siswa tidak berinteraksi dengan AI. | Siswa di bawah umur; jawaban siswa tidak dikirim ke layanan luar saat mereka belajar. Aplikasi siswa tetap 100 % offline-first. |
| **API key hanya di server** (berkas `.env` di laptop, nanti di pengaturan hosting). | Aplikasi siswa di GitHub Pages bisa dibaca siapa saja; key yang ditaruh di sana bisa dicuri dan saldo Anda terkuras. |
| **Data dibuat anonim** sebelum dikirim (`backend/app/insights.py`). | Tanpa kode siswa, kode/nama kelas, atau waktu. |
| **Tanpa dependensi baru**: memakai `urllib` bawaan Python. | Sesuai CLAUDE.md bagian 8. |

## 2. Fitur

| Fitur | Yang dikirim ke DeepSeek | Hasil |
|---|---|---|
| **Analisis kesulitan kelas** | Angka gabungan: ketepatan percobaan pertama per subbab & langkah, jumlah tiap jenis kesalahan, skor kuis rata-rata, rata-rata skala Paas & Leppink | Ringkasan, kesulitan utama, kemungkinan penyebab (beban kognitif / tahap literasi), saran tindak lanjut di kelas |
| **Rangkuman penjelasan siswa** | Teks penjelasan siswa (maks. 80 terbaru, masing-masing ≤ 300 karakter) + teks soalnya | Pengelompokan: paham konsep / paham prosedur / miskonsepsi, plus saran |

Hasil disimpan di basis data (tabel `aireport`) dan ditandai **"Dibuat oleh AI — periksa kembali"**. Batas: 10 permintaan per kelas per jam.

> ⚠️ Jika siswa menulis namanya di kotak penjelasan, nama itu ikut terkirim. Ingatkan siswa untuk tidak menulis nama, dan cantumkan pemrosesan oleh layanan AI (DeepSeek) di **surat persetujuan orang tua** penelitian.

## 3. Cara memasang API key (di laptop)

1. Buat API key di **platform.deepseek.com** → masuk → menu **API Keys** → **Create new API key**. Salin key-nya (hanya ditampilkan sekali). Isi saldo (*Top up*) bila diperlukan — pemakaian API berbayar per token; cek harga terbaru di situs DeepSeek.
2. Di folder proyek, buat berkas baru bernama **`.env`** (tanpa nama depan) berisi satu baris:
   ```
   DEEPSEEK_API_KEY=sk-xxxxxxxxxxxxxxxxxxxxxxxx
   ```
   Berkas `.env` sudah diabaikan Git, jadi **tidak akan ikut terunggah ke GitHub**. Jangan menyalin `.env.example` mentah-mentah untuk laptop (baris `DATABASE_PATH=/data/...` di sana untuk hosting).
3. Jalankan server: `uvicorn backend.app.main:app --reload`, buka `http://localhost:8000/guru`, masuk, lalu pilih **Asisten AI (DeepSeek)**.
4. Jika key salah/saldo habis/offline, dasbor menampilkan pesan yang jelas; data lain tetap aman.

Saat backend nanti di-hosting: isi `DEEPSEEK_API_KEY` di pengaturan *Environment* layanan hosting (bukan di berkas yang di-commit).

## 4. Rigorous Mathematical Thinking (RMT)

Tugas nomor 7–8 (model pembelajaran RMT) **menunggu ringkasan RMT dari dosen**. Setelah ringkasan ditempel ke Claude:
- prinsip RMT dimasukkan ke `RMT_GUIDANCE` di `backend/app/insights.py` (asisten AI memakai sudut pandang RMT), dan
- alur belajar di aplikasi disesuaikan dengan fase-fase RMT pada ringkasan tersebut (perubahan alur belajar dibahas dulu dengan pengembang, CLAUDE.md bagian 8).

## 5. Pengujian

`tests/test_ai.py` (15 tes) memakai klien palsu — tidak ada panggilan internet dan tidak memakai saldo. Tes memastikan: kode siswa/kelas tidak terkirim, hasil AI di-*escape* (aman dari HTML berbahaya), galat DeepSeek (401/402/429/5xx/offline) menjadi pesan yang mudah dipahami, dan batas permintaan berlaku.
