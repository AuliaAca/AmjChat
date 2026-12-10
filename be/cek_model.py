"""
AmjChat - periksa model hasil pelatihan.

    python cek_model.py rekaman.m4a

Skrip ini menjawab satu pertanyaan: apakah amjchat_scorer.pt yang keluar dari
Colab benar-benar bisa dimuat dan dipakai di luar Colab?

Yang diperiksa berurutan:
    1. berkas checkpoint ada dan ukurannya masuk akal
    2. isinya bisa dibaca torch, dan metadatanya lengkap
    3. arsitektur di speech_model.py cocok dengan bobot yang tersimpan
    4. model bisa memberi skor pada audio sungguhan

Unduhan pertama agak lama: transformers mengambil wav2vec2-base (sekitar
360 MB) sebagai kerangka, lalu bobotnya ditimpa oleh checkpoint kalian.
"""

from __future__ import annotations

import os
import subprocess
import sys
import tempfile
from pathlib import Path


def mati(pesan: str) -> None:
    print(f"\nGAGAL: {pesan}\n")
    sys.exit(1)


def judul(teks: str) -> None:
    print("\n" + "=" * 58)
    print(teks)
    print("=" * 58)


def ke_wav(sumber: str, tujuan: str) -> None:
    """speech_model butuh WAV 16 kHz mono. Format lain harus dikonversi dulu."""
    hasil = subprocess.run(
        ["ffmpeg", "-y", "-i", sumber, "-ar", "16000", "-ac", "1", tujuan],
        capture_output=True,
    )
    if hasil.returncode != 0:
        mati("ffmpeg tidak bisa membaca berkas itu.\n"
             + hasil.stderr.decode(errors="replace")[-400:])


def main() -> None:
    if len(sys.argv) != 2:
        mati("Pakai: python cek_model.py rekaman.m4a")

    sumber = sys.argv[1]
    if not Path(sumber).exists():
        mati(f"berkas {sumber} tidak ada di folder ini.")

    # 1. Berkas checkpoint
    judul("1. BERKAS CHECKPOINT")
    import speech_model

    jalur = Path(speech_model.CHECKPOINT)
    if not jalur.exists():
        mati(f"{jalur} tidak ada.\n"
             "  Salin amjchat_scorer.pt dari folder Downloads ke folder be.")

    mb = jalur.stat().st_size / 1_048_576
    print(f"  ditemukan   {jalur}")
    print(f"  ukuran      {mb:.0f} MB")
    if mb < 50:
        mati("ukurannya terlalu kecil. Unduhan dari Colab mungkin terpotong.")

    # 2. Isi checkpoint
    judul("2. ISI CHECKPOINT")
    print("  memuat model (unduhan pertama agak lama) ...")
    model = speech_model.load()
    if model is None:
        mati("speech_model.load() mengembalikan None. Lihat pesan di atas.")

    meta = speech_model._meta or {}
    print(f"  arsitektur  {meta.get('model_name')}")
    print(f"  mode        {meta.get('mode')}")
    print(f"  target      {meta.get('targets')}")
    for kunci in ("epoch", "val_pearson", "test_pearson"):
        if kunci in meta:
            print(f"  {kunci:<11} {meta[kunci]}")

    jumlah = sum(p.numel() for p in model.parameters())
    print(f"  parameter   {jumlah:,}")

    # 3. Menilai audio sungguhan
    judul("3. MENILAI AUDIO SUNGGUHAN")
    with tempfile.TemporaryDirectory() as tmp:
        wav = str(Path(tmp) / "a.wav")
        ke_wav(sumber, wav)
        skor = speech_model.score_audio(wav)

    if skor is None:
        mati("score_audio mengembalikan None padahal model sudah dimuat.")

    for nama, nilai in skor.items():
        blok = "#" * int(nilai / 100 * 28)
        print(f"  {nama:<12}{blok:<28}{nilai:6.1f}")

    judul("HASIL")
    print("  Model kalian berhasil dimuat dan memberi skor di luar Colab.")
    print("  Backend siap memakainya: worker.py akan otomatis menambahkan")
    print("  dimensi pronunciation begitu berkas ini ada di folder yang sama.\n")


if __name__ == "__main__":
    main()
