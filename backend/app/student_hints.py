"""Petunjuk AI untuk siswa: prompt tutor + penjaga agar AI tidak membocorkan jawaban.

Aturan pedagogis (CLAUDE.md bagian 4): siswa mencoba dulu; AI hanya memberi satu petunjuk
dan satu pertanyaan pemandu, bukan jawaban. Yang dikirim ke Gemini: teks soal, langkah yang
dikerjakan, jawaban siswa, dan jenis kesalahannya — tanpa kode siswa atau kode kelas.
"""

import json
import re
from functools import cache
from pathlib import Path

from pydantic import TypeAdapter

from backend.app.insights import RMT_GUIDANCE, STEP_NAMES
from backend.app.labels import ERROR_NAMES
from tools.content_schema import Item

MAX_HINT_WORDS = 50

SAFE_FALLBACK = (
    "Coba baca lagi petunjuk di atas dan kerjakan langkahnya pelan-pelan, satu per satu. "
    "Bagian mana dari langkah ini yang menurutmu belum tepat?"
)

STUDENT_SYSTEM_PROMPT = """Kamu adalah tutor matematika yang sabar untuk siswa SMP di Indonesia \
(aplikasi RataKu, materi rata-rata). Siswa baru saja menjawab satu langkah dengan belum tepat.
Aturan WAJIB:
- JANGAN menyebutkan jawaban benar langkah ini dan JANGAN mengerjakan hitungannya sampai selesai.
- Beri SATU petunjuk singkat yang berbeda dari petunjuk yang sudah dilihat siswa, lalu akhiri \
dengan SATU pertanyaan pemandu agar siswa menemukan sendiri kesalahannya.
- Fokus hanya pada langkah yang sedang dikerjakan. Ikuti alur Pahami → Pilah → Hitung → Maknai.
- Bahasa Indonesia sederhana untuk anak 12–14 tahun, ramah, tidak menyalahkan \
(pakai "belum tepat", bukan "salah!"). Paling banyak 50 kata. Teks biasa tanpa Markdown.
- Hanya bahas soal ini. Jangan menanyakan atau menyebut data pribadi.
{rmt}"""


def student_system_prompt() -> str:
    rmt = (
        "- Terapkan prinsip Rigorous Mathematical Thinking (RMT) berikut:\n" + RMT_GUIDANCE
        if RMT_GUIDANCE.strip()
        else ""
    )
    return STUDENT_SYSTEM_PROMPT.format(rmt=rmt)


@cache
def practice_items(frontend_dir: Path) -> dict[str, object]:
    """Soal latihan & cek kesiapan (bukan kuis — selama kuis tidak ada bantuan)."""
    adapter = TypeAdapter(list[Item])
    items: dict[str, object] = {}
    for name in ("practice.json", "readiness.json"):
        path = frontend_dir / "content" / "mean" / "items" / name
        if path.is_file():
            for item in adapter.validate_python(json.loads(path.read_text(encoding="utf-8"))):
                items[item.id] = item
    return items


def _fmt(value: float, decimals: int) -> str:
    """80.50 → "80.5", 80.0 → "80", 10 → "10" (nol hanya dibuang di belakang koma)."""
    text = f"{round(value, decimals):.{decimals}f}"
    if "." in text:
        text = text.rstrip("0").rstrip(".")
    return text


def _numbers_in(text: str) -> set[str]:
    return {n.replace(".", ",") for n in re.findall(r"\d+(?:[.,]\d+)?", text)}


def problem_text(item) -> str:
    text = item.prompt_text()
    table = getattr(item, "table", None)
    if table:
        rows = "; ".join(f"nilai {_fmt(r.x, 2)} sebanyak {r.f}" for r in table)
        text += f" (Tabel: {rows})"
    return text


def secret_answer(item, step: str) -> tuple[str, set[str]]:
    """Jawaban benar langkah ini (untuk AI, dirahasiakan) + bentuk angka yang dilarang muncul."""
    if step in ("n", "sum", "divide", "answer"):
        value = item.key()[step]
        decimals = item.decimals if item.decimals is not None else 2
        forms = {_fmt(value, d) for d in range(0, max(decimals, 2) + 1)}
        forms |= {f.replace(".", ",") for f in forms}  # gaya Indonesia: 4,5
        # Jika angkanya memang tertulis di soal (mis. data bernilai sama), tidak bisa dilarang.
        allowed = _numbers_in(problem_text(item))
        forbidden = {f for f in forms if f.replace(".", ",") not in allowed}
        return _fmt(value, decimals).replace(".", ","), forbidden
    if step == "select":
        data = [s.display for s in item.selectables.values() if s.relevant]
        return "data yang dipakai: " + ", ".join(data), set()
    options = {
        "understand": getattr(item, "understand", None),
        "interpret": getattr(item, "interpret", None),
    }.get(step)
    choices = options.options if options else getattr(item, "options", None) or []
    correct = next((o.text for o in choices if o.correct), "")
    return f"pilihan yang benar: {correct}", set()


def hint_prompt(item, step: str, answer: str, error_code: str | None, shown_hint: str) -> str:
    secret, _ = secret_answer(item, step)
    lines = [
        f"Soal: {problem_text(item)}",
        f"Langkah yang sedang dikerjakan: {STEP_NAMES.get(step, step)}",
        f"Jawaban siswa (belum tepat): {answer or '(kosong)'}",
    ]
    if error_code and error_code in ERROR_NAMES:
        lines.append(f"Jenis kesalahan yang terdeteksi: {ERROR_NAMES[error_code]}")
    if shown_hint:
        lines.append(f"Petunjuk yang sudah dilihat siswa: {shown_hint}")
    lines.append(f"RAHASIA, jangan disebutkan kepada siswa: {secret}")
    lines.append("Tulis petunjukmu sekarang.")
    return "\n".join(lines)


def leaks_answer(reply: str, forbidden: set[str]) -> bool:
    for form in forbidden:
        pattern = rf"(?<![\d.,]){re.escape(form)}(?![\d]|[.,]\d)"
        if re.search(pattern, reply):
            return True
    return False


def trim_words(text: str, limit: int = MAX_HINT_WORDS + 20) -> str:
    words = text.split()
    return text if len(words) <= limit else " ".join(words[:limit]) + "…"
