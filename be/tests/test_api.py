"""
Endpoint API - test integrasi, butuh PostgreSQL.

Dilewati otomatis kalau TEST_DATABASE_URL tidak diisi. Cara menjalankan ada
di tests/conftest.py.

Fokus test di sini bukan jalur bahagia saja, tapi hal yang merugikan kalau
rusak diam-diam: kebocoran data antar pengguna, dan klien yang bisa memilih
soal sendiri.
"""

from __future__ import annotations

import pytest

from conftest import NO_DB

pytestmark = NO_DB

API = "/api/v1"


# Auth
def test_registrasi_dan_login(client, db):
    r = client.post(f"{API}/auth/register", json={
        "email": "baru@test.ac.id", "password": "rahasia123", "full_name": "Baru"})
    assert r.status_code == 201
    assert "access_token" in r.json()

    r = client.post(f"{API}/auth/login",
                    json={"email": "baru@test.ac.id", "password": "rahasia123"})
    assert r.status_code == 200


def test_email_ganda_ditolak(client, user):
    r = client.post(f"{API}/auth/register", json={
        "email": "uji@test.ac.id", "password": "rahasia123", "full_name": "Kembar"})
    assert r.status_code == 409


def test_password_pendek_ditolak(client, db):
    r = client.post(f"{API}/auth/register", json={
        "email": "x@test.ac.id", "password": "pendek", "full_name": "X"})
    assert r.status_code == 422


def test_email_tidak_terdaftar_dan_password_salah_pesannya_sama(client, user):
    """Pesan harus identik, supaya tidak bocor email mana yang terdaftar."""
    a = client.post(f"{API}/auth/login",
                    json={"email": "uji@test.ac.id", "password": "SALAH"})
    b = client.post(f"{API}/auth/login",
                    json={"email": "tidakada@test.ac.id", "password": "rahasia123"})

    assert a.status_code == b.status_code == 401
    assert a.json()["detail"] == b.json()["detail"]


@pytest.mark.parametrize("header", [None, {"Authorization": "Bearer ngawur"}])
def test_endpoint_terlindungi_menolak_tanpa_token_valid(client, db, header):
    assert client.get(f"{API}/me", headers=header).status_code == 401


def test_profil_tidak_membocorkan_hash_password(client, user):
    assert "password_hash" not in client.get(f"{API}/me", headers=user).text


# Memulai ujian
def test_mulai_ujian_memberi_lima_soal_unik(client, user):
    r = client.post(f"{API}/exams", headers=user)
    assert r.status_code == 201

    q = r.json()["questions"]
    assert len(q) == 5
    assert [x["order"] for x in q] == [1, 2, 3, 4, 5]
    assert len({x["question_id"] for x in q}) == 5


def test_soal_yang_ditetapkan_disimpan_di_database(client, user, db):
    sid = client.post(f"{API}/exams", headers=user).json()["session_id"]

    with db.cursor() as cur:
        cur.execute(
            "SELECT array_length(question_ids, 1) AS n FROM exam_sessions WHERE id = %s;",
            [sid])
        assert cur.fetchone()["n"] == 5


# Upload jawaban
def kirim(client, headers, sid, order, audio, ctype="audio/webm"):
    with open(audio, "rb") as f:
        return client.post(f"{API}/exams/{sid}/responses", headers=headers,
                           data={"question_order": order},
                           files={"audio": ("a.webm", f, ctype)})


def test_upload_dibalas_202_tanpa_menunggu_evaluasi(client, user, audio):
    sid = client.post(f"{API}/exams", headers=user).json()["session_id"]
    r = kirim(client, user, sid, 1, audio)

    assert r.status_code == 202, r.text
    assert r.json()["status"] == "uploaded"


def test_submit_dua_kali_untuk_soal_sama_ditolak(client, user, audio):
    sid = client.post(f"{API}/exams", headers=user).json()["session_id"]
    kirim(client, user, sid, 1, audio)
    assert kirim(client, user, sid, 1, audio).status_code == 409


