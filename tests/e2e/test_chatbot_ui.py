"""Chatbot Asisten RataKu di browser: tombol mengambang, percakapan, bersihkan, kuis."""

import pytest

from tests.e2e.conftest import assert_clean_text

pytestmark = pytest.mark.e2e

FAB_NAME = "Buka Asisten RataKu (tanya jawab dengan AI)"


class _FakeTutor:
    model = "tutor-palsu"
    last_model = "tutor-palsu"

    def __init__(self) -> None:
        self.conversations: list[list[tuple[str, str]]] = []

    def chat(self, system: str, user: str) -> str:
        return self.converse(system, [("user", user)])

    def converse(self, system: str, messages) -> str:
        self.conversations.append(messages)
        return "Halo, Kak! Rata-rata itu seperti membagi sama rata. Apa yang ingin Kakak ketahui?"


def test_chatbot_floating_button_and_conversation(page, live_app, expect) -> None:
    tutor = _FakeTutor()
    live_app.app.state.ai = tutor
    try:
        page.goto(page.base_url + "#/mean/01/1")
        fab = page.get_by_role("button", name=FAB_NAME)
        expect(fab).to_be_visible()
        fab.click()
        dialog = page.get_by_role("dialog", name="Asisten RataKu")
        expect(dialog).to_be_visible()
        expect(dialog.locator(".chat-msg").first).to_contain_text("Halo, Kak!")

        dialog.get_by_role("button", name="Apa arti rata-rata?").click()
        expect(dialog.locator(".chat-msg.is-user p")).to_have_text("Apa arti rata-rata?")
        expect(dialog.locator(".chat-msg.is-bot").nth(1)).to_contain_text("membagi sama rata")

        dialog.get_by_label("Pesan untuk Asisten").fill("Kenapa dibagi?")
        page.keyboard.press("Enter")
        expect(dialog.locator(".chat-msg.is-user")).to_have_count(2)
        expect(dialog.locator(".chat-msg.is-bot")).to_have_count(3)
        # Riwayat percakapan ikut terkirim (sapaan pembuka tidak).
        assert tutor.conversations[-1][0] == ("user", "Apa arti rata-rata?")
        assert len(tutor.conversations[-1]) == 3
        assert_clean_text(page)

        dialog.get_by_role("button", name="Bersihkan").click()
        expect(dialog.locator(".chat-msg")).to_have_count(1)  # tinggal sapaan
        page.keyboard.press("Escape")
        expect(dialog).to_be_hidden()
        expect(fab).to_be_visible()

        # Selama kuis, Asisten disembunyikan (tidak ada bantuan saat kuis).
        page.goto(page.base_url + "#/mean/kuis")
        expect(fab).to_be_hidden()
        page.goto(page.base_url + "#/mean")
        expect(fab).to_be_visible()
    finally:
        live_app.app.state.ai = None


def test_chatbot_sends_current_problem_as_context(page, live_app, expect) -> None:
    tutor = _FakeTutor()
    live_app.app.state.ai = tutor
    requests: list[dict] = []
    page.on(
        "request",
        lambda r: requests.append(r.post_data_json) if r.url.endswith("/api/ai/chat") else None,
    )
    try:
        page.goto(page.base_url + "#/mean/02/8")  # layar latihan
        page.get_by_role("button", name=FAB_NAME).click()
        dialog = page.get_by_role("dialog", name="Asisten RataKu")
        expect(dialog.locator(".chat-context")).to_be_visible()
        dialog.get_by_label("Pesan untuk Asisten").fill("Bantu aku")
        dialog.get_by_role("button", name="Kirim").click()
        expect(dialog.locator(".chat-msg.is-bot")).to_have_count(2)
        assert requests[-1]["itemId"] == "p-mean-02-003"
    finally:
        live_app.app.state.ai = None


def test_chatbot_explains_when_not_available(page, live_app, expect) -> None:
    page.goto(page.base_url + "#/mean")
    page.get_by_role("button", name=FAB_NAME).click()
    dialog = page.get_by_role("dialog", name="Asisten RataKu")
    expect(dialog.locator(".chat-status")).to_contain_text("API key Gemini belum diisi")
    expect(dialog.locator("form.chat-form")).to_be_hidden()
