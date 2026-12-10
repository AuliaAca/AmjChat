"""
AmjChat - analisis suara.

Dua sumber, tidak tumpang tindih:
  - word_timings dari faster-whisper  -> speech rate, jeda, filler  -> skor fluency
  - librosa                           -> f0 dan RMS                 -> skor intonasi

Semua skor di sini deterministik: input sama selalu menghasilkan angka sama.
Tidak ada LLM di file ini.
"""

from __future__ import annotations

import math
import re
from dataclasses import dataclass, asdict
from typing import Any

import librosa
import numpy as np

# Konstanta kalibrasi.
# Kalau salah satu diubah, naikkan ENGINE_VERSION supaya skor lama dan baru
# tidak disandingkan di grafik progress.
# 0.8 detik, bukan 0.5: batas klausa dan kalimat yang wajar sering melewati
# 0.5 detik, jadi ambang itu menghukum penutur normal. 0.8 memisahkan jeda
# ragu-ragu dari jeda alami.
LONG_PAUSE_SEC = 0.8
WPM_IDEAL_LOW = 110.0         # rentang bicara normal penutur bahasa Inggris
WPM_IDEAL_HIGH = 150.0
WPM_IDEAL_MID = 130.0

FILLER_RE = re.compile(
    r"\b(?:u+m+|u+h+|e+r+|a+h+|hm+|like|you know|i mean|kind of|sort of)\b",
    re.IGNORECASE,
)


@dataclass
class SpeechMetrics:
    """Metrik mentah dari word timings. Disimpan ke kolom responses.acoustic."""

    audio_sec: float
    speaking_sec: float
    word_count: int
    words_per_minute: float
    long_pauses: int
    long_pause_sec: float
    fillers: int
    fillers_per_100w: float
    speech_ratio: float

    def as_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass
class AcousticFeatures:
    """Fitur akustik dari librosa. Disimpan ke kolom responses.acoustic."""

    f0_median_hz: float
    f0_std_semitones: float
    voiced_ratio: float
    rms_mean: float
    rms_cv: float

    def as_dict(self) -> dict[str, Any]:
        return asdict(self)


# Fluency - dihitung dari word timings, bukan dari librosa.
# Timestamp Whisper lebih akurat untuk mendeteksi jeda karena Whisper tahu mana
# suara manusia dan mana derau; librosa.effects.split() tidak tahu.
def speech_metrics(words: list[dict], audio_sec: float) -> SpeechMetrics:
    """
    words: [{"word": "I", "start": 0.12, "end": 0.28, "probability": 0.99}, ...]
    audio_sec: durasi file audio hasil ffmpeg.
    """
    if not words or audio_sec <= 0:
        return SpeechMetrics(
            audio_sec=max(audio_sec, 0.0),
            speaking_sec=0.0,
            word_count=0,
            words_per_minute=0.0,
            long_pauses=0,
            long_pause_sec=0.0,
            fillers=0,
            fillers_per_100w=0.0,
            speech_ratio=0.0,
        )

    speaking_sec = max(words[-1]["end"] - words[0]["start"], 1e-6)

    long_pauses = 0
    long_pause_sec = 0.0
    for prev_w, cur_w in zip(words, words[1:]):
        gap = cur_w["start"] - prev_w["end"]
        if gap >= LONG_PAUSE_SEC:
            long_pauses += 1
            long_pause_sec += gap

    word_count = len(words)
    wpm = word_count / (speaking_sec / 60.0)

    transcript = " ".join(w["word"] for w in words)
    fillers = len(FILLER_RE.findall(transcript))

    voiced_sec = sum(w["end"] - w["start"] for w in words)

    return SpeechMetrics(
        audio_sec=round(audio_sec, 2),
        speaking_sec=round(speaking_sec, 2),
        word_count=word_count,
        words_per_minute=round(wpm, 1),
        long_pauses=long_pauses,
        long_pause_sec=round(long_pause_sec, 2),
        fillers=fillers,
        fillers_per_100w=round(fillers / word_count * 100, 1),
        speech_ratio=round(voiced_sec / audio_sec, 3),
    )


