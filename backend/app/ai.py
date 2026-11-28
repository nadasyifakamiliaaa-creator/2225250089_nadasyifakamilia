"""Klien Gemini API (Google AI Studio) untuk asisten AI di dasbor guru.

Hanya dipanggil dari server, sehingga API key tidak pernah sampai ke perangkat siswa
atau ke GitHub Pages. Memakai urllib bawaan Python (tanpa dependensi tambahan).
Dokumentasi API: https://ai.google.dev/api/generate-content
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

    def converse(self, system: str, messages: list[tuple[str, str]]) -> str: ...


def _error_detail(error: urllib.error.HTTPError) -> str:
    """Pesan galat dari badan jawaban Google (format {"error": {"message": ...}})."""
    try:
        return json.loads(error.read().decode("utf-8"))["error"]["message"]
    except Exception:
        return ""


# Galat yang layak dicoba ulang dengan model cadangan: model tidak tersedia (404), kuota
# gratis per model habis (429), atau server/model sedang sibuk (5xx).
_RETRY_WITH_FALLBACK = {404, 429, 500, 502, 503, 504}


class _TryNextModel(Exception):
    def __init__(self, error: AiError) -> None:
        self.error = error


@dataclass
class GeminiClient:
    api_key: str
    model: str = "gemini-flash-latest"
    base_url: str = "https://generativelanguage.googleapis.com/v1beta"
    timeout: int = 90
    # Dicoba berurutan bila model utama sibuk/kuotanya habis/tidak tersedia.
    fallback_models: tuple[str, ...] = ()
    # Model yang benar-benar menjawab permintaan terakhir (dicatat di laporan AI).
    last_model: str | None = None

    def _http_error(self, error: urllib.error.HTTPError, model: str) -> AiError:
        detail = _error_detail(error)
        if error.code == 400 and "api key" in detail.lower():
            return AiError("API key Gemini tidak valid. Periksa GEMINI_API_KEY di berkas .env.")
        if error.code == 403:
            return AiError(
                "API key Gemini tidak diizinkan memakai layanan ini. Buat ulang key di "
                "aistudio.google.com, lalu perbarui GEMINI_API_KEY di berkas .env."
            )
        if error.code == 404:
            return AiError(
                f"Model {model} tidak tersedia. Ganti GEMINI_MODEL di berkas .env "
                "dengan nama model yang tercantum di Google AI Studio."
            )
        if error.code == 429:
            return AiError(
                "Kuota gratis Gemini sedang habis (ada batas per menit dan per hari). "
                "Tunggu sebentar atau coba lagi besok."
            )
        if error.code >= 500:
            return AiError("Server Gemini sedang bermasalah. Coba lagi beberapa saat lagi.")
        return AiError(f"Gemini menolak permintaan (galat {error.code}). {detail}".strip())

    def chat(self, system: str, user: str) -> str:
        return self.converse(system, [("user", user)])

    def converse(self, system: str, messages: list[tuple[str, str]]) -> str:
        """Percakapan beberapa giliran. messages = [("user"|"model", teks), ...]."""
        last_error: AiError | None = None
        for model in dict.fromkeys((self.model, *self.fallback_models)):
            try:
                text = self._generate(model, system, messages)
            except _TryNextModel as attempt:
                last_error = attempt.error
                continue
            self.last_model = model
            return text
        raise last_error or AiError("Tidak ada model Gemini yang bisa dipakai.")

    def _generate(self, model: str, system: str, messages: list[tuple[str, str]]) -> str:
        body = json.dumps(
            {
                "systemInstruction": {"parts": [{"text": system}]},
                "contents": [{"role": role, "parts": [{"text": text}]} for role, text in messages],
                # Batas cukup longgar: model "thinking" juga memakai token keluaran.
                "generationConfig": {"temperature": 0.3, "maxOutputTokens": 4096},
            }
        ).encode("utf-8")
        request = urllib.request.Request(
            f"{self.base_url.rstrip('/')}/models/{model}:generateContent",
            data=body,
            method="POST",
            headers={"Content-Type": "application/json", "x-goog-api-key": self.api_key},
        )
        try:
            with urllib.request.urlopen(request, timeout=self.timeout) as response:
                payload = json.loads(response.read().decode("utf-8"))
        except urllib.error.HTTPError as error:
            friendly = self._http_error(error, model)
            if error.code in _RETRY_WITH_FALLBACK:
                raise _TryNextModel(friendly) from None
            raise friendly from None
        except TimeoutError:
            raise _TryNextModel(AiError("Gemini terlalu lama menjawab. Coba lagi.")) from None
        except urllib.error.URLError:
            raise AiError(
                "Tidak dapat terhubung ke Gemini. Periksa koneksi internet laptop/server."
            ) from None

        candidates = payload.get("candidates") or []
        parts = (candidates[0].get("content") or {}).get("parts", []) if candidates else []
        text = "".join(part.get("text", "") for part in parts if not part.get("thought")).strip()
        if text:
            return text
        if (payload.get("promptFeedback") or {}).get("blockReason"):
            raise AiError("Gemini menolak memproses data ini (filter keamanan). Coba lagi nanti.")
        raise AiError("Jawaban Gemini kosong atau tidak dapat dibaca. Coba lagi.")


def make_client(settings: Settings) -> ChatClient | None:
    """Klien Gemini bila API key diisi; None berarti fitur AI nonaktif."""
    if not settings.gemini_api_key:
        return None
    return GeminiClient(
        api_key=settings.gemini_api_key,
        model=settings.gemini_model,
        base_url=settings.gemini_base_url,
        timeout=settings.ai_timeout_seconds,
        fallback_models=tuple(settings.gemini_fallback_models),
    )
