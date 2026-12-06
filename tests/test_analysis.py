"""
Rumus penilaian - test unit, tidak butuh database.

Yang dijaga di sini adalah hal yang gampang rusak tanpa ketahuan: konstanta
kalibrasi yang digeser, bobot yang tidak lagi berjumlah satu, atau pembagian
nol pada rekaman kosong.
"""

from __future__ import annotations

import pytest

import analysis
from conftest import even_speech


# Metrik dari word timings
def test_penutur_lancar_metriknya_wajar():
    w, dur = even_speech(130, wpm=130)
    m = analysis.speech_metrics(w, dur)

    assert 125 <= m.words_per_minute <= 135
    assert m.long_pauses == 0
    assert m.fillers == 0
    assert 0 < m.speech_ratio <= 1.0


def test_jeda_panjang_dihitung_pada_ambang_delapan_ratus_milidetik():
    """0,8 detik, bukan 0,5: batas kalimat yang wajar sering melewati 0,5."""
    assert analysis.LONG_PAUSE_SEC == 0.8

    w, dur = even_speech(40, wpm=100, pauses=5)
    m = analysis.speech_metrics(w, dur)
    assert m.long_pauses == 5


def test_kata_pengisi_terdeteksi():
    w, dur = even_speech(50, wpm=120, fillers=5)
    m = analysis.speech_metrics(w, dur)
    assert m.fillers == 5
    assert m.fillers_per_100w == pytest.approx(10.0, abs=0.1)


def test_rekaman_kosong_tidak_membagi_nol():
    m = analysis.speech_metrics([], 5.0)
    assert m.word_count == 0
    assert m.speech_ratio == 0.0
    assert analysis.fluency_score(m) == 0.0


# Skor kelancaran
def test_kelancaran_membedakan_tiga_tingkat_penutur():
    """Yang dijaga: urutannya. Angka pastinya boleh bergeser saat kalibrasi."""
    lancar, d1 = even_speech(130, wpm=130)
    sedang, d2 = even_speech(60, wpm=90, pauses=5, fillers=4)
    patah, d3 = even_speech(25, wpm=45, pauses=12, fillers=8)

    s_lancar = analysis.fluency_score(analysis.speech_metrics(lancar, d1))
    s_sedang = analysis.fluency_score(analysis.speech_metrics(sedang, d2))
    s_patah = analysis.fluency_score(analysis.speech_metrics(patah, d3))

    assert s_lancar > s_sedang > s_patah
    assert s_lancar >= 90, "penutur lancar seharusnya mendekati sempurna"
    assert s_patah <= 35, "penutur sangat tersendat seharusnya rendah"


@pytest.mark.parametrize("wpm", [115, 130, 145])
def test_tempo_dalam_rentang_normal_tidak_dihukum(wpm):
    w, dur = even_speech(100, wpm=wpm)
    m = analysis.speech_metrics(w, dur)
    assert analysis.fluency_score(m) >= 95


def test_skor_selalu_dalam_nol_sampai_seratus():
    for n, wpm, p, f in [(130, 130, 0, 0), (20, 30, 15, 10), (200, 250, 0, 0)]:
        w, dur = even_speech(n, wpm=wpm, pauses=p, fillers=f)
        s = analysis.fluency_score(analysis.speech_metrics(w, dur))
        assert 0.0 <= s <= 100.0


# Skor intonasi
def test_intonasi_menghukum_suara_datar_dan_berlebihan():
    datar = analysis.AcousticFeatures(120.0, 0.4, 0.8, 0.05, 0.20)
    hidup = analysis.AcousticFeatures(120.0, 3.0, 0.8, 0.05, 0.20)
    liar = analysis.AcousticFeatures(120.0, 12.0, 0.8, 0.05, 0.20)

    assert analysis.intonation_score(datar) < analysis.intonation_score(hidup)
    assert analysis.intonation_score(liar) < analysis.intonation_score(hidup)


def test_volume_tidak_stabil_menurunkan_skor():
    stabil = analysis.AcousticFeatures(120.0, 3.0, 0.8, 0.05, 0.20)
    goyang = analysis.AcousticFeatures(120.0, 3.0, 0.8, 0.05, 0.95)
    assert analysis.intonation_score(goyang) < analysis.intonation_score(stabil)


# Bobot dan skor akhir
@pytest.mark.parametrize("nama,w", [
    ("heuristik", analysis.WEIGHTS_HEURISTIK),
    ("model", analysis.WEIGHTS_MODEL),
])
def test_bobot_berjumlah_satu(nama, w):
    assert sum(w.values()) == pytest.approx(1.0)


def test_set_bobot_dipilih_dari_ada_tidaknya_pronunciation():
    tanpa = {"fluency": 80.0, "intonation": 80.0, "grammar": 80.0, "vocabulary": 80.0}
    dengan = {**tanpa, "pronunciation": 80.0}

    assert analysis.weights_for(tanpa) is analysis.WEIGHTS_HEURISTIK
    assert analysis.weights_for(dengan) is analysis.WEIGHTS_MODEL


def test_total_dihitung_dengan_bobot_resmi():
    s = {"fluency": 80.0, "intonation": 70.0, "grammar": 90.0, "vocabulary": 60.0}
    manual = sum(s[k] * w for k, w in analysis.WEIGHTS_HEURISTIK.items())
    assert analysis.overall_score(s) == round(manual, 1)


def test_dimensi_hilang_dinormalisasi_bukan_dianggap_nol():
    """Kalau skor tata bahasa gagal dihitung, total tidak boleh anjlok."""
    semua_80 = {"fluency": 80.0, "intonation": 80.0, "grammar": 80.0}
    assert analysis.overall_score(semua_80) == 80.0


def test_skor_kosong_tidak_melempar_error():
    assert analysis.overall_score({}) == 0.0


# Umpan balik
def test_umpan_balik_menyebut_angka_yang_sebenarnya():
    w, dur = even_speech(40, wpm=70, pauses=8, fillers=6)
    m = analysis.speech_metrics(w, dur)
    teks = analysis.build_feedback(m, {})

    assert str(m.long_pauses) in teks
    assert "kata/menit" in teks


def test_penutur_lancar_dapat_umpan_balik_positif():
    w, dur = even_speech(130, wpm=130)
    teks = analysis.build_feedback(analysis.speech_metrics(w, dur), {})
    assert "lancar" in teks.lower()
