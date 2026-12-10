"""
AmjChat - worker evaluasi.

Proses terpisah dari FastAPI. Jalankan dengan:

    python worker.py

FastAPI hanya menyimpan audio dan INSERT baris `responses` berstatus
'uploaded'. Worker ini yang mengerjakan semuanya:

    claim job -> ffmpeg -> faster-whisper -> guard -> librosa -> Gemini -> simpan

Antrian memakai PostgreSQL (FOR UPDATE SKIP LOCKED), bukan Redis/Celery.
Boleh menjalankan beberapa worker sekaligus; SKIP LOCKED menjamin satu job
tidak diambil dua kali.
"""

from __future__ import annotations

import json
import logging
import os
import signal
import subprocess
import tempfile
import time
from pathlib import Path

import psycopg
from dotenv import load_dotenv
from psycopg.rows import dict_row
from psycopg.types.json import Jsonb

# WAJIB dipanggil sebelum baris mana pun membaca os.environ. pydantic-settings
# di config.py memang membaca .env, tapi hasilnya hanya masuk ke objek settings,
# TIDAK ke os.environ. Worker membaca DATABASE_URL langsung dari environment,
# dan genai.Client() di scoring.py mencari GEMINI_API_KEY di sana juga. Tanpa
# baris ini, .env tidak berpengaruh apa-apa untuk keduanya.
load_dotenv()

import analysis
import scoring
import speech_model

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s %(levelname)s %(message)s",
)
log = logging.getLogger("amjchat.worker")

DATABASE_URL = os.environ["DATABASE_URL"]
ENGINE_VERSION = os.getenv("ENGINE_VERSION", "fw-small-v1|gemini-flash|rubric-v1|acoustic-v2")

WHISPER_MODEL = os.getenv("WHISPER_MODEL", "small")
WHISPER_DEVICE = os.getenv("WHISPER_DEVICE", "cpu")
WHISPER_COMPUTE = os.getenv("WHISPER_COMPUTE", "int8")

POLL_INTERVAL_SEC = 2.0
STALE_LOCK_MINUTES = 5
MAX_ATTEMPTS = 3

# Guard sebelum memanggil Whisper atau Gemini.
MIN_DURATION_MS = 3000
MIN_WORDS = 5
MIN_SPEECH_RATIO = 0.20
# Hasil konversi di bawah 90% durasi yang tertulis di header sumber berarti
# file terpotong saat upload.
MIN_DURATION_RATIO = 0.90

_running = True


# Model Whisper dimuat SEKALI. Kalau dimuat di dalam fungsi proses-job, tiap
# job jadi sepuluh kali lebih lambat karena model di-load ulang terus.
_model = None


def whisper():
    global _model
    if _model is None:
        from faster_whisper import WhisperModel

        log.info(
            "memuat model whisper %s (%s, %s)",
            WHISPER_MODEL, WHISPER_DEVICE, WHISPER_COMPUTE,
        )
        _model = WhisperModel(
            WHISPER_MODEL, device=WHISPER_DEVICE, compute_type=WHISPER_COMPUTE
        )
    return _model


# Audio
def probe_duration(path: str) -> float:
    out = subprocess.run(
        ["ffprobe", "-v", "error", "-show_entries", "format=duration",
         "-of", "default=noprint_wrappers=1:nokey=1", path],
        check=True,
        capture_output=True,
        text=True,
    )
    return float(out.stdout.strip())


def to_wav(src: str, dst: str) -> tuple[float, float]:
    """
    MediaRecorder menghasilkan webm/opus di Chrome tapi mp4/aac di Safari.
    Whisper dan librosa paling aman dengan WAV 16 kHz mono, jadi konversi di
    sini, bukan di browser.

    Mengembalikan (durasi_hasil, durasi_menurut_header_sumber).

    PENTING: pada upload yang terpotong (koneksi putus saat kirim), ffmpeg
    TIDAK keluar dengan error. Ia hanya mencetak peringatan "File ended
    prematurely", keluar dengan kode 0, dan menghasilkan audio separuh. Jadi
    check=True saja tidak cukup; pemanggil harus membandingkan kedua durasi.
    Tanpa pemeriksaan itu, user dinilai dari separuh jawabannya tanpa ada
    tanda apa pun bahwa sesuatu salah.
    """
    declared = probe_duration(src)       # dari header sumber
    subprocess.run(
        ["ffmpeg", "-y", "-i", src, "-ar", "16000", "-ac", "1",
         "-c:a", "pcm_s16le", dst],
        check=True,
        capture_output=True,
    )
    return probe_duration(dst), declared


