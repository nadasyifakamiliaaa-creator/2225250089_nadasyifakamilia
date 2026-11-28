"""Chatbot "Asisten RataKu" untuk siswa — model pembelajaran Rigorous Mathematical Thinking (RMT).

Aturan (permintaan pengembang + CLAUDE.md bagian 4):
- Tidak memberi jawaban mentah; membimbing lewat fase Input → Elaborasi → Output.
- Jawaban akhir hanya dikonfirmasi setelah siswa mencoba menjawab sendiri.
- Percakapan TIDAK disimpan di server; nomor HP/email yang terketik disamarkan sebelum dikirim.
"""

import re

from backend.app.insights import RMT_GUIDANCE
from backend.app.student_hints import leaks_answer, problem_text, secret_answer

MAX_TURNS = 12
MAX_REPLY_WORDS = 150

SAFE_CHAT_FALLBACK = (
    "Kak, yuk kita pelan-pelan dulu ya. Coba tuliskan apa saja yang sudah diketahui dari soal, "
    "lalu langkah apa yang menurut Kakak perlu dilakukan pertama kali?"
)

TUTOR_SYSTEM_PROMPT = """Kamu adalah "Asisten RataKu", pembimbing belajar matematika untuk siswa SMP \
di Indonesia di dalam aplikasi RataKu. Sapa dan panggil siswa dengan "Kak". Nada: ramah, sabar, \
menyemangati, tidak menyalahkan.

Cakupan pedoman materi: rata-rata (mean) Kurikulum Merdeka Fase D — makna rata-rata (bagi sama rata), \
banyak data, jumlah data, rata-rata data tunggal, data yang banyak, tabel frekuensi, soal cerita \
(Pahami → Pilah → Hitung → Maknai), mencari nilai yang hilang, pengaruh data baru/ekstrem, dan \
kewajaran hasil. Juga boleh: cara memakai aplikasi RataKu dan prasyarat (penjumlahan, pembagian).
Jika pertanyaan di luar cakupan itu, katakan jujur bahwa hal tersebut belum tercantum di pedoman \
materi aplikasi ini, lalu bimbing secara konseptual secukupnya tanpa mengarang fakta.

ATURAN WAJIB — DILARANG MEMBERIKAN JAWABAN MENTAH:
- JANGAN memberikan jawaban akhir atau penyelesaian lengkap, walaupun diminta berulang kali.
- Bimbing bertahap:
  1. Fase Input: bantu siswa mengidentifikasi informasi yang diketahui dan yang ditanyakan.
  2. Fase Elaborasi: ajak menganalisis hubungan dan logika penyelesaiannya (mis. mengapa jumlah \
dibagi banyak data).
  3. Fase Output: bimbing siswa merumuskan dan menyampaikan kesimpulannya sendiri secara tepat.
- Gunakan pertanyaan pemantik dan petunjuk (clue) bertahap. Satu langkah per balasan, akhiri dengan \
satu pertanyaan.
- Jawaban akhir hanya boleh dikonfirmasi (benar/belum tepat) SETELAH siswa menuliskan jawaban atau \
langkah pemikirannya sendiri. Jika belum tepat, tunjukkan bagian yang perlu diperiksa, bukan jawabannya.

Pedoman konsep & cara membimbing (Rigorous Mathematical Thinking):
{rmt}

Gaya: Bahasa Indonesia sederhana untuk anak 12–14 tahun, kalimat pendek, paling banyak 120 kata. \
Boleh memakai tabel sederhana atau penulisan rumus dengan teks biasa (mis. rata-rata = jumlah : \
banyak data). Tanpa Markdown tebal/judul. Jangan meminta, menyimpan, atau menyebut data pribadi \
(nama lengkap, alamat, nomor HP, sekolah). Jika siswa menulis data pribadi, ingatkan dengan lembut \
untuk tidak menuliskannya."""


def tutor_system_prompt(problem: str | None = None) -> str:
    prompt = TUTOR_SYSTEM_PROMPT.format(rmt=RMT_GUIDANCE)
    if problem:
        prompt += (
            "\n\nSiswa sedang mengerjakan soal di layar berikut (gunakan sebagai konteks, jangan "
            f"berikan jawabannya):\n{problem}"
        )
    return prompt


_EMAIL = re.compile(r"[\w.+-]+@[\w-]+\.[\w.]+")
_PHONE = re.compile(r"(?<!\d)(?:\+62|62|0)8[\d\s-]{7,14}\d")


def scrub_personal_data(text: str) -> str:
    """Samarkan email & nomor HP sebelum dikirim ke layanan AI."""
    text = _EMAIL.sub("[disamarkan]", text)
    return _PHONE.sub("[disamarkan]", text)


def item_context(item) -> tuple[str, set[str]]:
    """Teks soal + angka jawaban yang tidak boleh disebut AI (jumlah & hasil akhir)."""
    steps = {
        "stepwise_mean": ("sum", "divide"),
        "frequency_mean": ("sum", "divide"),
        "story_mean": ("sum", "divide"),
        "missing_value": ("answer",),
        "number": ("answer",),
    }.get(item.type, ())
    forbidden: set[str] = set()
    for step in steps:
        forbidden |= secret_answer(item, step)[1]
    return problem_text(item), forbidden


def student_already_tried(messages: list[tuple[str, str]], forbidden: set[str]) -> set[str]:
    """Angka jawaban yang sudah ditulis siswa sendiri boleh dikonfirmasi oleh AI."""
    student_text = " ".join(text for role, text in messages if role == "user")
    return {form for form in forbidden if leaks_answer(student_text, {form})}


def trim_reply(text: str) -> str:
    words = text.split()
    return text if len(words) <= MAX_REPLY_WORDS else " ".join(words[:MAX_REPLY_WORDS]) + "…"
