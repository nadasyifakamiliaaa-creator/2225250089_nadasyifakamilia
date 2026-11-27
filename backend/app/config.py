"""Pengaturan aplikasi.

Nilai dapat diubah lewat variabel lingkungan saat deploy (lihat .env.example).
"""

import os
from dataclasses import dataclass, field
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[2]


def load_env_file(path: Path) -> dict[str, str]:
    """Baca berkas .env sederhana (KUNCI=nilai) ke os.environ tanpa menimpa yang sudah ada.

    Dipakai agar rahasia seperti DEEPSEEK_API_KEY cukup ditulis di berkas .env di laptop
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

APP_VERSION = "0.7.1"


def _split_csv(value: str) -> list[str]:
    return [item.strip() for item in value.split(",") if item.strip()]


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
            os.getenv("DATABASE_PATH", PROJECT_ROOT / "data" / "rataku.db")
        )
    )
    # Domain lain yang boleh memanggil API (frontend di-hosting terpisah, docs/09 opsi C)
    allowed_origins: list[str] = field(
        default_factory=lambda: _split_csv(os.getenv("ALLOWED_ORIGINS", ""))
    )
    # "auto" = cookie Secure bila diakses lewat HTTPS; "true"/"false" untuk memaksa.
    cookie_secure: str = field(default_factory=lambda: os.getenv("COOKIE_SECURE", "auto"))
    # Asisten AI untuk guru/peneliti (DeepSeek). Kosong = fitur AI nonaktif. Lihat docs/10.
    deepseek_api_key: str = field(default_factory=lambda: os.getenv("DEEPSEEK_API_KEY", ""))
    deepseek_base_url: str = field(
        default_factory=lambda: os.getenv("DEEPSEEK_BASE_URL", "https://api.deepseek.com")
    )
    deepseek_model: str = field(
        default_factory=lambda: os.getenv("DEEPSEEK_MODEL", "deepseek-chat")
    )
    ai_timeout_seconds: int = 90
    teacher_session_hours: int = 8
    max_sync_bytes: int = 256 * 1024
    max_sync_events: int = 500


settings = Settings()
