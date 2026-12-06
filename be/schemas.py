"""AmjChat - bentuk request dan response. Inilah kontrak untuk frontend."""

from __future__ import annotations

from datetime import datetime

from pydantic import BaseModel, EmailStr, Field


# Auth
class RegisterIn(BaseModel):
    email: EmailStr
    password: str = Field(min_length=8, max_length=128)
    full_name: str = Field(min_length=1, max_length=120)


class LoginIn(BaseModel):
    email: EmailStr
    password: str


class TokenOut(BaseModel):
    access_token: str
    token_type: str = "bearer"
    expires_in_hours: int


class UserOut(BaseModel):
    id: int
    email: str
    full_name: str
    created_at: datetime


# Ujian
class QuestionOut(BaseModel):
    order: int
    question_id: int
    text: str
    answer_seconds: int


class ExamStartOut(BaseModel):
    session_id: int
    started_at: datetime
    questions: list[QuestionOut]


class UploadAcceptedOut(BaseModel):
    """202: audio diterima, evaluasi berjalan di worker."""

    response_id: int
    status: str = "uploaded"


class ScoresOut(BaseModel):
    fluency: float
    grammar: float
    vocabulary: float
    intonation: float
    overall: float


class MetricsOut(BaseModel):
    audio_sec: float
    speaking_sec: float
    word_count: int
    words_per_minute: float
    long_pauses: int
    long_pause_sec: float
    fillers: int
    fillers_per_100w: float
    speech_ratio: float


class ResponseOut(BaseModel):
    """
    Satu bentuk untuk semua keadaan; field yang belum ada bernilai null.
    Frontend cukup membaca `status` untuk tahu apa yang harus ditampilkan.
    """

    response_id: int
    status: str
    question_order: int
    transcript: str | None = None
    scores: ScoresOut | None = None
    metrics: MetricsOut | None = None
    feedback: str | None = None
    reason: str | None = None
    message: str | None = None


class ExamFinishOut(BaseModel):
    session_id: int
    status: str
    total_score: float | None
    scored_count: int
    pending_count: int


class SessionOut(BaseModel):
    session_id: int
    started_at: datetime
    finished_at: datetime | None
    status: str
    total_score: float | None
    question_count: int


class ProgressPoint(BaseModel):
    label: str
    score: float


class ProgressOut(BaseModel):
    completed_exams: int
    average_score: float | None
    best_score: float | None
    series: list[ProgressPoint]
