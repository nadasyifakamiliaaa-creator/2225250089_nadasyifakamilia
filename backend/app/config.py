"""Pengaturan aplikasi.

Nilai dapat diubah lewat variabel lingkungan saat deploy (lihat .env.example).
"""

import os
from dataclasses import dataclass, field
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[2]


def load_env_file(path: Path) -> dict[str, str]:
    """Baca berkas .env sederhana (KUNCI=nilai) ke os.environ tanpa menimpa yang sudah ada.

    Dipakai agar rahasia seperti GEMINI_API_KEY cukup ditulis di berkas .env di laptop
    (berkas itu diabaikan Git, jadi tidak pernah ikut terunggah ke GitHub).
    """
    loaded: dict[str, str] = {}
    if not path.is_file():
        return loaded
    for raw in path.read_text(encoding="utf-8").splitlines():
        line = raw.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, value = line.split("=", 1)
        key = key.strip()
        value = value.strip().strip('"').strip("'")
        if key and key not in os.environ:
            os.environ[key] = value
            loaded[key] = value
    return loaded


load_env_file(PROJECT_ROOT / ".env")

APP_VERSION = "0.9.4"


def _split_csv(value: str) -> list[str]:
    return [item.strip() for item in value.split(",") if item.strip()]


# Vercel (server online gratis tanpa kartu kredit, docs/09 bagian 2.4) mengisi VERCEL=1.
# Di sana hanya folder /tmp yang boleh ditulis, dan satu permintaan dibatasi ±60 detik.
ON_VERCEL = os.getenv("VERCEL") == "1"
# Alamat aplikasi siswa di GitHub Pages yang boleh memanggil server online.
GITHUB_PAGES_ORIGIN = "https://nadasyifakamiliaaa-creator.github.io"


@dataclass(frozen=True)
class Settings:
    app_name: str = "RataKu"
    version: str = APP_VERSION
    frontend_dir: Path = field(
        default_factory=lambda: Path(os.getenv("FRONTEND_DIR", PROJECT_ROOT / "frontend"))
    )
    # Berkas SQLite. Saat deploy, arahkan ke penyimpanan permanen (volume/disk), docs/09.
    database_path: Path = field(
        default_factory=lambda: Path(
            os.getenv(
                "DATABASE_PATH",
                "/tmp/rataku.db" if ON_VERCEL else PROJECT_ROOT / "data" / "rataku.db",
            )
        )
    )
    # Domain lain yang boleh memanggil API (frontend di-hosting terpisah, docs/09 opsi C)
    allowed_origins: list[str] = field(
        default_factory=lambda: _split_csv(
            os.getenv("ALLOWED_ORIGINS", GITHUB_PAGES_ORIGIN if ON_VERCEL else "")
        )
    )
    # "auto" = cookie Secure bila diakses lewat HTTPS; "true"/"false" untuk memaksa.
    cookie_secure: str = field(
        default_factory=lambda: os.getenv("COOKIE_SECURE", "true" if ON_VERCEL else "auto")
    )
    # Asisten AI untuk guru/peneliti: Gemini API (Google AI Studio, tingkat gratis).
    # Kosong = fitur AI nonaktif. Lihat docs/10-asisten-ai.md.
    gemini_api_key: str = field(default_factory=lambda: os.getenv("GEMINI_API_KEY", ""))
    # "gemini-flash-latest" = alias Google yang selalu menunjuk model Flash terbaru,
    # agar aplikasi tidak rusak saat versi model lama dihentikan.
    gemini_model: str = field(
        default_factory=lambda: os.getenv("GEMINI_MODEL", "gemini-flash-latest")
    )
    # Model cadangan (dipisah koma) bila model utama sibuk/kuota habis/tidak tersedia.
    gemini_fallback_models: list[str] = field(
        default_factory=lambda: _split_csv(
            os.getenv("GEMINI_FALLBACK_MODELS", "gemini-flash-lite-latest")
        )
    )
    gemini_base_url: str = field(
        default_factory=lambda: os.getenv(
            "GEMINI_BASE_URL", "https://generativelanguage.googleapis.com/v1beta"
        )
    )
    # Batas tunggu jawaban Gemini per model. Di Vercel lebih pendek agar model cadangan
    # masih sempat dicoba sebelum batas ±60 detik per permintaan.
    ai_timeout_seconds: int = field(
        default_factory=lambda: int(os.getenv("AI_TIMEOUT_SECONDS", "25" if ON_VERCEL else "90"))
    )
    # Di belakang proxy Vercel, alamat IP asli siswa ada di header x-real-ip.
    trust_proxy_ip: bool = field(default_factory=lambda: ON_VERCEL)
    # Petunjuk AI untuk siswa (setelah siswa salah menjawab). "off" untuk mematikan,
    # mis. pada kelas kontrol penelitian. Hanya aktif bila GEMINI_API_KEY diisi.
    student_ai: bool = field(
        default_factory=lambda: (
            os.getenv("STUDENT_AI", "on").strip().lower() not in ("off", "false", "0", "tidak")
        )
    )
    teacher_session_hours: int = 8
    max_sync_bytes: int = 256 * 1024
    max_sync_events: int = 500


settings = Settings()
