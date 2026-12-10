"""
Fixture bersama untuk seluruh test AmjChat.

Test dibagi dua jenis:

  **Unit** - rumus dan logika murni. Jalan di mana saja, tanpa database.
  **Integrasi** - endpoint API. Butuh PostgreSQL, dan DILEWATI otomatis
      kalau TEST_DATABASE_URL tidak diisi.

Jalankan yang unit saja:

    pytest

Jalankan semuanya, termasuk integrasi:

    createdb amjchat_test
    TEST_DATABASE_URL=postgresql://postgres@localhost/amjchat_test pytest

Database test DIKOSONGKAN sebelum tiap test. Jangan pernah arahkan
TEST_DATABASE_URL ke database yang berisi data sungguhan.
"""

from __future__ import annotations

import os
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

TEST_DSN = os.getenv("TEST_DATABASE_URL")
NO_DB = pytest.mark.skipif(
    not TEST_DSN, reason="butuh TEST_DATABASE_URL (lihat tests/conftest.py)"
)

# Env harus diisi SEBELUM config.py diimpor, karena pydantic-settings
# membaca environment saat impor.
if TEST_DSN:
    os.environ["DATABASE_URL"] = TEST_DSN
    os.environ.setdefault("JWT_SECRET", "secret-khusus-test-jangan-dipakai-produksi")
    os.environ.setdefault("AUDIO_DIR", tempfile.mkdtemp(prefix="amjchat_test_audio_"))


def _psql(sql_file: Path) -> None:
    subprocess.run(
        ["psql", TEST_DSN, "-v", "ON_ERROR_STOP=1", "-q", "-f", str(sql_file)],
        check=True, capture_output=True,
    )


@pytest.fixture(scope="session")
def schema():
    """Pasang schema dan seed soal sekali per sesi test."""
    if not TEST_DSN:
        pytest.skip("butuh TEST_DATABASE_URL")

    import psycopg

    with psycopg.connect(TEST_DSN, autocommit=True) as cn, cn.cursor() as cur:
        cur.execute("DROP SCHEMA public CASCADE; CREATE SCHEMA public;")

    _psql(ROOT / "schema.sql")
    _psql(ROOT / "seed_questions.sql")
    return TEST_DSN


@pytest.fixture(scope="session")
def client(schema):
    """
    TestClient FastAPI, SATU untuk seluruh sesi test.

    Harus session-scoped: lifespan aplikasi memanggil pool.close() saat
    shutdown, dan ConnectionPool psycopg tidak bisa dibuka ulang setelah
    ditutup. Kalau fixture ini function-scoped, test pertama lolos lalu
    semua sisanya mati dengan PoolClosed.
    """
    from fastapi.testclient import TestClient

    import main

    with TestClient(main.app) as c:
        yield c


@pytest.fixture
def db(schema):
    """
    Koneksi langsung ke database, tabel dikosongkan sebelum tiap test.

    Dipakai untuk memeriksa isi tabel dan untuk meniru pekerjaan worker.
    """
    import psycopg
    from psycopg.rows import dict_row

    with psycopg.connect(TEST_DSN, autocommit=True, row_factory=dict_row) as cn:
        with cn.cursor() as cur:
            cur.execute(
                "TRUNCATE users, exam_sessions, responses RESTART IDENTITY CASCADE;"
            )
        yield cn


@pytest.fixture
def user(client, db):
    """
    User terdaftar, mengembalikan header Authorization siap pakai.

    Bergantung pada `db` supaya tabel dikosongkan lebih dulu - kalau tidak,
    registrasi gagal 409 karena email dari test sebelumnya masih ada.
    """
    r = client.post("/api/v1/auth/register", json={
        "email": "uji@test.ac.id",
        "password": "rahasia123",
        "full_name": "Pengguna Uji",
    })
    assert r.status_code == 201, r.text
    return {"Authorization": f"Bearer {r.json()['access_token']}"}


def _need_ffmpeg():
    # shutil.which, bukan perintah "which". Windows tidak punya "which", jadi
    # subprocess-nya melempar FileNotFoundError dan test jadi error, bukan
    # dilewati seperti yang dimaksud.
    if shutil.which("ffmpeg") is None:
        pytest.skip("butuh ffmpeg di PATH")


@pytest.fixture
def audio(tmp_path):
    """
    Berkas webm/opus - bentuk yang dikirim browser.
    Dipakai test upload API.
    """
    _need_ffmpeg()
    path = tmp_path / "a.webm"
    subprocess.run(
        ["ffmpeg", "-hide_banner", "-loglevel", "error", "-y",
         "-f", "lavfi", "-i", "sine=frequency=220:duration=6:sample_rate=48000",
         "-c:a", "libopus", "-ac", "1", str(path)],
        check=True, capture_output=True,
    )
    return path


@pytest.fixture
def wav(tmp_path):
    """
    WAV 16 kHz mono - bentuk SETELAH dikonversi worker.

    Dipisah dari fixture `audio` dengan sengaja: librosa membaca lewat
    libsndfile, yang tidak mengenal webm/opus. Jadi semua yang memakai
    librosa (analysis.acoustic_features, speech_model.score_audio) hanya
    boleh menerima WAV hasil to_wav(), bukan berkas unggahan mentah.
    """
    _need_ffmpeg()
    path = tmp_path / "a.wav"
    subprocess.run(
        ["ffmpeg", "-hide_banner", "-loglevel", "error", "-y",
         "-f", "lavfi", "-i", "sine=frequency=220:duration=6:sample_rate=16000",
         "-ac", "1", "-c:a", "pcm_s16le", str(path)],
        check=True, capture_output=True,
    )
    return path


def words(seq):
    """Bantu bikin word_timings: [(kata, mulai, selesai), ...]"""
    return [{"word": w, "start": s, "end": e, "probability": 0.9}
            for w, s, e in seq]


def even_speech(n_words, wpm, pauses=0, fillers=0):
    """
    Bangun word_timings sintetis dengan kecepatan, jeda, dan kata pengisi
    yang ditentukan. Dipakai untuk menguji rumus kelancaran pada rentang
    penutur yang berbeda.
    """
    speaking = n_words / (wpm / 60.0)
    gap = (speaking - n_words * 0.30) / max(n_words - 1, 1)
    fi = set(range(0, n_words, max(n_words // fillers, 1))) if fillers else set()
    pi = set(range(1, n_words, max(n_words // pauses, 1))) if pauses else set()

    out, t = [], 0.0
    for i in range(n_words):
        out.append(("um" if i in fi else f"w{i}", round(t, 3), round(t + 0.30, 3)))
        t += 0.30 + (1.1 if i in pi else gap)
    return words(out), round(t + 1.5, 2)
