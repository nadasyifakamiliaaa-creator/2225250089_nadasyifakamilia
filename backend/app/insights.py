"""Bahan untuk asisten AI dasbor guru: ringkasan data kelas yang ANONIM + teks prompt.

Etika (keputusan peneliti, Pertemuan ke-11): AI hanya dipakai guru/peneliti. Yang dikirim ke
Gemini hanya angka gabungan kelas dan teks penjelasan siswa — tanpa kode siswa, kode kelas,
nama kelas, maupun waktu. Lihat docs/10-asisten-ai.md.
"""

import json
from collections import Counter, defaultdict
from functools import cache
from pathlib import Path
from statistics import mean

from sqlmodel import Session, select

from backend.app.labels import ERROR_NAMES, UNSPECIFIC_CODES, subtopic_titles
from backend.app.models import (
    Attempt,
    Classroom,
    EffortRating,
    QuizResult,
    SelfExplanation,
    Student,
    SubtopicProgress,
)

STEP_NAMES = {
    "understand": "Pahami (apa yang ditanyakan)",
    "select": "Pilah (memilih data)",
    "n": "menghitung banyak data",
    "sum": "menjumlahkan data",
    "divide": "membagi (rata-rata)",
    "interpret": "Maknai (menafsirkan hasil)",
    "choice": "soal pilihan ganda/penalaran",
    "answer": "jawaban akhir",
}

MAX_EXPLANATIONS = 80
MAX_EXPLANATION_CHARS = 300

# Diisi dari ringkasan Rigorous Mathematical Thinking (RMT) dari dosen — tugas Pertemuan ke-11
# nomor 7–8. Dipakai oleh asisten guru, petunjuk "Tanya AI", dan chatbot Asisten RataKu.
RMT_GUIDANCE = """\
- Berorientasi pada proses berpikir mendalam (rigor), bukan hafalan mekanis atau sekadar jawaban akhir.
- Belajar terjadi lewat mediasi: bimbingan aktif, alat simbolik (tabel, diagram, simbol, rumus), dan \
aktivitas terstruktur di zona perkembangan proksimal (ZPD) siswa, dengan petunjuk bertahap dan \
asesmen dinamis (uji – mediasi – uji ulang).
- Bangun pemahaman dari intuisi sehari-hari menuju konsep ilmiah yang sistematis melalui analisis \
tugas (memahami struktur masalah), perencanaan tindakan (menyusun strategi langkah), dan refleksi \
(mengevaluasi strategi sendiri).
- Pengalaman belajar ter-mediasi (MLE): intensionalitas & resiprositas (arahkan fokus dengan sengaja), \
transendensi (kaitkan ke prinsip umum), dan meaningfulness (makna di balik setiap langkah).
- Latih fungsi kognitif pada 3 fase: Input (ketelitian membaca & mengumpulkan data), Elaborasi \
(sebab-akibat, bagian-keseluruhan, penalaran hipotetis & induktif-deduktif), dan Output (menyampaikan \
hasil secara presisi dan sistematis, menghindari asal tebak).
- Dorong konsep dasar yang saling terhubung, berbagai bentuk representasi, dan keteraturan berpikir \
(fokus tajam, definisi jelas, langkah tepat)."""
# Sumber: pedoman Rigorous Mathematical Thinking (RMT) yang diberikan pengembang
# (tugas Pertemuan ke-11 nomor 7–8). Perbarui bila ringkasan dosen memuat hal lain.

