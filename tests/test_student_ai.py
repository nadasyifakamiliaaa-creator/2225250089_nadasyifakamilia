"""Tes petunjuk AI untuk siswa (klien Gemini palsu — tanpa internet, tanpa kuota)."""

from pathlib import Path

from fastapi.testclient import TestClient

from backend.app.ai import AiError
from backend.app.config import Settings
from backend.app.main import create_app
from tests.test_ai import FakeClient


def hint_body(**extra) -> dict:
    return {
        "classCode": "8b-2026",
        "studentCode": "S01",
        "itemId": "p-mean-02-002",  # nilai Dimas 65, 80, 75, 90, 70 → rata-rata 76
        "step": "divide",
        "answer": "95",
        "errorCode": "E-DIV-N1",
        "hint": "Kamu membagi dengan bilangan yang salah.",
        **extra,
    }


class ScriptedClient(FakeClient):
    """Mengembalikan balasan berurutan (untuk menguji penjaga kebocoran jawaban)."""

    def __init__(self, replies: list[str]):
        super().__init__()
        self.replies = list(replies)

    def chat(self, system: str, user: str) -> str:
        self.calls.append((system, user))
        return self.replies.pop(0)


def test_status_reflects_configuration(app, client: TestClient, tmp_path: Path) -> None:
    assert client.get("/api/ai/status").json() == {
        "student": False,
        "chat": False,
        "reason": "nokey",
    }
    app.state.ai = FakeClient()
    assert client.get("/api/ai/status").json() == {"student": True, "chat": True, "reason": "ok"}
    off = create_app(Settings(database_path=tmp_path / "off.db", student_ai=False))
    off.state.ai = FakeClient()
    assert TestClient(off).get("/api/ai/status").json() == {
        "student": False,
        "chat": False,
        "reason": "off",
    }


def test_hint_is_anonymous_and_does_not_give_answer(app, client: TestClient, classroom) -> None:
    fake = FakeClient(reply="Coba hitung lagi: ada berapa nilai Dimas? Dibagi dengan apa?")
    app.state.ai = fake
    response = client.post("/api/ai/hint", json=hint_body())
    assert response.status_code == 200
    assert response.json()["hint"].startswith("Coba hitung lagi")
    system, user = fake.calls[0]
    assert "JANGAN menyebutkan jawaban" in system
    assert "Dimas" in user and "membagi (rata-rata)" in user and "95" in user
    assert "Membagi dengan bilangan yang salah" in user
    assert "RAHASIA" in user and "76" in user  # AI tahu jawaban agar petunjuknya tepat sasaran
    for secret in ("S01", "8B-2026", "Kelas 8B"):
        assert secret not in user


def test_leaked_answer_is_rewritten_then_replaced(app, client: TestClient, classroom) -> None:
    app.state.ai = ScriptedClient(["Jawabannya 76.", "Hasil baginya 76, ya."])
    response = client.post("/api/ai/hint", json=hint_body())
    assert "76" not in response.json()["hint"]
    assert response.json()["hint"].startswith("Coba baca lagi petunjuk")  # petunjuk aman
    assert len(app.state.ai.calls) == 2  # sudah diminta menulis ulang sekali

    app.state.ai = ScriptedClient(["Jawabannya 76.", "Jumlahkan dulu semua nilainya, lalu bagi 5."])
    response = client.post("/api/ai/hint", json=hint_body(answer="94"))
    assert response.json()["hint"] == "Jumlahkan dulu semua nilainya, lalu bagi 5."


def test_requests_are_validated(app, client: TestClient, classroom) -> None:
    app.state.ai = FakeClient()
    assert client.post("/api/ai/hint", json=hint_body(classCode="9Z-0000")).status_code == 404
    assert client.post("/api/ai/hint", json=hint_body(itemId="p-tidak-ada")).status_code == 404
    # Selama kuis tidak ada bantuan apa pun, termasuk AI.
    assert client.post("/api/ai/hint", json=hint_body(itemId="q-mean-001")).status_code == 404
    assert client.post("/api/ai/hint", json=hint_body(step="hapus")).status_code == 422
    assert client.post("/api/ai/hint", json=hint_body(nama="Budi")).status_code == 422


def test_disabled_and_error_responses(app, client: TestClient, classroom) -> None:
    assert client.post("/api/ai/hint", json=hint_body()).status_code == 503
    app.state.ai = FakeClient(error=AiError("Kuota gratis Gemini sedang habis."))
    response = client.post("/api/ai/hint", json=hint_body())
    assert response.status_code == 502
    assert response.json()["detail"] == "Kuota gratis Gemini sedang habis."


def test_rate_limited_per_student(app, client: TestClient, classroom) -> None:
    app.state.ai = FakeClient(reply="Coba lagi pelan-pelan.")
    for _ in range(20):
        assert client.post("/api/ai/hint", json=hint_body()).status_code == 200
    assert client.post("/api/ai/hint", json=hint_body()).status_code == 429
    # Siswa lain di kelas yang sama tetap bisa.
    assert client.post("/api/ai/hint", json=hint_body(studentCode="S02")).status_code == 200


def test_select_and_choice_steps(app, client: TestClient, classroom) -> None:
    fake = FakeClient(reply="Angka mana yang menyatakan banyak buku terjual?")
    app.state.ai = fake
    body = hint_body(itemId="p-mean-05-001", step="select", answer="2015, 18", errorCode="E-SELECT")
    assert client.post("/api/ai/hint", json=body).status_code == 200
    assert "Pilah" in fake.calls[0][1] and "18, 25, 20, 22, 15" in fake.calls[0][1]
    body = hint_body(itemId="p-mean-05-001", step="interpret", answer="Setiap hari pasti 20")
    assert client.post("/api/ai/hint", json=body).status_code == 200
    assert "pilihan yang benar" in fake.calls[1][1]
