"""Tes asisten AI dasbor guru (Gemini) memakai klien palsu — tidak ada panggilan internet."""

import io
import json
import os
import urllib.error
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from backend.app import ai as ai_module
from backend.app.ai import AiError, GeminiClient, make_client
from backend.app.config import Settings, load_env_file
from backend.app.insights import system_prompt
from tests.test_api_sync import NOW, attempt, payload
from tests.test_teacher import login


class FakeClient:
    model = "palsu-1"

    def __init__(self, reply: str = "Ringkasan:\n- Kelas kesulitan menjumlahkan.", error=None):
        self.reply = reply
        self.error = error
        self.calls: list[tuple[str, str]] = []

    def chat(self, system: str, user: str) -> str:
        self.calls.append((system, user))
        if self.error:
            raise self.error
        return self.reply

    def converse(self, system: str, messages: list[tuple[str, str]]) -> str:
        return self.chat(system, "\n".join(f"{role}: {text}" for role, text in messages))


def seed(client: TestClient) -> None:
    events = [
        attempt("a0000001"),
        attempt("a0000002", step="n", answer="5", isCorrect=True, errorCode=None),
        {"type": "explain", "clientId": "x0000001", "createdAt": NOW, "subtopicId": "mean-02",
         "itemId": "p-mean-02-se1", "text": "Karena datanya ada 5, jadi dibagi 5."},
        {"type": "quiz", "clientId": "q0000001", "createdAt": NOW, "points": 9, "max": 12,
         "percent": 75, "itemIds": ["q-mean-001"]},
    ]  # fmt: skip
    assert client.post("/api/sync", json=payload(events, student="S01")).status_code == 200


def test_disabled_without_api_key(client: TestClient, classroom) -> None:
    login(client)
    assert "Belum aktif" in client.get("/guru/kelas").text
    response = client.post("/guru/ai/kesulitan")
    assert response.status_code == 503
    assert "GEMINI_API_KEY" in response.text


def test_class_analysis_sends_anonymous_data_and_saves_report(app, client, classroom) -> None:
    fake = FakeClient()
    app.state.ai = fake
    seed(client)
    login(client)
    response = client.post("/guru/ai/kesulitan", follow_redirects=False)
    assert response.status_code == 303
    system, user = fake.calls[0]
    assert "Salah menjumlahkan data" in user  # nama kesalahan yang mudah dibaca
    assert "Menghitung Rata-rata" in user  # judul subbab
    for secret in ("S01", "8B-2026", "Kelas 8B", "2026-11"):
        assert secret not in user, f"{secret} tidak boleh terkirim ke AI"
    assert "Pahami" in system and "beban kognitif" in system
    page = client.get("/guru/ai/kesulitan")
    assert "Kelas kesulitan menjumlahkan." in page.text
    assert "palsu-1" in page.text
    assert "terakhir" in client.get("/guru/kelas").text


def test_explanations_send_text_without_student_codes(app, client, classroom) -> None:
    fake = FakeClient()
    app.state.ai = fake
    seed(client)
    login(client)
    client.post("/guru/ai/penjelasan")
    _, user = fake.calls[0]
    assert "Karena datanya ada 5, jadi dibagi 5." in user
    assert "bukan dibagi 4" in user  # teks soal ikut, agar AI paham konteks
    assert "S01" not in user and "8B-2026" not in user


def test_no_data_yet(app, client, classroom) -> None:
    app.state.ai = FakeClient()
    login(client)
    response = client.post("/guru/ai/kesulitan")
    assert response.status_code == 400
    assert "Belum ada jawaban" in response.text
    assert client.post("/guru/ai/penjelasan").status_code == 400
    assert app.state.ai.calls == []


def test_ai_output_is_escaped(app, client, classroom) -> None:
    app.state.ai = FakeClient(reply="<script>alert(1)</script> Saran: ulangi bagian 2.")
    seed(client)
    login(client)
    client.post("/guru/ai/kesulitan")
    page = client.get("/guru/ai/kesulitan").text
    assert "<script>alert(1)</script>" not in page
    assert "&lt;script&gt;" in page


