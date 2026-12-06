"""
AmjChat - API.

Jalankan:  uvicorn main:app --reload --port 8000
Dokumentasi otomatis ada di http://localhost:8000/docs

Proses ini TIDAK pernah memanggil Whisper atau Gemini. Tugasnya hanya menyimpan
audio, menaruh baris di antrian, dan membalas status. Semua pekerjaan berat ada
di worker.py yang jalan sebagai proses terpisah.
"""

from __future__ import annotations

import hashlib
import logging
from contextlib import asynccontextmanager
from pathlib import Path

import psycopg
from fastapi import Depends, FastAPI, File, Form, HTTPException, UploadFile, status
from fastapi.middleware.cors import CORSMiddleware

import schemas as S
from auth import create_token, current_user, hash_password, verify_password
from config import settings
from db import pool, tx

log = logging.getLogger("amjchat.api")

# Pesan untuk user, dipetakan dari kode alasan yang ditulis worker.
REJECT_MESSAGES = {
    "audio_too_short": "Rekaman kurang dari 3 detik. Coba rekam ulang.",
    "too_few_words": "Tidak terdengar jawaban pada rekaman. Coba rekam ulang.",
    "mostly_silence": "Sebagian besar rekaman hening. Coba rekam ulang.",
    "audio_truncated": "Rekaman terpotong saat dikirim. Periksa koneksi lalu rekam ulang.",
}
FAILED_MESSAGE = "Evaluasi gagal diproses. Coba kirim ulang jawabanmu."

ALLOWED_AUDIO = {
    "audio/webm": ".webm", "video/webm": ".webm",
    "audio/ogg": ".ogg", "audio/mp4": ".m4a", "video/mp4": ".m4a",
    "audio/mpeg": ".mp3", "audio/wav": ".wav", "audio/x-wav": ".wav",
    "audio/aac": ".aac",
}


@asynccontextmanager
async def lifespan(app: FastAPI):
    pool.open()
    Path(settings.audio_dir).mkdir(parents=True, exist_ok=True)
    log.info("API siap, audio_dir=%s", settings.audio_dir)
    yield
    pool.close()


app = FastAPI(title="AmjChat API", version="1.0.0", lifespan=lifespan)

app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_list,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

API = "/api/v1"


@app.get("/health")
def health() -> dict:
    with tx() as cur:
        cur.execute("SELECT 1 AS ok;")
        cur.fetchone()
    return {"status": "ok"}


# Auth
@app.post(f"{API}/auth/register", response_model=S.TokenOut, status_code=201)
def register(body: S.RegisterIn) -> S.TokenOut:
    try:
        with tx() as cur:
            cur.execute(
                "INSERT INTO users (email, password_hash, full_name) "
                "VALUES (%s, %s, %s) RETURNING id;",
                [body.email.lower(), hash_password(body.password), body.full_name],
            )
            user_id = cur.fetchone()["id"]
    except psycopg.errors.UniqueViolation:
        raise HTTPException(409, "Email sudah terdaftar.") from None

    return S.TokenOut(
        access_token=create_token(user_id),
        expires_in_hours=settings.access_token_hours,
    )


@app.post(f"{API}/auth/login", response_model=S.TokenOut)
def login(body: S.LoginIn) -> S.TokenOut:
    with tx() as cur:
        cur.execute(
            "SELECT id, password_hash FROM users WHERE email = %s;",
            [body.email.lower()],
        )
        user = cur.fetchone()

    # Pesan yang sama untuk email tidak ada dan password salah, supaya tidak
    # membocorkan email mana yang terdaftar.
    if user is None or not verify_password(body.password, user["password_hash"]):
        raise HTTPException(401, "Email atau password salah.")

    return S.TokenOut(
        access_token=create_token(user["id"]),
        expires_in_hours=settings.access_token_hours,
    )


@app.get(f"{API}/me", response_model=S.UserOut)
def me(user: dict = Depends(current_user)) -> dict:
    return user


# Ujian
@app.post(f"{API}/exams", response_model=S.ExamStartOut, status_code=201)
def start_exam(user: dict = Depends(current_user)) -> S.ExamStartOut:
    with tx() as cur:
        cur.execute(
            "SELECT id, text, answer_seconds FROM questions "
            "WHERE is_active ORDER BY random() LIMIT %s;",
            [settings.questions_per_exam],
        )
        questions = cur.fetchall()

        if len(questions) < settings.questions_per_exam:
            raise HTTPException(
                503,
                f"Bank soal belum cukup: butuh {settings.questions_per_exam}, "
                f"tersedia {len(questions)}. Jalankan seed_questions.sql.",
            )

        # Soal yang ditetapkan DISIMPAN, bukan cuma dikirim ke klien. Tanpa ini
        # klien bisa mengirim jawaban untuk soal mana pun yang dia pilih.
        cur.execute(
            "INSERT INTO exam_sessions (user_id, question_ids) "
            "VALUES (%s, %s) RETURNING id, started_at;",
            [user["id"], [q["id"] for q in questions]],
        )
        session = cur.fetchone()

    return S.ExamStartOut(
        session_id=session["id"],
        started_at=session["started_at"],
        questions=[
            S.QuestionOut(
                order=i,
                question_id=q["id"],
                text=q["text"],
                answer_seconds=q["answer_seconds"],
            )
            for i, q in enumerate(questions, start=1)
        ],
    )