def transcribe(wav_path: str) -> tuple[str, list[dict]]:
    """
    vad_filter sengaja TIDAK dinyalakan: VAD memangkas hening, padahal hening
    justru data yang kita ukur untuk fluency.
    """
    segments, _info = whisper().transcribe(
        wav_path,
        language="en",
        word_timestamps=True,
        vad_filter=False,
    )

    words: list[dict] = []
    parts: list[str] = []
    for segment in segments:          # generator: transkripsi jalan di sini
        parts.append(segment.text)
        for w in segment.words or []:
            words.append({
                "word": w.word.strip(),
                "start": round(w.start, 3),
                "end": round(w.end, 3),
                "probability": round(w.probability, 3),
            })

    return "".join(parts).strip(), words


# Antrian
CLAIM_SQL = f"""
UPDATE responses
SET status = 'processing',
    locked_at = now(),
    attempts = attempts + 1
WHERE id = (
  SELECT id FROM responses
  WHERE status = 'uploaded'
     OR (status = 'processing'
         AND locked_at < now() - interval '{STALE_LOCK_MINUTES} minutes')
  ORDER BY created_at
  FOR UPDATE SKIP LOCKED
  LIMIT 1
)
RETURNING id, session_id, question_id, audio_path, audio_sha256, attempts;
"""

CACHE_SQL = """
SELECT transcript, word_timings, acoustic, scores, feedback
FROM responses
WHERE audio_sha256 = %s AND engine_version = %s AND status = 'scored'
LIMIT 1;
"""

QUESTION_SQL = "SELECT text FROM questions WHERE id = %s;"


def claim(conn) -> dict | None:
    with conn.cursor(row_factory=dict_row) as cur:
        cur.execute(CLAIM_SQL)
        row = cur.fetchone()
    conn.commit()
    return row


def finish(conn, response_id: int, **fields) -> None:
    cols = ", ".join(f"{k} = %s" for k in fields)
    values = [
        Jsonb(v) if isinstance(v, (dict, list)) else v for v in fields.values()
    ]
    with conn.cursor() as cur:
        cur.execute(
            f"UPDATE responses SET {cols}, scored_at = now() WHERE id = %s;",
            [*values, response_id],
        )
    conn.commit()


def reject(conn, response_id: int, reason: str) -> None:
    log.info("response %s ditolak: %s", response_id, reason)
    with conn.cursor() as cur:
        cur.execute(
            "UPDATE responses SET status = 'rejected', error_message = %s "
            "WHERE id = %s;",
            [reason, response_id],
        )
    conn.commit()


def fail(conn, response_id: int, attempts: int, err: str) -> None:
    """Habis percobaan -> failed. Belum habis -> balik ke antrian."""
    final = attempts >= MAX_ATTEMPTS
    status = "failed" if final else "uploaded"
    log.warning(
        "response %s error (percobaan %s/%s) -> %s: %s",
        response_id, attempts, MAX_ATTEMPTS, status, err,
    )
    with conn.cursor() as cur:
        cur.execute(
            "UPDATE responses SET status = %s, error_message = %s, "
            "locked_at = NULL WHERE id = %s;",
            [status, err[:500], response_id],
        )
    conn.commit()