def test_ai_error_is_shown_and_old_report_kept(app, client, classroom) -> None:
    app.state.ai = FakeClient(reply="Laporan lama.")
    seed(client)
    login(client)
    client.post("/guru/ai/kesulitan")
    app.state.ai = FakeClient(error=AiError("Kuota gratis Gemini sedang habis."))
    response = client.post("/guru/ai/kesulitan")
    assert response.status_code == 502
    assert "Kuota gratis Gemini sedang habis." in response.text
    assert "Laporan lama." in response.text


def test_rate_limit_per_class(app, client, classroom) -> None:
    app.state.ai = FakeClient()
    seed(client)
    login(client)
    for _ in range(10):
        client.post("/guru/ai/kesulitan")
    assert client.post("/guru/ai/kesulitan").status_code == 429


def test_requires_login_and_known_kind(app, client, classroom) -> None:
    assert client.post("/guru/ai/kesulitan", follow_redirects=False).status_code == 303
    login(client)
    assert client.get("/guru/ai/lainnya").status_code == 404


# ---------------------------------------------------------------- klien Gemini


class FakeResponse(io.BytesIO):
    def __enter__(self):
        return self

    def __exit__(self, *exc):
        return False


def gemini_reply(*parts: dict) -> FakeResponse:
    payload = {"candidates": [{"content": {"role": "model", "parts": list(parts)}}]}
    return FakeResponse(json.dumps(payload).encode())


def http_error(code: int, message: str = "") -> urllib.error.HTTPError:
    body = json.dumps({"error": {"code": code, "message": message}}).encode()
    return urllib.error.HTTPError("https://uji", code, "galat", {}, io.BytesIO(body))


def test_gemini_request_and_reply(monkeypatch) -> None:
    captured = {}

    def fake_urlopen(request, timeout):
        captured["url"] = request.full_url
        captured["key"] = request.get_header("X-goog-api-key")
        captured["body"] = json.loads(request.data)
        # Bagian "thought" (proses berpikir model) tidak boleh ikut ditampilkan ke guru.
        return gemini_reply(
            {"text": "rahasia berpikir", "thought": True}, {"text": "  Halo guru.  "}
        )

    monkeypatch.setattr(ai_module.urllib.request, "urlopen", fake_urlopen)
    client = GeminiClient(api_key="AIza-uji", model="gemini-flash-latest")
    assert client.chat("sistem", "pengguna") == "Halo guru."
    assert captured["url"] == (
        "https://generativelanguage.googleapis.com/v1beta/models/gemini-flash-latest:generateContent"
    )
    assert captured["key"] == "AIza-uji"  # lewat header, bukan di alamat URL
    assert "AIza-uji" not in captured["url"]
    assert captured["body"]["systemInstruction"]["parts"][0]["text"] == "sistem"
    assert captured["body"]["contents"] == [{"role": "user", "parts": [{"text": "pengguna"}]}]


@pytest.mark.parametrize(
    ("error", "expected"),
    [
        (http_error(400, "API key not valid. Please pass a valid API key."), "tidak valid"),
        (http_error(403, "Permission denied"), "tidak diizinkan"),
        (http_error(404, "models/x is not found"), "tidak tersedia"),
        (http_error(429, "Resource has been exhausted"), "Kuota gratis"),
        (http_error(503, "overloaded"), "bermasalah"),
    ],
)
def test_gemini_http_errors_become_friendly_messages(monkeypatch, error, expected) -> None:
    def fake_urlopen(request, timeout):
        raise error

    monkeypatch.setattr(ai_module.urllib.request, "urlopen", fake_urlopen)
    with pytest.raises(AiError, match=expected):
        GeminiClient(api_key="AIza-uji").chat("a", "b")


def test_gemini_blocked_or_empty_reply(monkeypatch) -> None:
    blocked = FakeResponse(json.dumps({"promptFeedback": {"blockReason": "SAFETY"}}).encode())
    monkeypatch.setattr(ai_module.urllib.request, "urlopen", lambda request, timeout: blocked)
    with pytest.raises(AiError, match="filter keamanan"):
        GeminiClient(api_key="AIza-uji").chat("a", "b")
    monkeypatch.setattr(ai_module.urllib.request, "urlopen", lambda r, timeout: gemini_reply())
    with pytest.raises(AiError, match="kosong"):
        GeminiClient(api_key="AIza-uji").chat("a", "b")


