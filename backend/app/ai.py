"""Klien DeepSeek (API kompatibel OpenAI) untuk asisten AI di dasbor guru.

Hanya dipanggil dari server, sehingga API key tidak pernah sampai ke perangkat siswa
atau ke GitHub Pages. Memakai urllib bawaan Python (tanpa dependensi tambahan).
"""

import json
import urllib.error
import urllib.request
from dataclasses import dataclass
from typing import Protocol

from backend.app.config import Settings


class AiError(Exception):
    """Galat yang pesannya aman & mudah dipahami untuk ditampilkan kepada guru."""


class ChatClient(Protocol):
    model: str

    def chat(self, system: str, user: str) -> str: ...


_HTTP_MESSAGES = {
    400: "Permintaan ke DeepSeek ditolak (format tidak sesuai). Laporkan ke pengembang.",
    401: "API key DeepSeek tidak valid. Periksa DEEPSEEK_API_KEY di berkas .env.",
    402: "Saldo DeepSeek habis. Isi ulang saldo di platform.deepseek.com.",
    422: "Permintaan ke DeepSeek ditolak (parameter tidak sesuai). Laporkan ke pengembang.",
    429: "Terlalu banyak permintaan ke DeepSeek. Tunggu sebentar, lalu coba lagi.",
}


@dataclass
class DeepSeekClient:
    api_key: str
    base_url: str = "https://api.deepseek.com"
    model: str = "deepseek-chat"
    timeout: int = 90

    def chat(self, system: str, user: str) -> str:
        body = json.dumps(
            {
                "model": self.model,
                "messages": [
                    {"role": "system", "content": system},
                    {"role": "user", "content": user},
                ],
                "temperature": 0.3,
                "max_tokens": 1500,
                "stream": False,
            }
        ).encode("utf-8")
        request = urllib.request.Request(
            f"{self.base_url.rstrip('/')}/chat/completions",
            data=body,
            method="POST",
            headers={
                "Content-Type": "application/json",
                "Authorization": f"Bearer {self.api_key}",
            },
        )
        try:
            with urllib.request.urlopen(request, timeout=self.timeout) as response:
                payload = json.loads(response.read().decode("utf-8"))
        except urllib.error.HTTPError as error:
            message = _HTTP_MESSAGES.get(error.code)
            if message is None and error.code >= 500:
                message = "Server DeepSeek sedang bermasalah. Coba lagi beberapa saat lagi."
            raise AiError(message or f"DeepSeek mengembalikan galat {error.code}.") from None
        except TimeoutError:
            raise AiError("DeepSeek terlalu lama menjawab. Coba lagi.") from None
        except urllib.error.URLError:
            raise AiError(
                "Tidak dapat terhubung ke DeepSeek. Periksa koneksi internet laptop/server."
            ) from None
        try:
            return payload["choices"][0]["message"]["content"].strip()
        except (KeyError, IndexError, TypeError, AttributeError):
            raise AiError("Jawaban DeepSeek tidak dapat dibaca. Coba lagi.") from None


def make_client(settings: Settings) -> ChatClient | None:
    """Klien DeepSeek bila API key diisi; None berarti fitur AI nonaktif."""
    if not settings.deepseek_api_key:
        return None
    return DeepSeekClient(
        api_key=settings.deepseek_api_key,
        base_url=settings.deepseek_base_url,
        model=settings.deepseek_model,
        timeout=settings.ai_timeout_seconds,
    )