def fluency_score(m: SpeechMetrics) -> float:
    """Skor 0-100. Tiga komponen, bobot 40/35/25."""
    if m.word_count == 0:
        return 0.0

    if WPM_IDEAL_LOW <= m.words_per_minute <= WPM_IDEAL_HIGH:
        wpm_s = 100.0
    else:
        wpm_s = max(0.0, 100.0 - abs(m.words_per_minute - WPM_IDEAL_MID) * 1.0)

    pauses_per_min = m.long_pauses / max(m.speaking_sec / 60.0, 1e-6)
    # 7.0: nol baru tercapai di sekitar 14 jeda ragu per menit. Dengan 12.0
    # penutur menengah (9 jeda per menit) langsung dapat nol, terlalu keras.
    pause_s = max(0.0, 100.0 - pauses_per_min * 7.0)

    filler_s = max(0.0, 100.0 - m.fillers_per_100w * 6.0)

    return round(0.40 * wpm_s + 0.35 * pause_s + 0.25 * filler_s, 1)


# Intonasi - di sinilah librosa dipakai.
#
# CATATAN PENTING: librosa TIDAK bisa menilai pronunciation. Dia tidak punya
# model fonem, jadi tidak tahu "think" diucapkan sebagai "tink". Yang bisa
# diukur di sini hanya variasi pitch dan konsistensi volume. Beri label
# "Intonation" atau "Delivery" di UI, jangan "Pronunciation".
def acoustic_features(wav_path: str, sr: int = 16000) -> AcousticFeatures:
    """pyin akurat tapi lambat (beberapa detik untuk audio 2 menit di CPU)."""
    y, sr = librosa.load(wav_path, sr=sr, mono=True)

    # Rentang dibatasi ke jangkauan suara bicara manusia. C6 (~1047 Hz) jauh
    # terlalu lebar: pyin jadi sering mengunci harmonik, bukan nada dasarnya,
    # dan satu kesalahan oktaf langsung menggeser 12 semitone. Itu membuat
    # variasi pitch tampak jauh lebih besar daripada yang sebenarnya.
    f0, voiced_flag, _ = librosa.pyin(
        y,
        fmin=65.0,    # batas bawah suara pria
        fmax=400.0,   # batas atas suara wanita
        sr=sr,
    )

    voiced = f0[~np.isnan(f0)]
    if voiced.size == 0:
        f0_median = 0.0
        f0_std_st = 0.0
        voiced_ratio = 0.0
    else:
        f0_median = float(np.median(voiced))
        # Konversi ke semitone relatif terhadap median: bandingkan variasi pitch
        # antar penutur dengan rentang suara berbeda secara adil.
        semitones = 12.0 * np.log2(voiced / f0_median)
        # Sisa kesalahan oktaf dibuang. Ucapan manusia hampir tidak pernah
        # menyimpang lebih dari satu oktaf dari nada tengahnya sendiri.
        semitones = semitones[np.abs(semitones) <= 12.0]
        f0_std_st = float(np.std(semitones)) if semitones.size else 0.0
        voiced_ratio = float(voiced.size / f0.size)

    # Kestabilan volume HANYA dihitung pada bagian yang ada suaranya. Kalau
    # jeda ikut dihitung, RMS-nya mendekati nol dan ragamnya meledak, sehingga
    # penutur yang banyak berhenti dihukum dua kali: sekali di kelancaran,
    # sekali lagi di intonasi.
    rms = librosa.feature.rms(y=y)[0]
    gerbang = 0.10 * float(np.percentile(rms, 95))
    aktif = rms[rms > gerbang]
    if aktif.size == 0:
        aktif = rms
    rms_mean = float(np.mean(aktif))
    rms_cv = float(np.std(aktif) / rms_mean) if rms_mean > 0 else 0.0

    return AcousticFeatures(
        f0_median_hz=round(f0_median, 1),
        f0_std_semitones=round(f0_std_st, 2),
        voiced_ratio=round(voiced_ratio, 3),
        rms_mean=round(rms_mean, 5),
        rms_cv=round(rms_cv, 3),
    )


