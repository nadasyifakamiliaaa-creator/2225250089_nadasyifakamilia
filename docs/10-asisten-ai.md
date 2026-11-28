# 10 — Asisten AI (Gemini API) untuk Guru/Peneliti

Tugas Pertemuan ke-11 nomor 5: menambahkan API key agar aplikasi memiliki kecerdasan.
Tugas meminta DeepSeek; **pengembang memutuskan memakai Gemini API dari Google AI Studio (tingkat gratis)** karena DeepSeek mewajibkan isi saldo, sedangkan Gemini punya tingkat gratis tanpa kartu kredit.

## 1. Keputusan desain

| Keputusan | Alasan |
|---|---|
| **AI di dasbor guru** (`/guru`) untuk analisis kelas, dan **petunjuk AI untuk siswa** setelah jawaban belum tepat (bagian 2b). | Siswa di bawah umur; jawaban siswa tidak dikirim ke layanan luar saat mereka belajar. Aplikasi siswa tetap offline-first. Ketentuan Gemini API juga mensyaratkan pengguna API berusia 18 tahun ke atas — di sini penggunanya guru/peneliti. |
| **API key hanya di server** (berkas `.env` di laptop, nanti di pengaturan hosting). | Aplikasi siswa di GitHub Pages bisa dibaca siapa saja; key yang ditaruh di sana bisa dicuri dan kuota Anda dipakai orang lain. |
| **Data dibuat anonim** sebelum dikirim (`backend/app/insights.py`). | Tanpa kode siswa, kode/nama kelas, atau waktu. |
| **Model `gemini-flash-latest`**, cadangan otomatis `gemini-flash-lite-latest` (diatur lewat `GEMINI_MODEL` dan `GEMINI_FALLBACK_MODELS`). | Alias resmi Google yang selalu menunjuk model terbaru, sehingga aplikasi tidak rusak ketika versi lama dihentikan. Model gratis kadang sibuk (galat 503) atau kuotanya habis (429); aplikasi lalu otomatis mencoba model cadangan. |
| **Tanpa dependensi baru**: memakai `urllib` bawaan Python dan REST API `generateContent`. | Sesuai CLAUDE.md bagian 8. |

## 2. Fitur

| Fitur | Yang dikirim ke Gemini | Hasil |
|---|---|---|
| **Analisis kesulitan kelas** | Angka gabungan: ketepatan percobaan pertama per subbab & langkah, jumlah tiap jenis kesalahan, skor kuis rata-rata, rata-rata skala Paas & Leppink | Ringkasan, kesulitan utama, kemungkinan penyebab (beban kognitif / tahap literasi), saran tindak lanjut di kelas |
| **Rangkuman penjelasan siswa** | Teks penjelasan siswa (maks. 80 terbaru, masing-masing ≤ 300 karakter) + teks soalnya | Pengelompokan: paham konsep / paham prosedur / miskonsepsi, plus saran |

Hasil disimpan di basis data (tabel `aireport`) dan ditandai **"Dibuat oleh AI — periksa kembali"**. Aplikasi membatasi 10 permintaan per kelas per jam.

## 2b. Petunjuk AI untuk siswa (ditambahkan atas permintaan pengembang)

Keputusan awal "AI hanya untuk guru" **diubah oleh pengembang**: siswa kini juga bisa meminta petunjuk AI.
Agar tetap sesuai aturan pedagogis (CLAUDE.md bagian 4):