SYSTEM_PROMPT = """Kamu adalah asisten pedagogis untuk guru matematika SMP di Indonesia \
yang memakai aplikasi RataKu (materi rata-rata/mean, Kurikulum Merdeka Fase D).
Prinsip aplikasi:
- Teori beban kognitif: kurangi beban ekstrinsik, kelola beban intrinsik dengan langkah bertahap \
(banyak data → jumlah → bagi → maknai), dorong beban germane (contoh-dikerjakan, penjelasan diri).
- Literasi matematika PISA 2022: Pahami → Pilah → Hitung → Maknai.
{rmt}
Aturan menjawab:
- Bahasa Indonesia baku, ringkas, ditujukan kepada guru.
- Simpulkan HANYA dari data yang diberikan. Jika datanya sedikit (mis. kurang dari 5 siswa \
atau kurang dari 20 jawaban), katakan bahwa kesimpulan masih sementara.
- Jangan menebak atau menyebut identitas siswa.
- Ini saran untuk membantu guru memutuskan, bukan penilaian akhir terhadap siswa.
- Teks biasa tanpa Markdown (tanpa #, *, atau tabel). Tulis judul bagian dalam satu baris \
diakhiri titik dua, lalu poin-poin yang diawali "- ".
- Paling banyak 350 kata."""


def system_prompt() -> str:
    rmt = (
        "- Model pembelajaran Rigorous Mathematical Thinking (RMT), ringkasan:\n" + RMT_GUIDANCE
        if RMT_GUIDANCE.strip()
        else ""
    )
    return SYSTEM_PROMPT.format(rmt=rmt)


@cache
def item_prompts(frontend_dir: Path) -> dict[str, str]:
    """Teks soal latihan & kuis menurut id (angka soal cerita diganti teks tampilannya)."""
    prompts: dict[str, str] = {}
    for name in ("practice.json", "quiz.json", "readiness.json"):
        path = frontend_dir / "content" / "mean" / "items" / name
        if not path.is_file():
            continue
        for item in json.loads(path.read_text(encoding="utf-8")):
            text = item["prompt"]
            for key, selectable in item.get("selectables", {}).items():
                text = text.replace(f"[[{key}]]", selectable["display"])
            prompts[item["id"]] = text
    return prompts


def _student_ids(session: Session, classroom: Classroom) -> list[int]:
    return list(session.exec(select(Student.id).where(Student.classroom_id == classroom.id)))


def _rows(session: Session, table, ids: list[int]):
    if not ids:
        return []
    return list(session.exec(select(table).where(table.student_id.in_(ids))))


def class_snapshot(session: Session, classroom: Classroom, frontend_dir: Path) -> dict:
    """Angka gabungan satu kelas, tanpa identitas apa pun."""
    titles = subtopic_titles(frontend_dir)
    ids = _student_ids(session, classroom)
    attempts = _rows(session, Attempt, ids)

    accuracy: dict[tuple[str, str], list[int]] = defaultdict(lambda: [0, 0])
    errors: Counter = Counter()
    for row in attempts:
        if row.context == "lesson" and row.attempt_no == 1 and not row.revealed:
            key = (row.subtopic_id or "-", row.step)
            accuracy[key][0] += row.is_correct
            accuracy[key][1] += 1
        if row.error_code and row.error_code not in UNSPECIFIC_CODES:
            errors[row.error_code] += 1

    quizzes = _rows(session, QuizResult, ids)
    best: dict[int, int] = {}
    for row in quizzes:
        best[row.student_id] = max(best.get(row.student_id, 0), row.percent)

    efforts = _rows(session, EffortRating, ids)
    paas: dict[str, list[int]] = defaultdict(list)
    leppink: dict[str, list[int]] = defaultdict(list)
    leppink_students: set[int] = set()
    for row in efforts:
        if row.scale == "paas" and row.subtopic_id:
            paas[row.subtopic_id].append(row.value)
        elif row.scale == "leppink" and row.dimension:
            leppink[row.dimension].append(row.value)
            leppink_students.add(row.student_id)

    done = Counter(
        row.subtopic_id for row in _rows(session, SubtopicProgress, ids) if row.status == "done"
    )

    return {
        "jumlah_siswa": len(ids),
        "jumlah_jawaban_tercatat": len(attempts),
        "bagian_selesai": [
            {"bagian": titles.get(sid, sid), "siswa_selesai": done.get(sid, 0)} for sid in titles
        ],
        "ketepatan_percobaan_pertama": [
            {
                "bagian": titles.get(subtopic, subtopic),
                "langkah": STEP_NAMES.get(step, step),
                "benar": correct,
                "jumlah": total,
                "persen": round(correct / total * 100),
            }
            for (subtopic, step), (correct, total) in sorted(accuracy.items())
        ],
        "jenis_kesalahan": [
            {"jenis": ERROR_NAMES.get(code, code), "kode": code, "jumlah": count}
            for code, count in errors.most_common()
        ],
        "kuis": {
            "siswa_mengerjakan": len(best),
            "rata_rata_skor_terbaik_persen": round(mean(best.values())) if best else None,
        },
        "usaha_mental_paas_skala_1_sampai_9": [
            {
                "bagian": titles.get(sid, sid),
                "rata_rata": round(mean(v), 1),
                "jumlah_jawaban": len(v),
            }
            for sid, v in sorted(paas.items())
        ],
        "beban_kognitif_leppink_skala_0_sampai_10": {
            "jumlah_siswa": len(leppink_students),
            **{dim: round(mean(v), 1) for dim, v in sorted(leppink.items())},
        },
    }