def intonation_score(a: AcousticFeatures) -> float:
    """Skor 0-100 dari variasi pitch (bobot 70) dan kestabilan volume (30)."""
    st = a.f0_std_semitones

    if st <= 0.0:
        pitch_s = 0.0
    elif st < 2.0:
        pitch_s = 50.0 + 25.0 * st          # monoton, naik linear sampai 100
    elif st <= 5.0:
        pitch_s = 100.0                      # rentang ekspresif yang wajar
    else:
        pitch_s = max(40.0, 100.0 - (st - 5.0) * 8.0)   # berlebihan / tidak stabil

    # rms_cv kecil = volume stabil. Di atas 0.35 mulai naik-turun mengganggu.
    vol_s = max(0.0, 100.0 - max(0.0, a.rms_cv - 0.35) * 150.0)

    return round(0.70 * pitch_s + 0.30 * vol_s, 1)


# Skor akhir - selalu dihitung di Python, tidak pernah diminta ke LLM.
# Dua set bobot. Yang dipakai tergantung ada tidaknya model terlatih.
#
# Sebelum model ada, pelafalan tidak bisa dinilai sama sekali - librosa tidak
# punya model fonem. Begitu model ada, pelafalan masuk sebagai dimensi
# tersendiri dan bobot yang lain digeser.
WEIGHTS_HEURISTIK = {
    "fluency": 0.30, "grammar": 0.25, "vocabulary": 0.25, "intonation": 0.20,
}
WEIGHTS_MODEL = {
    "pronunciation": 0.25, "fluency": 0.25, "grammar": 0.20,
    "vocabulary": 0.20, "intonation": 0.10,
}

# Dipertahankan supaya kode lama yang mengimpor WEIGHTS tidak rusak.
WEIGHTS = WEIGHTS_HEURISTIK


def weights_for(scores: dict[str, float]) -> dict[str, float]:
    return WEIGHTS_MODEL if "pronunciation" in scores else WEIGHTS_HEURISTIK


def overall_score(scores: dict[str, float]) -> float:
    """
    Rata-rata berbobot. Dimensi yang tidak ada diabaikan, lalu bobotnya
    dinormalisasi ulang - supaya totalnya tetap berskala 0-100 walaupun
    misalnya skor tata bahasa gagal dihitung.
    """
    w = weights_for(scores)
    pakai = {k: v for k, v in w.items() if k in scores}
    if not pakai:
        return 0.0
    total_w = sum(pakai.values())
    return round(sum(scores[k] * v for k, v in pakai.items()) / total_w, 1)


def build_feedback(m: SpeechMetrics, scores: dict[str, float]) -> str:
    """Feedback dari angka, bukan dari LLM. Spesifik dan selalu konsisten."""
    tips: list[str] = []

    if m.words_per_minute < WPM_IDEAL_LOW:
        tips.append(
            f"Tempo bicaramu {m.words_per_minute:.0f} kata/menit, di bawah "
            f"rentang normal {WPM_IDEAL_LOW:.0f}-{WPM_IDEAL_HIGH:.0f}. "
            "Coba kurangi berpikir di tengah kalimat."
        )
    elif m.words_per_minute > WPM_IDEAL_HIGH:
        tips.append(
            f"Tempo bicaramu {m.words_per_minute:.0f} kata/menit, lebih cepat "
            "dari rentang normal. Beri jeda singkat antar gagasan."
        )

    if m.long_pauses >= 5:
        tips.append(
            f"Ada {m.long_pauses} jeda panjang (total "
            f"{m.long_pause_sec:.1f} detik). Siapkan kerangka jawaban sebelum mulai."
        )

    if m.fillers_per_100w >= 5:
        tips.append(
            f"Kata pengisi seperti 'um' dan 'uh' muncul {m.fillers} kali. "
            "Ganti dengan diam sejenak."
        )

    if not tips:
        tips.append("Penyampaianmu lancar dan stabil. Pertahankan.")

    return " ".join(tips)
