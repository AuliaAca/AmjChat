"""
AmjChat - penilaian grammar dan vocabulary lewat LLM.

Empat aturan supaya skor konsisten (penting: produk ini bernama "exam",
kalau jawaban sama dapat 92 lalu 78 kredibilitasnya habis):

  1. temperature = 0 dan structured output lewat JSON Schema.
  2. Rubrik dengan contoh jangkar 90/70/50. Tanpa jangkar, LLM selalu
     condong ke angka 80-an apa pun inputnya.
  3. Satu call satu dimensi. Diminta sekaligus, skornya saling tarik ke tengah.
  4. Cache di pemanggil, berdasarkan audio_sha256 + ENGINE_VERSION.
"""

from __future__ import annotations

import os

from google import genai
from pydantic import BaseModel, Field

# Nama model berubah cukup sering. Cek daftar model terkini di
# https://ai.google.dev/gemini-api/docs/models sebelum deploy; jangan menyalin
# nama model dari tutorial lama.
# Nama model berubah dari waktu ke waktu, dan model lama bisa ditutup untuk
# proyek baru. Kalau dapat 404, jalankan cek_gemini.py --daftar untuk melihat
# apa yang tersedia di akunmu, lalu pasang GEMINI_MODEL di .env.
MODEL = os.getenv("GEMINI_MODEL", "gemini-3.5-flash")

_client: genai.Client | None = None


def client() -> genai.Client:
    """Satu klien dipakai ulang; GEMINI_API_KEY dibaca dari environment."""
    global _client
    if _client is None:
        _client = genai.Client()
    return _client


class DimensionScore(BaseModel):
    score: int = Field(ge=0, le=100, description="Skor 0-100 untuk dimensi ini saja.")
    reason: str = Field(description="Satu kalimat bahasa Indonesia, maksimal 25 kata.")
    examples: list[str] = Field(
        default_factory=list,
        description="Maksimal 3 kutipan pendek dari transkrip yang mendasari skor.",
    )


GRAMMAR_RUBRIC = """\
Nilai HANYA tata bahasa pada transkrip jawaban lisan di bawah. Abaikan
pelafalan, kelancaran, dan pilihan kata. Transkrip berasal dari ucapan
spontan, jadi kalimat yang agak longgar itu wajar; jangan menilainya seperti
tulisan formal.

Jangkar penilaian:
- 90: struktur kalimat benar konsisten, variasi tense tepat, paling banyak
  satu kesalahan kecil. Contoh: "I've been studying design for three years,
  and next year I want to apply for a master's program abroad."
- 70: dapat dipahami, tetapi ada kesalahan berulang pada satu pola, misalnya
  subject-verb agreement atau artikel. Contoh: "I study design since three
  year and I want apply master program."
- 50: kesalahan menumpuk sampai mengganggu pemahaman, susunan kalimat sering
  rusak. Contoh: "Me study design, want go master, three year already."
"""

VOCABULARY_RUBRIC = """\
Nilai HANYA kekayaan dan ketepatan kosakata pada transkrip di bawah. Abaikan
tata bahasa, pelafalan, dan kelancaran.

Jangkar penilaian:
- 90: kata-kata tepat sasaran dan bervariasi, ada beberapa istilah spesifik
  atau kolokasi yang wajar. Contoh: "I'd like to specialise in accessibility
  research, particularly for low-vision users."
- 70: kosakata memadai tetapi umum dan berulang; banyak kata serbaguna seperti
  "good", "thing", "very". Contoh: "I want to do a good job in design things
  because design is very good for people."
- 50: kosakata sangat terbatas, kata yang sama diulang terus, beberapa kata
  dipakai dengan makna keliru.
"""


def _score_dimension(rubric: str, question: str, transcript: str) -> DimensionScore:
    prompt = (
        f"{rubric}\n"
        f"Pertanyaan yang dijawab: {question}\n\n"
        f"Transkrip jawaban:\n\"\"\"\n{transcript}\n\"\"\"\n"
    )

    response = client().models.generate_content(
        model=MODEL,
        contents=prompt,
        config={
            "temperature": 0,
            # Nama field harus persis seperti ini. GenerateContentConfig
            # menolak field asing, jadi "response_format" bikin crash sebelum
            # permintaan dikirim.
            "response_mime_type": "application/json",
            "response_schema": DimensionScore,
        },
    )
    return DimensionScore.model_validate_json(response.text)


def score_grammar(question: str, transcript: str) -> DimensionScore:
    return _score_dimension(GRAMMAR_RUBRIC, question, transcript)


def score_vocabulary(question: str, transcript: str) -> DimensionScore:
    return _score_dimension(VOCABULARY_RUBRIC, question, transcript)