def test_gemini_offline(monkeypatch) -> None:
    def fake_urlopen(request, timeout):
        raise urllib.error.URLError("tidak ada jaringan")

    monkeypatch.setattr(ai_module.urllib.request, "urlopen", fake_urlopen)
    with pytest.raises(AiError, match="koneksi internet"):
        GeminiClient(api_key="AIza-uji").chat("a", "b")


def test_make_client_only_with_key(tmp_path: Path) -> None:
    assert make_client(Settings(database_path=tmp_path / "a.db", gemini_api_key="")) is None
    client = make_client(Settings(database_path=tmp_path / "a.db", gemini_api_key="AIza-x"))
    assert isinstance(client, GeminiClient)
    assert client.model == "gemini-flash-latest"


def test_load_env_file_does_not_override(tmp_path: Path, monkeypatch) -> None:
    env = tmp_path / ".env"
    env.write_text(
        '# komentar\nUJI_KUNCI_A="nilai a"\nUJI_KUNCI_B=baru\nbaris tanpa sama dengan\n',
        encoding="utf-8",
    )
    monkeypatch.setenv("UJI_KUNCI_B", "lama")
    monkeypatch.delenv("UJI_KUNCI_A", raising=False)
    loaded = load_env_file(env)
    assert os.environ["UJI_KUNCI_A"] == "nilai a"
    assert os.environ["UJI_KUNCI_B"] == "lama"  # variabel yang sudah ada tidak ditimpa
    assert loaded == {"UJI_KUNCI_A": "nilai a"}
    monkeypatch.delenv("UJI_KUNCI_A")
    assert load_env_file(tmp_path / "tidak-ada.env") == {}


def test_system_prompt_includes_rmt_without_placeholder() -> None:
    assert "{rmt}" not in system_prompt()
    assert "Rigorous Mathematical Thinking" in system_prompt()  # pedoman RMT sudah terpasang


def test_gemini_falls_back_when_model_is_busy(monkeypatch) -> None:
    called = []

    def fake_urlopen(request, timeout):
        model = request.full_url.split("/models/")[1].split(":")[0]
        called.append(model)
        if model == "gemini-flash-latest":
            raise http_error(503, "This model is currently experiencing high demand.")
        return gemini_reply({"text": "Jawaban dari model cadangan."})

    monkeypatch.setattr(ai_module.urllib.request, "urlopen", fake_urlopen)
    client = GeminiClient(api_key="k", fallback_models=("gemini-flash-lite-latest",))
    assert client.chat("a", "b") == "Jawaban dari model cadangan."
    assert called == ["gemini-flash-latest", "gemini-flash-lite-latest"]
    assert client.last_model == "gemini-flash-lite-latest"


def test_gemini_does_not_fall_back_for_invalid_key(monkeypatch) -> None:
    called = []

    def fake_urlopen(request, timeout):
        called.append(request.full_url)
        raise http_error(400, "API key not valid. Please pass a valid API key.")

    monkeypatch.setattr(ai_module.urllib.request, "urlopen", fake_urlopen)
    client = GeminiClient(api_key="k", fallback_models=("gemini-flash-lite-latest",))
    with pytest.raises(AiError, match="tidak valid"):
        client.chat("a", "b")
    assert len(called) == 1  # key salah: model cadangan tidak akan menolong


def test_gemini_all_models_busy_reports_last_error(monkeypatch) -> None:
    def fake_urlopen(request, timeout):
        raise http_error(429, "Resource has been exhausted")

    monkeypatch.setattr(ai_module.urllib.request, "urlopen", fake_urlopen)
    client = GeminiClient(api_key="k", fallback_models=("gemini-flash-lite-latest",))
    with pytest.raises(AiError, match="Kuota gratis"):
        client.chat("a", "b")


def test_report_records_model_that_answered(app, client, classroom) -> None:
    fake = FakeClient()
    fake.last_model = "gemini-flash-lite-latest"
    app.state.ai = fake
    seed(client)
    login(client)
    client.post("/guru/ai/kesulitan")
    assert "gemini-flash-lite-latest" in client.get("/guru/ai/kesulitan").text
