"""Asisten AI (Gemini API, Google AI Studio) di dasbor guru — tugas Pertemuan ke-11 nomor 5.

Hanya guru/peneliti yang memakai AI; siswa tidak berinteraksi dengan AI. Data yang dikirim
dibuat anonim oleh backend/app/insights.py.
"""

from fastapi import APIRouter, Depends, Request
from fastapi.responses import HTMLResponse, RedirectResponse
from sqlmodel import Session, select

from backend.app.ai import AiError
from backend.app.db import get_session
from backend.app.insights import (
    class_analysis_prompt,
    class_snapshot,
    explanation_samples,
    explanations_prompt,
    system_prompt,
)
from backend.app.models import AiReport, Classroom
from backend.app.routers.teacher import current_classroom, templates, to_login

router = APIRouter(prefix="/guru/ai")

AI_KINDS = {
    "kesulitan": {
        "title": "Analisis kesulitan kelas",
        "description": "AI membaca angka gabungan kelas (ketepatan per langkah, jenis kesalahan, "
        "skor kuis, skala beban kognitif) lalu menyarankan tindak lanjut pembelajaran.",
        "sent": "Angka gabungan kelas saja. Tanpa kode siswa, kode kelas, atau waktu.",
    },
    "penjelasan": {
        "title": "Rangkuman penjelasan siswa",
        "description": "AI mengelompokkan penjelasan tertulis siswa (paham konsep, paham prosedur, "
        "miskonsepsi) dan menyarankan miskonsepsi yang perlu dibahas.",
        "sent": "Teks penjelasan siswa dan teks soalnya. Tanpa kode siswa, kode kelas, atau waktu. "
        "Jika siswa menulis nama di jawabannya, nama itu ikut terkirim.",
    },
}


def latest_reports(session: Session, classroom: Classroom) -> dict[str, AiReport]:
    rows = session.exec(
        select(AiReport)
        .where(AiReport.classroom_id == classroom.id)
        .order_by(AiReport.created_at.desc())
    )
    latest: dict[str, AiReport] = {}
    for row in rows:
        latest.setdefault(row.kind, row)
    return latest


def _render(request: Request, classroom: Classroom, kind: str, report, error=None, status=200):
    return templates.TemplateResponse(
        request,
        "ai.html",
        {
            "classroom": classroom,
            "kind": kind,
            "info": AI_KINDS[kind],
            "report": report,
            "error": error,
            "enabled": request.app.state.ai is not None,
        },
        status_code=status,
    )


@router.get("/{kind}", response_class=HTMLResponse)
def ai_page(kind: str, request: Request, session: Session = Depends(get_session)):
    classroom = current_classroom(request, session)
    if classroom is None:
        return to_login()
    if kind not in AI_KINDS:
        return templates.TemplateResponse(
            request, "pesan.html", {"message": "Halaman tidak ditemukan."}, status_code=404
        )
    return _render(request, classroom, kind, latest_reports(session, classroom).get(kind))


@router.post("/{kind}", response_class=HTMLResponse)
def ai_generate(kind: str, request: Request, session: Session = Depends(get_session)):
    classroom = current_classroom(request, session)
    if classroom is None:
        return to_login()
    if kind not in AI_KINDS:
        return templates.TemplateResponse(
            request, "pesan.html", {"message": "Halaman tidak ditemukan."}, status_code=404
        )
    previous = latest_reports(session, classroom).get(kind)

    client = request.app.state.ai
    if client is None:
        error = (
            "Fitur AI belum aktif. Isi GEMINI_API_KEY di berkas .env, lalu jalankan ulang server."
        )
        return _render(request, classroom, kind, previous, error, status=503)
    if not request.app.state.ai_limiter.allow(classroom.code):
        error = "Batas permintaan AI untuk kelas ini tercapai (10 per jam). Coba lagi nanti."
        return _render(request, classroom, kind, previous, error, status=429)

    frontend_dir = request.app.state.settings.frontend_dir
    if kind == "kesulitan":
        snapshot = class_snapshot(session, classroom, frontend_dir)
        if snapshot["jumlah_jawaban_tercatat"] == 0:
            error = "Belum ada jawaban siswa yang tercatat untuk dianalisis."
            return _render(request, classroom, kind, previous, error, status=400)
        user_prompt = class_analysis_prompt(snapshot)
    else:
        samples = explanation_samples(session, classroom, frontend_dir)
        if not samples:
            error = "Belum ada penjelasan siswa yang tercatat."
            return _render(request, classroom, kind, previous, error, status=400)
        user_prompt = explanations_prompt(samples)

    try:
        content = client.chat(system_prompt(), user_prompt)
    except AiError as error:
        return _render(request, classroom, kind, previous, str(error), status=502)

    used_model = getattr(client, "last_model", None) or client.model
    session.add(AiReport(classroom_id=classroom.id, kind=kind, content=content, model=used_model))
    session.commit()
    return RedirectResponse(f"/guru/ai/{kind}", status_code=303)