def test_tipe_berkas_tidak_didukung_ditolak(client, user, audio):
    sid = client.post(f"{API}/exams", headers=user).json()["session_id"]
    assert kirim(client, user, sid, 1, audio, "application/pdf").status_code == 415


def test_nomor_soal_di_luar_jangkauan_ditolak(client, user, audio):
    sid = client.post(f"{API}/exams", headers=user).json()["session_id"]
    assert kirim(client, user, sid, 99, audio).status_code == 422


def test_question_id_diambil_dari_database_bukan_dari_klien(client, user, audio, db):
    """
    Celah yang pernah ada: klien bisa mengirim question_id apa pun, termasuk
    menukar soal sulit dengan soal mudah lalu dinilai seolah menjawab yang
    sulit. Sekarang server mengabaikan klien dan membaca dari question_ids.
    """
    exam = client.post(f"{API}/exams", headers=user).json()
    sid = exam["session_id"]
    diharapkan = exam["questions"][0]["question_id"]

    rid = kirim(client, user, sid, 1, audio).json()["response_id"]

    with db.cursor() as cur:
        cur.execute("SELECT question_id FROM responses WHERE id = %s;", [rid])
        assert cur.fetchone()["question_id"] == diharapkan


def test_sha256_audio_tercatat(client, user, audio, db):
    sid = client.post(f"{API}/exams", headers=user).json()["session_id"]
    rid = kirim(client, user, sid, 1, audio).json()["response_id"]

    with db.cursor() as cur:
        cur.execute("SELECT audio_sha256 FROM responses WHERE id = %s;", [rid])
        assert len(cur.fetchone()["audio_sha256"]) == 64


# Polling hasil
def test_sebelum_dinilai_skor_masih_null(client, user, audio):
    sid = client.post(f"{API}/exams", headers=user).json()["session_id"]
    rid = kirim(client, user, sid, 1, audio).json()["response_id"]

    j = client.get(f"{API}/responses/{rid}", headers=user).json()
    assert j["status"] == "uploaded"
    assert j["scores"] is None


def test_hasil_lengkap_setelah_worker_selesai(client, user, audio, db):
    """Worker ditiru dengan menulis langsung ke database."""
    import json

    sid = client.post(f"{API}/exams", headers=user).json()["session_id"]
    rid = kirim(client, user, sid, 1, audio).json()["response_id"]

    skor = {"fluency": 90.0, "intonation": 85.0, "grammar": 88.0,
            "vocabulary": 92.0, "pronunciation": 82.0, "overall": 87.9}
    with db.cursor() as cur:
        cur.execute(
            "UPDATE responses SET status = 'scored', transcript = %s, "
            "scores = %s, feedback = %s, scored_at = now() WHERE id = %s;",
            ["I think my hometown is nice", json.dumps(skor), "Bagus.", rid])

    j = client.get(f"{API}/responses/{rid}", headers=user).json()
    assert j["status"] == "scored"
    assert j["scores"]["overall"] == 87.9
    assert j["transcript"]


@pytest.mark.parametrize("alasan,potongan", [
    ("audio_too_short", "3 detik"),
    ("audio_truncated", "terpotong"),
    ("mostly_silence", "hening"),
])
def test_setiap_penolakan_punya_pesan_indonesia_sendiri(
        client, user, audio, db, alasan, potongan):
    sid = client.post(f"{API}/exams", headers=user).json()["session_id"]
    rid = kirim(client, user, sid, 1, audio).json()["response_id"]

    with db.cursor() as cur:
        cur.execute(
            "UPDATE responses SET status = 'rejected', error_message = %s "
            "WHERE id = %s;", [alasan, rid])

    j = client.get(f"{API}/responses/{rid}", headers=user).json()
    assert j["status"] == "rejected"
    assert j["reason"] == alasan
    assert potongan in j["message"]


