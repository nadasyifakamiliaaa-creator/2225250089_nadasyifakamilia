"""Pintu masuk server RataKu di Vercel (docs/09 bagian 2.4).

Vercel menjalankan berkas ini sebagai fungsi Python; semua alamat diarahkan ke sini
oleh vercel.json. Isinya hanya memakai aplikasi FastAPI yang sama dengan di laptop.
"""

from backend.app.main import app

__all__ = ["app"]