| Aturan | Cara diterapkan |
|---|---|
| Siswa mencoba dulu | Tombol **"Tanya AI"** baru muncul di kartu petunjuk **setelah jawaban belum tepat**. |
| Tidak memberi jawaban | Prompt tutor melarang menyebut jawaban; server memeriksa balasan AI. Bila jawabannya tetap tersebut, AI diminta menulis ulang sekali, lalu diganti petunjuk aman (`backend/app/student_hints.py`). |
| Beban kognitif | Satu petunjuk singkat (≤ 50 kata) + satu pertanyaan pemandu, fokus pada langkah yang sedang dikerjakan (Pahami–Pilah–Hitung–Maknai). Ditampilkan menempel di bawah petunjuk biasa, ditandai "Petunjuk AI … bisa keliru". |
| Tidak berlebihan | Maks. 2 petunjuk AI per langkah. **Tidak ada di kuis.** |
| Kuota gratis | Batas: 20 per siswa per jam, 60 per alamat IP per jam, 500 per hari untuk seluruh server. |
| Data | Dikirim ke Gemini: teks soal, langkah, jawaban siswa, jenis kesalahan. **Tanpa** kode siswa/kelas. Kode kelas hanya dipakai server untuk memastikan siswa terdaftar. |
| Ketersediaan | Hanya untuk siswa yang mengisi kode kelas, saat online, lewat server (`localhost:8000` atau hosting). Di GitHub Pages tombolnya tidak muncul. Matikan dengan `STUDENT_AI=off` di `.env` (mis. kelas kontrol). |

## 2c. Chatbot "Asisten RataKu" untuk siswa (model RMT)

Tombol **Asisten** mengambang di kanan bawah semua halaman siswa (disembunyikan saat **kuis**). Di HP panel tampil penuh; di layar lebar sebagai panel samping. Ada indikator "sedang mengetik", tombol **Bersihkan**, saran pertanyaan, dan sapaan berawalan **"Kak"**.

| Aturan | Cara diterapkan |
|---|---|
| Tidak memberi jawaban mentah | Instruksi sistem (`backend/app/tutor_chat.py`) mewajibkan bimbingan bertahap: **Input** (informasi yang diketahui) → **Elaborasi** (hubungan & logika) → **Output** (siswa merumuskan sendiri), dengan pertanyaan pemantik dan *clue* bertahap. |
| Konfirmasi hanya setelah siswa mencoba | Bila siswa sedang membuka soal, server tahu jumlah & hasil akhirnya. Balasan AI yang menyebut angka itu **sebelum siswa menuliskannya sendiri** diminta ditulis ulang, lalu diganti petunjuk aman bila masih bocor. |
| Pedoman konsep | Pedoman RMT (rigor, mediasi & ZPD, asesmen dinamis, analisis tugas–perencanaan–refleksi, MLE, fungsi kognitif Input/Elaborasi/Output) di `RMT_GUIDANCE` (`backend/app/insights.py`) — dipakai juga oleh "Tanya AI" dan asisten guru. |
| Di luar cakupan | AI wajib mengatakan bahwa topik belum tercantum di pedoman materi, lalu membimbing secara konseptual tanpa mengarang. |
| Privasi | Percakapan **tidak disimpan di server** (hanya di tab browser siswa). Nomor HP & email yang terketik **disamarkan** sebelum dikirim. Pengingat "jangan tulis nama/data pribadi" tampil di bawah kotak pesan. |
| Kuota & keamanan | Lewat server (key tidak pernah di perangkat siswa). Batas 60 pesan per alamat IP per jam + 500 permintaan AI per hari untuk seluruh server. Maks. 12 pesan terakhir & 600 karakter per pesan. |
| Ketersediaan | Butuh server RataKu + internet. Di GitHub Pages / saat offline, panel menjelaskan dengan ramah bahwa Asisten belum bisa dipakai; materi & latihan tetap jalan. Matikan untuk kelas kontrol dengan `STUDENT_AI=off`. |

Model: `gemini-flash-latest` (seri Flash terbaru), cadangan otomatis `gemini-flash-lite-latest`; ubah lewat `GEMINI_MODEL` / `GEMINI_FALLBACK_MODELS` di `.env`.

## 3. Privasi pada tingkat gratis — WAJIB dibaca