def test_gagal_teknis_pesannya_beda_dari_ditolak(client, user, audio, db):
    """failed itu salah sistem, rejected itu bisa diperbaiki user."""
    sid = client.post(f"{API}/exams", headers=user).json()["session_id"]
    rid = kirim(client, user, sid, 1, audio).json()["response_id"]

    with db.cursor() as cur:
        cur.execute("UPDATE responses SET status = 'failed' WHERE id = %s;", [rid])

    j = client.get(f"{API}/responses/{rid}", headers=user).json()
    assert j["status"] == "failed"
    assert "gagal diproses" in j["message"]


# Isolasi antar pengguna
@pytest.fixture
def user_lain(client, db):
    r = client.post(f"{API}/auth/register", json={
        "email": "lain@test.ac.id", "password": "rahasia123", "full_name": "Lain"})
    return {"Authorization": f"Bearer {r.json()['access_token']}"}


def test_pengguna_lain_tidak_bisa_membaca_jawaban_orang(
        client, user, user_lain, audio):
    sid = client.post(f"{API}/exams", headers=user).json()["session_id"]
    rid = kirim(client, user, sid, 1, audio).json()["response_id"]

    assert client.get(f"{API}/responses/{rid}", headers=user_lain).status_code == 404


def test_upload_ke_sesi_orang_lain_dibalas_404(client, user, user_lain, audio):
    """404, bukan 403: keberadaan sesi orang lain pun tidak diakui."""
    sid = client.post(f"{API}/exams", headers=user).json()["session_id"]
    assert kirim(client, user_lain, sid, 1, audio).status_code == 404


def test_riwayat_pengguna_baru_kosong(client, user, user_lain, audio):
    sid = client.post(f"{API}/exams", headers=user).json()["session_id"]
    kirim(client, user, sid, 1, audio)
    assert client.get(f"{API}/me/sessions", headers=user_lain).json() == []


# Menutup sesi dan dashboard
def test_sesi_tidak_ditutup_selama_masih_ada_yang_diproses(client, user, audio):
    sid = client.post(f"{API}/exams", headers=user).json()["session_id"]
    kirim(client, user, sid, 1, audio)

    j = client.post(f"{API}/exams/{sid}/finish", headers=user).json()
    assert j["status"] == "in_progress"
    assert j["pending_count"] == 1
    assert j["total_score"] is None


def test_finish_menghitung_rata_rata_dan_menutup_sesi(client, user, audio, db):
    import json

    sid = client.post(f"{API}/exams", headers=user).json()["session_id"]
    rid = kirim(client, user, sid, 1, audio).json()["response_id"]

    with db.cursor() as cur:
        cur.execute(
            "UPDATE responses SET status = 'scored', scores = %s WHERE id = %s;",
            [json.dumps({"overall": 88.0}), rid])

    j = client.post(f"{API}/exams/{sid}/finish", headers=user).json()
    assert j["status"] == "finished"
    assert j["total_score"] == 88.0


def test_upload_ke_sesi_tertutup_ditolak(client, user, audio, db):
    import json

    sid = client.post(f"{API}/exams", headers=user).json()["session_id"]
    rid = kirim(client, user, sid, 1, audio).json()["response_id"]
    with db.cursor() as cur:
        cur.execute(
            "UPDATE responses SET status = 'scored', scores = %s WHERE id = %s;",
            [json.dumps({"overall": 88.0}), rid])
    client.post(f"{API}/exams/{sid}/finish", headers=user)

    assert kirim(client, user, sid, 2, audio).status_code == 409


def test_dashboard_pengguna_baru_kosong_tanpa_error(client, user):
    j = client.get(f"{API}/me/progress", headers=user).json()
    assert j["completed_exams"] == 0
    assert j["average_score"] is None
    assert j["series"] == []


def test_health_endpoint(client):
    assert client.get("/health").json()["status"] == "ok"
