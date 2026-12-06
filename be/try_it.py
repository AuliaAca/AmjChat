"""
AmjChat - coba cepat, tanpa database dan tanpa server.

Rekam jawabanmu, lalu:

    python try_it.py rekamanku.webm

Skrip ini menjalankan pipeline yang sama dengan worker.py, tapi langsung di
terminal: ffmpeg -> faster-whisper -> metrik -> skor. Hasilnya dicetak, tidak
disimpan ke mana pun.

Yang dibutuhkan:
    pip install faster-whisper librosa soundfile numpy
    ffmpeg di PATH

Skor tata bahasa dan kosakata TIDAK dihitung di sini (butuh API key). Yang
muncul hanya yang bisa dihitung dari suara: kelancaran dan intonasi.
"""

from __future__ import annotations

import subprocess
import sys
import tempfile
from pathlib import Path

WHISPER_SIZE = "base"      # ganti ke "small" kalau mau lebih akurat dan punya waktu


def die(msg: str) -> None:
    print(f"\n  {msg}\n")
    sys.exit(1)


def load_analysis():
    """Diimpor di dalam fungsi, bukan di atas berkas, supaya pesan 'paket
    belum terpasang' muncul sebagai kalimat yang bisa dibaca - bukan
    traceback sepanjang layar."""
    try:
        import analysis
        return analysis
    except ImportError as e:
        die(f"Paket belum lengkap: {e.name}\n"
            f"  Jalankan: pip install faster-whisper librosa soundfile numpy")


def to_wav(src: str, dst: str) -> float:
    try:
        subprocess.run(
            ["ffmpeg", "-y", "-i", src, "-ar", "16000", "-ac", "1",
             "-c:a", "pcm_s16le", dst],
            check=True, capture_output=True,
        )
    except FileNotFoundError:
        die("ffmpeg tidak ditemukan. Pasang dulu, lalu coba lagi.")
    except subprocess.CalledProcessError as e:
        die(f"ffmpeg gagal membaca file itu:\n{e.stderr.decode()[-300:]}")

    out = subprocess.run(
        ["ffprobe", "-v", "error", "-show_entries", "format=duration",
         "-of", "default=noprint_wrappers=1:nokey=1", dst],
        check=True, capture_output=True, text=True,
    )
    return float(out.stdout.strip())


def bar(score: float, width: int = 28) -> str:
    filled = int(round(score / 100 * width))
    return "#" * filled + "." * (width - filled)


def main() -> None:
    if len(sys.argv) < 2:
        die("Pakai: python try_it.py rekamanku.webm")

    src = sys.argv[1]
    if not Path(src).exists():
        die(f"File tidak ada: {src}")

    analysis = load_analysis()

    with tempfile.TemporaryDirectory() as tmp:
        wav = str(Path(tmp) / "a.wav")

        print(f"\nMemproses {src} ...")
        audio_sec = to_wav(src, wav)
        print(f"  durasi {audio_sec:.1f} detik")

        if audio_sec < 3:
            die("Rekaman kurang dari 3 detik. Ini juga yang akan ditolak sistem.")

        try:
            from faster_whisper import WhisperModel
        except ImportError:
            die("faster-whisper belum terpasang.\n"
                "  Jalankan: pip install faster-whisper")

        print(f"  memuat Whisper '{WHISPER_SIZE}' (unduhan pertama agak lama) ...")
        model = WhisperModel(WHISPER_SIZE, device="cpu", compute_type="int8")

        print("  mentranskripsi ...")
        segments, _ = model.transcribe(
            wav, language="en", word_timestamps=True, vad_filter=False
        )

        words, parts = [], []
        for seg in segments:
            parts.append(seg.text)
            for w in seg.words or []:
                words.append({"word": w.word.strip(),
                              "start": round(w.start, 3),
                              "end": round(w.end, 3)})
        transcript = "".join(parts).strip()

        if len(words) < 5:
            die("Tidak terdengar jawaban. Sistem akan menolak rekaman ini.")

        print("  menganalisis suara ...")
        metrics = analysis.speech_metrics(words, audio_sec)
        acoustic = analysis.acoustic_features(wav)

    flu = analysis.fluency_score(metrics)
    ino = analysis.intonation_score(acoustic)

    print("\n" + "=" * 58)
    print("TRANSKRIP")
    print("=" * 58)
    print(transcript)

    print("\n" + "=" * 58)
    print("SKOR")
    print("=" * 58)
    print(f"  Fluency     {bar(flu)}  {flu:5.1f}")
    print(f"  Intonation  {bar(ino)}  {ino:5.1f}")
    print("  Grammar     (butuh API key, dilewati)")
    print("  Vocabulary  (butuh API key, dilewati)")

    print("\n" + "=" * 58)
    print("ANGKA MENTAH - inilah dasar skor di atas")
    print("=" * 58)
    print(f"  kata             {metrics.word_count}")
    print(f"  kata per menit   {metrics.words_per_minute:.0f}   (normal 110-150)")
    print(f"  jeda panjang     {metrics.long_pauses}   total {metrics.long_pause_sec:.1f} detik")
    print(f"  kata pengisi     {metrics.fillers}   ({metrics.fillers_per_100w:.1f} per 100 kata)")
    print(f"  rasio bicara     {metrics.speech_ratio:.2f}")
    print(f"  variasi pitch    {acoustic.f0_std_semitones:.2f} semitone  (datar <2, ekspresif 2-5)")
    print(f"  kestabilan suara {acoustic.rms_cv:.2f}   (makin kecil makin stabil)")

    print("\n" + "=" * 58)
    print("UMPAN BALIK")
    print("=" * 58)
    print(" ", analysis.build_feedback(metrics, {}))

    # Guard yang sama dengan worker.py. Di sini cuma diperingatkan, tidak
    # menghentikan - supaya kamu tahu rekaman seperti apa yang akan ditolak.
    if metrics.speech_ratio < 0.20:
        print(f"\n  CATATAN: rasio bicara {metrics.speech_ratio:.2f} di bawah 0.20.")
        print("  Sistem asli akan MENOLAK rekaman ini sebagai 'mostly_silence'.")
    print()


if __name__ == "__main__":
    main()