Menurut ketentuan Gemini API untuk layanan gratis (*Unpaid Services*), **Google dapat memakai data yang dikirim dan jawabannya untuk meningkatkan produknya, dan peninjau manusia dapat membacanya**. Google juga meminta pengguna tidak mengirim informasi pribadi atau sensitif lewat layanan gratis. Selalu cek ketentuan terbaru di halaman *Gemini API Additional Terms of Service* (ai.google.dev).

Konsekuensi untuk penelitian:
- Aplikasi sudah hanya mengirim data **tanpa identitas**.
- Ingatkan siswa untuk **tidak menulis nama** di kotak penjelasan, karena teks penjelasan dikirim apa adanya.
- Cantumkan di **surat persetujuan orang tua/sekolah** bahwa penjelasan tertulis siswa (tanpa identitas) dapat diproses oleh layanan AI Google.
- Jika komite etik/pembimbing tidak mengizinkan, matikan petunjuk AI siswa dengan `STUDENT_AI=off` dan jangan pakai fitur "Rangkuman penjelasan siswa"; fitur "Analisis kesulitan kelas" hanya mengirim angka gabungan.
- Penggunaan petunjuk AI oleh siswa memengaruhi hasil belajar: untuk penelitian, catat kelas mana yang memakai AI (kelas eksperimen) dan mana yang tidak.

## 4. Cara memasang API key (di laptop)

1. Buka **aistudio.google.com**, masuk dengan akun Google, lalu pilih **Get API key** → **Create API key**. Salin key-nya (bentuknya bisa diawali `AIza…` atau format lain dari Google). Tidak perlu kartu kredit untuk tingkat gratis.
2. Di folder proyek, buat berkas baru bernama **`.env`** berisi satu baris:
   ```
   GEMINI_API_KEY=key-anda-dari-ai-studio
   ```
   Berkas `.env` sudah diabaikan Git, jadi **tidak akan ikut terunggah ke GitHub**. Jangan menyalin `.env.example` mentah-mentah untuk laptop (baris `DATABASE_PATH=/data/...` di sana untuk hosting).
3. Jalankan server: `uvicorn backend.app.main:app --reload`, buka `http://localhost:8000/guru`, masuk, lalu pilih **Asisten AI (Gemini)**.
4. Jika key salah, kuota gratis habis (ada batas per menit dan per hari), atau laptop offline, dasbor menampilkan pesan yang jelas; data lain tetap aman.
5. Jika Google AI Studio menyebut nama model lain, isi `GEMINI_MODEL=<nama-model>` di `.env`.

Fitur AI tidak bisa dipakai dari alamat GitHub Pages (tidak ada server untuk menyimpan key secara rahasia). Saat backend nanti di-hosting, isi `GEMINI_API_KEY` di pengaturan *Environment* layanan hosting.

## 5. Rigorous Mathematical Thinking (RMT)

Pedoman RMT dari pengembang sudah dipasang di `RMT_GUIDANCE` dan dipakai chatbot, "Tanya AI", dan asisten guru. Jika ringkasan dosen memuat hal tambahan:
- prinsip RMT dimasukkan ke `RMT_GUIDANCE` di `backend/app/insights.py` (asisten AI memakai sudut pandang RMT), dan
- alur belajar di aplikasi disesuaikan dengan fase-fase RMT pada ringkasan (perubahan alur belajar dibahas dulu dengan pengembang, CLAUDE.md bagian 8).

## 6. Pengujian

`tests/test_ai.py` memakai klien palsu — tidak ada panggilan internet dan tidak memakai kuota. Tes memastikan: kode siswa/kelas tidak terkirim, key dikirim lewat header (bukan di alamat URL), bagian "thinking" model tidak ditampilkan, hasil AI di-*escape*, galat Gemini (key salah, 403, model tidak ada, kuota habis 429, 5xx, diblokir filter, offline) menjadi pesan yang mudah dipahami, dan batas permintaan berlaku.
