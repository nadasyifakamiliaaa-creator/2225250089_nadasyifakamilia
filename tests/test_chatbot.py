"""Tes chatbot Asisten RataKu (model RMT) dengan klien Gemini palsu."""

from fastapi.testclient import TestClient

from backend.app.ai import AiError
from tests.test_ai import FakeClient


class ScriptedConverse:
    """Mengembalikan balasan berurutan dan mencatat percakapan yang dikirim."""

    model = "palsu-1"

    def __init__(self, replies: list[str]):
        self.replies = list(replies)
        self.calls: list[tuple[str, list[tuple[str, str]]]] = []

    def chat(self, system: str, user: str) -> str:
        return self.converse(system, [("user", user)])

    def converse(self, system: str, messages: list[tuple[str, str]]) -> str:
        self.calls.append((system, messages))
        return self.replies.pop(0)


def ask(client: TestClient, *texts: str, item_id: str | None = None):
    roles = ["user", "model"]
    messages = [{"role": roles[i % 2], "text": t} for i, t in enumerate(texts)]
    body = {"messages": messages}
    if item_id:
        body["itemId"] = item_id
    return client.post("/api/ai/chat", json=body)


def test_chat_disabled_without_key(client: TestClient) -> None:
    response = ask(client, "Halo")
    assert response.status_code == 503
    assert "belum aktif" in response.json()["detail"]


def test_chat_uses_rmt_guidelines_and_greets_with_kak(app, client: TestClient) -> None:
    fake = ScriptedConverse(["Halo, Kak! Apa saja yang sudah diketahui dari soalnya?"])
    app.state.ai = fake
    response = ask(client, "Apa itu rata-rata?")
    assert response.status_code == 200
    assert response.json()["reply"].startswith("Halo, Kak!")
    system, messages = fake.calls[0]
    assert '"Kak"' in system
    assert "Fase Input" in system and "Fase Elaborasi" in system and "Fase Output" in system
    assert "DILARANG MEMBERIKAN JAWABAN MENTAH" in system
    assert "zona perkembangan proksimal" in system and "MLE" in system  # pedoman RMT
    assert "belum tercantum di pedoman" in system  # jujur bila di luar cakupan
    assert messages == [("user", "Apa itu rata-rata?")]


def test_chat_with_problem_context_blocks_final_answer(app, client: TestClient) -> None:
    # Soal nilai kuis Dimas: jumlah 380, rata-rata 76.
    app.state.ai = ScriptedConverse(["Rata-ratanya 76, Kak.", "Hasilnya 76."])
    response = ask(client, "Berapa jawabannya?", item_id="p-mean-02-002")
    assert "76" not in response.json()["reply"]
    system, _ = app.state.ai.calls[0]
    assert "Dimas" in system  # soal di layar dipakai sebagai konteks

    app.state.ai = ScriptedConverse(["Rata-ratanya 76.", "Coba jumlahkan dulu kelima nilai Dimas."])
    response = ask(client, "Berapa jawabannya?", item_id="p-mean-02-002")
    assert response.json()["reply"] == "Coba jumlahkan dulu kelima nilai Dimas."


def test_answer_can_be_confirmed_after_student_tries(app, client: TestClient) -> None:
    fake = ScriptedConverse(["Betul, Kak! 380 dibagi 5 memang 76. Apa artinya?"])
    app.state.ai = fake
    response = ask(
        client,
        "Bantu soal ini",
        "Yuk, ada berapa nilai Dimas?",
        "Ada 5 nilai, jumlahnya 380, jadi 380 : 5 = 76. Benar?",
        item_id="p-mean-02-002",
    )
    assert "76" in response.json()["reply"]  # siswa sudah menuliskan sendiri
    assert len(fake.calls) == 1


def test_personal_data_is_masked_before_sending(app, client: TestClient) -> None:
    fake = ScriptedConverse(["Kak, jangan tulis nomor HP di sini ya."])
    app.state.ai = fake
    ask(client, "Nomorku 0812-3456-7890 dan emailku budi@contoh.com, apa itu rata-rata?")
    _, messages = fake.calls[0]
    text = messages[0][1]
    assert "0812" not in text and "budi@" not in text and "[disamarkan]" in text


def test_chat_validation_and_errors(app, client: TestClient) -> None:
    app.state.ai = FakeClient(error=AiError("Kuota gratis Gemini sedang habis."))
    response = ask(client, "Halo")
    assert response.status_code == 502
    assert response.json()["detail"] == "Kuota gratis Gemini sedang habis."
    assert ask(client, "Halo", "Hai").status_code == 422  # pesan terakhir harus dari siswa
    assert client.post("/api/ai/chat", json={"messages": []}).status_code == 422
    long = [{"role": "user", "text": "x" * 601}]
    assert client.post("/api/ai/chat", json={"messages": long}).status_code == 422


def test_chat_rate_limited(app, client: TestClient) -> None:
    app.state.ai = FakeClient(reply="Coba pikirkan lagi, Kak.")
    for _ in range(60):
        assert ask(client, "Halo").status_code == 200
    assert ask(client, "Halo").status_code == 429