@app.post(
    f"{API}/exams/{{session_id}}/responses",
    response_model=S.UploadAcceptedOut,
    status_code=status.HTTP_202_ACCEPTED,
)
async def upload_response(
    session_id: int,
    question_order: int = Form(..., ge=1),
    audio: UploadFile = File(...),
    user: dict = Depends(current_user),
) -> S.UploadAcceptedOut:
    """
    Membalas 202 seketika. Endpoint ini TIDAK menunggu evaluasi selesai;
    kalau menunggu, request akan timeout dan user me-refresh halaman.
    Frontend lanjut polling GET /responses/{id}.
    """
    suffix = ALLOWED_AUDIO.get((audio.content_type or "").split(";")[0].strip())
    if suffix is None:
        raise HTTPException(
            415, f"Tipe audio tidak didukung: {audio.content_type!r}"
        )

    with tx() as cur:
        cur.execute(
            "SELECT status, question_ids FROM exam_sessions "
            "WHERE id = %s AND user_id = %s;",
            [session_id, user["id"]],
        )
        session = cur.fetchone()

    # 404, bukan 403: jangan bocorkan bahwa sesi milik orang lain itu ada.
    if session is None:
        raise HTTPException(404, "Sesi ujian tidak ditemukan.")
    if session["status"] != "in_progress":
        raise HTTPException(409, "Sesi ujian ini sudah ditutup.")

    qids = session["question_ids"]
    if question_order > len(qids):
        raise HTTPException(
            422, f"Sesi ini hanya punya {len(qids)} soal."
        )
    question_id = qids[question_order - 1]      # array Postgres mulai dari 1

    # Simpan sambil menghitung sha256, tanpa memuat seluruh file ke memori.
    folder = Path(settings.audio_dir) / str(session_id)
    folder.mkdir(parents=True, exist_ok=True)
    path = folder / f"{question_order}{suffix}"

    digest = hashlib.sha256()
    size = 0
    limit = settings.max_upload_mb * 1024 * 1024
    try:
        with path.open("wb") as fh:
            while chunk := await audio.read(1024 * 1024):
                size += len(chunk)
                if size > limit:
                    raise HTTPException(
                        413, f"Audio melebihi {settings.max_upload_mb} MB."
                    )
                digest.update(chunk)
                fh.write(chunk)
    except HTTPException:
        path.unlink(missing_ok=True)
        raise

    if size == 0:
        path.unlink(missing_ok=True)
        raise HTTPException(422, "File audio kosong.")

    try:
        with tx() as cur:
            cur.execute(
                "INSERT INTO responses "
                "(session_id, question_id, question_order, audio_path, audio_sha256) "
                "VALUES (%s, %s, %s, %s, %s) RETURNING id;",
                [session_id, question_id, question_order,
                 str(path.resolve()), digest.hexdigest()],
            )
            response_id = cur.fetchone()["id"]
    except psycopg.errors.UniqueViolation:
        # UNIQUE (session_id, question_order) menangkap klik submit dua kali.
        raise HTTPException(409, "Jawaban untuk soal ini sudah dikirim.") from None

    return S.UploadAcceptedOut(response_id=response_id)


@app.get(f"{API}/responses/{{response_id}}", response_model=S.ResponseOut)
def get_response(
    response_id: int, user: dict = Depends(current_user)
) -> S.ResponseOut:
    """Dipanggil frontend tiap 2 detik sampai status bukan uploaded/processing."""
    with tx() as cur:
        cur.execute(
            "SELECT r.id, r.status, r.question_order, r.transcript, r.scores, "
            "       r.acoustic, r.feedback, r.error_message "
            "FROM responses r "
            "JOIN exam_sessions s ON s.id = r.session_id "
            "WHERE r.id = %s AND s.user_id = %s;",
            [response_id, user["id"]],
        )
        row = cur.fetchone()

    if row is None:
        raise HTTPException(404, "Jawaban tidak ditemukan.")

    out = S.ResponseOut(
        response_id=row["id"],
        status=row["status"],
        question_order=row["question_order"],
    )

    if row["status"] == "scored":
        out.transcript = row["transcript"]
        out.feedback = row["feedback"]
        out.scores = S.ScoresOut(**row["scores"])
        if row["acoustic"]:
            known = S.MetricsOut.model_fields.keys()
            out.metrics = S.MetricsOut(
                **{k: v for k, v in row["acoustic"].items() if k in known}
            )
    elif row["status"] == "rejected":
        out.reason = row["error_message"]
        out.message = REJECT_MESSAGES.get(
            row["error_message"] or "", "Rekaman tidak bisa dinilai. Coba rekam ulang."
        )
    elif row["status"] == "failed":
        out.message = FAILED_MESSAGE

    return out


