"""Mengganti kata sandi dasbor guru untuk sebuah kelas (mis. karena lupa atau salah ketik).

Contoh:
    python tools/reset_password.py --code 8B-2026
    (kata sandi baru akan ditanyakan dua kali; minimal 8 karakter)

Semua sesi guru yang sedang masuk ke kelas itu otomatis dikeluarkan.
Basis data yang dipakai: variabel lingkungan DATABASE_PATH, bawaan data/rataku.db.
"""

import argparse
import getpass
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from backend.app.admin import reset_password  # noqa: E402
from backend.app.config import Settings  # noqa: E402
from backend.app.db import Database  # noqa: E402


def main() -> int:
    parser = argparse.ArgumentParser(description="Ganti kata sandi dasbor guru.")
    parser.add_argument("--code", required=True, help="kode kelas, mis. 8B-2026")
    parser.add_argument("--password", help="kata sandi baru (jika kosong, akan ditanyakan)")
    args = parser.parse_args()

    password = args.password or getpass.getpass("Kata sandi baru: ")
    if not args.password and password != getpass.getpass("Ulangi kata sandi baru: "):
        print("Kata sandi tidak sama. Tidak ada yang diubah.")
        return 1

    settings = Settings()
    try:
        with Database(settings.database_path).session() as session:
            classroom = reset_password(session, args.code, password)
    except ValueError as error:
        print(f"Gagal: {error}")
        return 1
    print(f"Kata sandi kelas {classroom.code} — {classroom.name} sudah diganti.")
    print("Masuk lagi di /guru dengan kata sandi baru.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
