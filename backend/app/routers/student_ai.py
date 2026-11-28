"""AI (Gemini) untuk siswa: petunjuk setelah jawaban belum tepat + chatbot "Asisten RataKu".

Keamanan: API key tetap di server. Endpoint hanya melayani siswa dengan kode kelas yang
terdaftar, dibatasi per siswa, per alamat IP, dan per hari agar kuota gratis tidak habis.
"""

from typing import Literal

from fastapi import APIRouter, Depends, HTTPException, Request
from pydantic import Field
from sqlmodel import Session, select

from backend.app.admin import normalize_code
from backend.app.ai import AiError
from backend.app.db import get_session
from backend.app.models import Classroom
from backend.app.schemas import CLASS_CODE, STUDENT_CODE, Model
from backend.app.student_hints import (
    SAFE_FALLBACK,
    hint_prompt,
    leaks_answer,
    practice_items,
    secret_answer,
    student_system_prompt,
    trim_words,
)
from backend.app.tutor_chat import (
    MAX_TURNS,
    SAFE_CHAT_FALLBACK,
    item_context,
    scrub_personal_data,
    student_already_tried,
    trim_reply,
    tutor_system_prompt,
)

router = APIRouter(prefix="/api/ai")


class HintRequest(Model):
    class_code: str = Field(pattern=CLASS_CODE)
    student_code: str = Field(pattern=STUDENT_CODE)
    item_id: str = Field(pattern=r"^[a-z0-9-]{1,40}$")
    step: Literal["understand", "select", "n", "sum", "divide", "interpret", "answer", "choice"]
    answer: str = Field(default="", max_length=200)
    error_code: str | None = Field(default=None, max_length=20)
    hint: str = Field(default="", max_length=400)


class HintResponse(Model):
    hint: str
    model: str


def _available(request: Request) -> bool:
    return request.app.state.ai is not None and request.app.state.settings.student_ai


@router.get("/status")
def status(request: Request) -> dict[str, bool | str]:
    """Apakah petunjuk AI dan chatbot untuk siswa tersedia, beserta alasannya bila tidak.

    reason: "ok", "nokey" (GEMINI_API_KEY belum diisi), atau "off" (STUDENT_AI=off).
    """
    available = _available(request)
    if request.app.state.ai is None:
        reason = "nokey"
    elif not request.app.state.settings.student_ai:
        reason = "off"
    else:
        reason = "ok"
    return {"student": available, "chat": available, "reason": reason}


class ChatMessage(Model):
    role: Literal["user", "model"]
    text: str = Field(min_length=1, max_length=600)


class ChatRequest(Model):
    messages: list[ChatMessage] = Field(min_length=1, max_length=MAX_TURNS)
    item_id: str | None = Field(default=None, pattern=r"^[a-z0-9-]{1,40}$")


class ChatResponse(Model):
    reply: str
    model: str


def _client_ip(request: Request) -> str:
    """Alamat IP untuk pembatas pemakaian (tidak disimpan)."""
    if request.app.state.settings.trust_proxy_ip:
        forwarded = request.headers.get("x-real-ip") or request.headers.get("x-forwarded-for", "")
        if forwarded:
            return forwarded.split(",")[0].strip()
    return request.client.host if request.client else "?"


@router.post("/chat", response_model=ChatResponse)
def chat(body: ChatRequest, request: Request):
    """Chatbot Asisten RataKu (model RMT). Percakapan tidak disimpan di server."""
    if not _available(request):
        detail = (
            "Asisten AI belum aktif: API key Gemini belum diisi di server."
            if request.app.state.ai is None
            else "Asisten AI sedang dimatikan untuk kelas ini."
        )
        raise HTTPException(status_code=503, detail=detail)
    if body.messages[-1].role != "user":
        raise HTTPException(status_code=422, detail="Pesan terakhir harus dari siswa.")

    limits = request.app.state.student_ai_limits
    client_ip = _client_ip(request)
    if not (limits["chat_ip"].allow(client_ip) and limits["day"].allow("semua")):
        raise HTTPException(
            status_code=429,
            detail="Asisten sedang banyak dipakai. Istirahat sebentar, lalu coba lagi ya, Kak.",
        )

    problem, forbidden = None, set()
    item = practice_items(request.app.state.settings.frontend_dir).get(body.item_id or "")
    if item is not None:
        problem, forbidden = item_context(item)

    messages = [(m.role, scrub_personal_data(m.text)) for m in body.messages]
    # Angka yang sudah ditulis siswa sendiri boleh dikonfirmasi (siswa sudah mencoba).
    forbidden -= student_already_tried(messages, forbidden)
    client = request.app.state.ai
    system = tutor_system_prompt(problem)
    try:
        reply = client.converse(system, messages)
        if leaks_answer(reply, forbidden):
            retry = messages + [
                ("model", reply),
                (
                    "user",
                    "(Catatan sistem: balasanmu tadi menyebut jawaban akhir. Tulis ulang sebagai "
                    "petunjuk bertahap tanpa menyebut angka jawaban.)",
                ),
            ]
            reply = client.converse(system, retry)
            if leaks_answer(reply, forbidden):
                reply = SAFE_CHAT_FALLBACK
    except AiError as error:
        raise HTTPException(status_code=502, detail=str(error)) from None
    used_model = getattr(client, "last_model", None) or client.model
    return ChatResponse(reply=trim_reply(reply), model=used_model)


@router.post("/hint", response_model=HintResponse)
def hint(body: HintRequest, request: Request, session: Session = Depends(get_session)):
    if not _available(request):
        raise HTTPException(status_code=503, detail="Petunjuk AI belum tersedia.")
    code = normalize_code(body.class_code)
    if session.exec(select(Classroom).where(Classroom.code == code)).first() is None:
        raise HTTPException(status_code=404, detail="Kode kelas tidak dikenal.")
    item = practice_items(request.app.state.settings.frontend_dir).get(body.item_id)
    if item is None:
        raise HTTPException(status_code=404, detail="Soal tidak ditemukan.")

    limits = request.app.state.student_ai_limits
    client_ip = _client_ip(request)
    if not (
        limits["student"].allow(f"{code}:{normalize_code(body.student_code)}")
        and limits["ip"].allow(client_ip)
        and limits["day"].allow("semua")
    ):
        raise HTTPException(
            status_code=429,
            detail="Batas petunjuk AI tercapai untuk sementara. Pakai dulu petunjuk biasa, "
            "lalu coba lagi nanti.",
        )

    client = request.app.state.ai
    prompt = hint_prompt(item, body.step, body.answer, body.error_code, body.hint)
    _, forbidden = secret_answer(item, body.step)
    try:
        reply = client.chat(student_system_prompt(), prompt)
        if leaks_answer(reply, forbidden):
            reply = client.chat(
                student_system_prompt(),
                prompt + "\nPERINGATAN: petunjukmu tadi menyebut jawabannya. Tulis ulang tanpa "
                "menyebut angka jawaban sama sekali.",
            )
            if leaks_answer(reply, forbidden):
                reply = SAFE_FALLBACK
    except AiError as error:
        raise HTTPException(status_code=502, detail=str(error)) from None
    used_model = getattr(client, "last_model", None) or client.model
    return HintResponse(hint=trim_words(reply), model=used_model)
