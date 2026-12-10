"""
Test untuk scoring.py yang tidak memanggil Gemini sama sekali.

Latar belakangnya: konfigurasi panggilan Gemini pernah salah nama field
("response_format" yang tidak ada di SDK). Karena tidak ada test yang
menyentuh bagian itu, kesalahannya baru ketahuan saat dicoba sungguhan.
GenerateContentConfig menolak field asing, jadi crash-nya terjadi sebelum
permintaan dikirim.

Test di bawah membangun konfigurasi yang sama persis dengan yang dipakai
scoring.py, lalu memvalidasinya lewat SDK. Tidak ada jaringan, tidak ada
API key, tapi salah nama field langsung ketahuan.
"""

from __future__ import annotations

import pytest

genai_types = pytest.importorskip(
    "google.genai.types", reason="google-genai belum terpasang"
)

import scoring


def test_config_yang_dikirim_scoring_diterima_sdk(monkeypatch):
    """Config yang BENAR-BENAR dibangun scoring.py harus lolos validasi SDK.

    Ini menangkap salah nama field di scoring.py, bukan sekadar membuktikan
    SDK-nya bekerja. Config-nya ditangkap saat dikirim, lalu diumpankan ke
    GenerateContentConfig; field asing bikin test ini merah.
    """
    ditangkap = {}

    class PalsuModels:
        def generate_content(self, model, contents, config):
            ditangkap["config"] = config

            class R:
                text = '{"score": 70, "reason": "contoh", "examples": []}'

            return R()

    class PalsuClient:
        models = PalsuModels()

    monkeypatch.setattr(scoring, "client", lambda: PalsuClient())
    scoring.score_grammar("Soal apa saja.", "Jawaban apa saja.")

    cfg = genai_types.GenerateContentConfig(**ditangkap["config"])
    assert cfg.response_mime_type == "application/json"
    assert cfg.temperature == 0, "suhu harus 0 supaya skor stabil"


def test_field_asing_ditolak():
    """Membuktikan SDK memang menolak field asing, bukan mengabaikannya."""
    with pytest.raises(Exception):
        genai_types.GenerateContentConfig(
            temperature=0,
            response_format={"text": {"mime_type": "application/json"}},
        )


def test_skema_dimensi_punya_batas_nol_seratus():
    sch = scoring.DimensionScore.model_json_schema()
    assert sch["properties"]["score"]["minimum"] == 0
    assert sch["properties"]["score"]["maximum"] == 100


def test_skor_di_luar_rentang_ditolak():
    with pytest.raises(Exception):
        scoring.DimensionScore(score=120, reason="terlalu tinggi")


def test_rubrik_menyebut_jangkar_sembilan_puluh_tujuh_puluh_lima_puluh():
    """Jangkar angka membuat penilaian LLM stabil antar pemanggilan."""
    for rubrik in (scoring.GRAMMAR_RUBRIC, scoring.VOCABULARY_RUBRIC):
        for jangkar in ("90:", "70:", "50:"):
            assert jangkar in rubrik, f"jangkar {jangkar} hilang dari rubrik"


def test_rubrik_menyuruh_menilai_satu_dimensi_saja():
    """Tiap panggilan menilai satu hal; kalau dicampur, skornya saling bocor."""
    assert "HANYA tata bahasa" in scoring.GRAMMAR_RUBRIC
    assert "HANYA kekayaan dan ketepatan kosakata" in scoring.VOCABULARY_RUBRIC


def test_pertanyaan_ikut_dikirim_ke_penilai(monkeypatch):
    """Transkrip tanpa pertanyaannya kehilangan konteks; pastikan ikut terkirim."""
    terkirim = {}

    class PalsuModels:
        def generate_content(self, model, contents, config):
            terkirim["prompt"] = contents

            class R:
                text = '{"score": 70, "reason": "contoh", "examples": []}'

            return R()

    class PalsuClient:
        models = PalsuModels()

    monkeypatch.setattr(scoring, "client", lambda: PalsuClient())

    hasil = scoring.score_grammar(
        "Tell me about your hometown.", "I am from Jakarta and I like it."
    )
    assert hasil.score == 70
    assert "Tell me about your hometown." in terkirim["prompt"]
    assert "I am from Jakarta" in terkirim["prompt"]