# Satu job
def process(conn, job: dict) -> None:
    rid = job["id"]
    log.info("memproses response %s", rid)

    # Cache: audio sama + engine sama = skor sama. Tidak perlu panggil API lagi.
    with conn.cursor(row_factory=dict_row) as cur:
        cur.execute(CACHE_SQL, [job["audio_sha256"], ENGINE_VERSION])
        cached = cur.fetchone()
    if cached:
        log.info("response %s memakai cache", rid)
        finish(conn, rid, status="scored", engine_version=ENGINE_VERSION, **cached)
        return

    with tempfile.TemporaryDirectory() as tmp:
        wav = str(Path(tmp) / "audio.wav")
        audio_sec, declared_sec = to_wav(job["audio_path"], wav)

        if declared_sec > 0 and audio_sec < declared_sec * MIN_DURATION_RATIO:
            log.warning(
                "response %s terpotong: header %.1fs, terkonversi %.1fs",
                rid, declared_sec, audio_sec,
            )
            reject(conn, rid, "audio_truncated")
            return

        if audio_sec * 1000 < MIN_DURATION_MS:
            reject(conn, rid, "audio_too_short")
            return

        transcript, words = transcribe(wav)

        if len(words) < MIN_WORDS:
            reject(conn, rid, "too_few_words")
            return

        metrics = analysis.speech_metrics(words, audio_sec)
        if metrics.speech_ratio < MIN_SPEECH_RATIO:
            reject(conn, rid, "mostly_silence")
            return

        acoustic = analysis.acoustic_features(wav)

        # Harus di dalam blok ini: berkas wav dihapus saat blok selesai.
        model_scores = speech_model.score_audio(wav)

    with conn.cursor(row_factory=dict_row) as cur:
        cur.execute(QUESTION_SQL, [job["question_id"]])
        question = cur.fetchone()["text"]

    grammar = scoring.score_grammar(question, transcript)
    vocabulary = scoring.score_vocabulary(question, transcript)

    scores = {
        "fluency": analysis.fluency_score(metrics),
        "intonation": analysis.intonation_score(acoustic),
        "grammar": float(grammar.score),
        "vocabulary": float(vocabulary.score),
    }

    # Model terlatih, kalau checkpoint-nya ada. Dua dimensi diambil darinya:
    #
    #   pronunciation - dimensi BARU. Sebelum ada model, ini tidak bisa
    #       dinilai sama sekali; librosa tidak punya model fonem.
    #   intonation    - menggantikan heuristik f0, karena model dilatih pada
    #       skor prosodi dari lima pakar manusia.
    #
    # fluency sengaja TETAP dari hitungan timestamp, bukan dari model. Model
    # hanya memberi angka; hitungan timestamp bisa menyebut alasannya
    # ("12 jeda panjang, 89 kata per menit"), dan itu yang berguna bagi user.
    if model_scores:
        if "accuracy" in model_scores:
            scores["pronunciation"] = model_scores["accuracy"]
        if "prosodic" in model_scores:
            scores["intonation"] = model_scores["prosodic"]

    # Total dihitung di sini, tidak pernah diminta ke LLM.
    scores["overall"] = analysis.overall_score(scores)

    feedback = " ".join([
        analysis.build_feedback(metrics, scores),
        grammar.reason,
        vocabulary.reason,
    ])

    finish(
        conn, rid,
        status="scored",
        transcript=transcript,
        word_timings=words,
        duration_ms=int(audio_sec * 1000),
        acoustic={**metrics.as_dict(), **acoustic.as_dict(),
                  **({'model_raw': model_scores} if model_scores else {})},
        scores=scores,
        feedback=feedback,
        engine_version=ENGINE_VERSION,
    )
    log.info("response %s selesai, overall %s", rid, scores["overall"])


# Loop
def stop(signum, frame):
    global _running
    log.info("sinyal %s diterima, berhenti setelah job ini selesai", signum)
    _running = False


def main() -> None:
    signal.signal(signal.SIGINT, stop)
    signal.signal(signal.SIGTERM, stop)

    whisper()  # muat model sebelum job pertama, bukan di tengah job
    if speech_model.available():
        log.info("model penilaian terlatih aktif")
    else:
        log.info("model penilaian belum ada, memakai rumus heuristik")

    with psycopg.connect(DATABASE_URL, autocommit=False) as conn:
        log.info("worker siap, engine_version=%s", ENGINE_VERSION)
        while _running:
            job = claim(conn)
            if job is None:
                time.sleep(POLL_INTERVAL_SEC)
                continue
            try:
                process(conn, job)
            except Exception as exc:          # noqa: BLE001
                conn.rollback()
                fail(conn, job["id"], job["attempts"], f"{type(exc).__name__}: {exc}")

    log.info("worker berhenti")


if __name__ == "__main__":
    main()