def class_analysis_prompt(snapshot: dict) -> str:
    return (
        "Berikut data gabungan satu kelas dari aplikasi RataKu (tanpa identitas siswa). "
        "Keterangan: IL = beban intrinsik, EL = beban ekstrinsik, GL = beban germane.\n\n"
        f"{json.dumps(snapshot, ensure_ascii=False, indent=1)}\n\n"
        "Susun analisis dengan bagian berikut:\n"
        "Ringkasan: (2–3 kalimat)\n"
        "Kesulitan utama: (paling banyak 3 poin; sebutkan bagian materi dan langkah)\n"
        "Kemungkinan penyebab: (kaitkan dengan beban kognitif atau tahap literasi)\n"
        "Saran tindak lanjut di kelas: (3–4 poin konkret, mis. bagian aplikasi yang perlu "
        "diulang, contoh yang perlu dibahas bersama, pertanyaan yang bisa diajukan guru)\n"
        "Catatan data: (keterbatasan data, bila ada)"
    )


def explanation_samples(session: Session, classroom: Classroom, frontend_dir: Path) -> list[dict]:
    """Penjelasan siswa dikelompokkan per soal — teks saja, tanpa kode siswa atau waktu."""
    prompts = item_prompts(frontend_dir)
    rows = sorted(
        _rows(session, SelfExplanation, _student_ids(session, classroom)),
        key=lambda row: row.created_at,
        reverse=True,
    )[:MAX_EXPLANATIONS]
    grouped: dict[str, list[str]] = defaultdict(list)
    for row in rows:
        grouped[row.item_id].append(row.text.strip()[:MAX_EXPLANATION_CHARS])
    return [
        {"soal": prompts.get(item_id, item_id), "penjelasan_siswa": texts}
        for item_id, texts in sorted(grouped.items())
    ]


def explanations_prompt(samples: list[dict]) -> str:
    return (
        "Berikut penjelasan tertulis siswa SMP (dengan kata-kata mereka sendiri) untuk pertanyaan "
        "alasan di aplikasi RataKu. Identitas siswa sudah dihapus.\n\n"
        f"{json.dumps(samples, ensure_ascii=False, indent=1)}\n\n"
        "Untuk setiap soal, kelompokkan penjelasan menjadi: paham konsep (menjelaskan makna "
        "rata-rata/bagi sama rata), paham prosedur saja (hanya menyebut langkah hitung), dan "
        "miskonsepsi (sebutkan miskonsepsinya). Sebutkan perkiraan jumlah di tiap kelompok.\n"
        "Lalu tulis bagian:\n"
        "Miskonsepsi yang perlu dibahas: (paling banyak 3 poin, kutip singkat contoh kalimat siswa "
        "tanpa identitas)\n"
        "Saran tindak lanjut: (2–3 poin konkret untuk guru)"
    )