@app.post(f"{API}/exams/{{session_id}}/finish", response_model=S.ExamFinishOut)
def finish_exam(
    session_id: int, user: dict = Depends(current_user)
) -> S.ExamFinishOut:
    """
    Menutup sesi dan menghitung total. Jawaban yang masih diproses dihitung
    sebagai pending; sesi hanya ditutup kalau sudah tidak ada yang pending.
    """
    with tx() as cur:
        cur.execute(
            "SELECT status FROM exam_sessions WHERE id = %s AND user_id = %s;",
            [session_id, user["id"]],
        )
        if cur.fetchone() is None:
            raise HTTPException(404, "Sesi ujian tidak ditemukan.")

        cur.execute(
            "SELECT "
            "  count(*) FILTER (WHERE status = 'scored')                  AS scored, "
            "  count(*) FILTER (WHERE status IN ('uploaded','processing')) AS pending, "
            "  avg((scores->>'overall')::numeric) FILTER (WHERE status = 'scored') AS avg "
            "FROM responses WHERE session_id = %s;",
            [session_id],
        )
        agg = cur.fetchone()

        if agg["pending"]:
            return S.ExamFinishOut(
                session_id=session_id,
                status="in_progress",
                total_score=None,
                scored_count=agg["scored"],
                pending_count=agg["pending"],
            )

        total = round(float(agg["avg"]), 1) if agg["avg"] is not None else None
        cur.execute(
            "UPDATE exam_sessions SET status = 'finished', finished_at = now(), "
            "total_score = %s WHERE id = %s;",
            [total, session_id],
        )

    return S.ExamFinishOut(
        session_id=session_id,
        status="finished",
        total_score=total,
        scored_count=agg["scored"],
        pending_count=0,
    )


# Dashboard
@app.get(f"{API}/me/sessions", response_model=list[S.SessionOut])
def my_sessions(
    limit: int = 20, user: dict = Depends(current_user)
) -> list[S.SessionOut]:
    with tx() as cur:
        cur.execute(
            "SELECT s.id, s.started_at, s.finished_at, s.status, s.total_score, "
            "       count(r.id) AS question_count "
            "FROM exam_sessions s "
            "LEFT JOIN responses r ON r.session_id = s.id "
            "WHERE s.user_id = %s "
            "GROUP BY s.id ORDER BY s.started_at DESC LIMIT %s;",
            [user["id"], min(limit, 100)],
        )
        rows = cur.fetchall()

    return [
        S.SessionOut(
            session_id=r["id"],
            started_at=r["started_at"],
            finished_at=r["finished_at"],
            status=r["status"],
            total_score=float(r["total_score"]) if r["total_score"] is not None else None,
            question_count=r["question_count"],
        )
        for r in rows
    ]


@app.get(f"{API}/me/progress", response_model=S.ProgressOut)
def my_progress(
    weeks: int = 4, user: dict = Depends(current_user)
) -> S.ProgressOut:
    """
    Agregat dihitung dengan SQL, bukan dengan menarik semua sesi ke Python.
    Grafik "Your Progress" di dashboard memakai `series`.
    """
    weeks = max(1, min(weeks, 52))
    with tx() as cur:
        cur.execute(
            "SELECT count(*) AS n, avg(total_score) AS avg, max(total_score) AS best "
            "FROM exam_sessions "
            "WHERE user_id = %s AND status = 'finished' AND total_score IS NOT NULL;",
            [user["id"]],
        )
        agg = cur.fetchone()

        cur.execute(
            "SELECT date_trunc('week', started_at) AS wk, avg(total_score) AS score "
            "FROM exam_sessions "
            "WHERE user_id = %s AND status = 'finished' AND total_score IS NOT NULL "
            "  AND started_at >= now() - make_interval(weeks => %s) "
            "GROUP BY wk ORDER BY wk;",
            [user["id"], weeks],
        )
        rows = cur.fetchall()

    return S.ProgressOut(
        completed_exams=agg["n"],
        average_score=round(float(agg["avg"]), 1) if agg["avg"] is not None else None,
        best_score=round(float(agg["best"]), 1) if agg["best"] is not None else None,
        series=[
            S.ProgressPoint(
                label=r["wk"].strftime("%d %b"), score=round(float(r["score"]), 1)
            )
            for r in rows
        ],
    )
