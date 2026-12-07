"""
AmjChat - periksa penilaian tata bahasa dan kosakata lewat Gemini.

    python cek_gemini.py

Butuh API key gratis dari https://aistudio.google.com/apikey, dipasang
sebagai environment variable lebih dulu:

    PowerShell :  $env:GEMINI_API_KEY = "kunci_kamu"
    bash       :  export GEMINI_API_KEY=kunci_kamu

Skrip ini menilai tiga transkrip yang kualitasnya sengaja dibuat berbeda.
Yang diperiksa bukan cuma "API-nya nyambung atau tidak", tapi juga apakah
rubriknya benar-benar bisa membedakan jawaban bagus dari jawaban lemah.
Kalau ketiganya dapat skor mirip, rubriknya yang perlu diperbaiki.
"""

from __future__ import annotations

import os
import sys

from dotenv import load_dotenv

load_dotenv()  # .env -> os.environ, supaya tidak wajib pakai $env: tiap kali

SOAL = "Tell me about your hometown. What is it like to live there?"

CONTOH = [
    (
        "LEMAH",
        "Me from Jakarta. Jakarta very big city, many people, many car. "
        "I like food. Food very good. Traffic not good, very bad. "
        "I want city more good but is difficult. My family here also.",
    ),
    (
        "SEDANG",
        "I'm from Jakarta, which is the capital city of Indonesia. It's a "
        "really big city and it's very crowded, especially in the morning "
        "when everyone goes to work. The traffic is the worst part. But I "
        "like the food here, there are so many places to eat. My family "
        "lives here, so that matters to me.",
    ),
    (
        "KUAT",
        "I grew up in Bandung, a highland city about three hours south-east "
        "of Jakarta. What strikes most visitors first is the climate: it sits "
        "on a plateau, so the evenings stay cool all year round. The downside "
        "is that it has outgrown its own road network, and weekends can be "
        "gridlocked with visitors escaping the capital. Still, the food scene "
        "is inventive and the universities keep the place young.",
    ),
]


def mati(pesan: str) -> None:
    print(f"\nGAGAL: {pesan}\n")
    sys.exit(1)


def main() -> None:
    if "--daftar" in sys.argv:
        from google import genai

        # Clientnya WAJIB disimpan di variabel. models.list() itu pager yang
        # malas; kalau clientnya cuma sementara, dia keburu ditutup di tengah
        # jalan dan httpx melempar "client has been closed".
        klien = genai.Client()
        print("\nModel yang tersedia untuk akunmu:\n")
        for m in klien.models.list():
            print(f"  {m.name.removeprefix('models/')}")
        print("\nPasang pilihanmu lewat:  $env:GEMINI_MODEL = \"nama_model\"\n")
        return

    if not os.getenv("GEMINI_API_KEY"):
        mati(
            "GEMINI_API_KEY belum dipasang.\n"
            '  PowerShell:  $env:GEMINI_API_KEY = "kunci_kamu"\n'
            "  Ambil kuncinya gratis di https://aistudio.google.com/apikey"
        )

    try:
        import scoring
    except ImportError as e:
        mati(f"tidak bisa memuat scoring.py: {e}\n  Coba: pip install google-genai")

    print(f"\nmodel     : {scoring.MODEL}")
    print(f"soal      : {SOAL}")

    hasil = []
    for label, transkrip in CONTOH:
        print(f"\n{'=' * 58}\n{label}\n{'=' * 58}")
        print(f"  {transkrip[:70]} ...")
        try:
            g = scoring.score_grammar(SOAL, transkrip)
            v = scoring.score_vocabulary(SOAL, transkrip)
        except Exception as e:
            mati(f"panggilan Gemini gagal.\n  {type(e).__name__}: {str(e)[:300]}")

        print(f"\n  Tata bahasa  {g.score:>3}   {g.reason}")
        print(f"  Kosakata     {v.score:>3}   {v.reason}")
        hasil.append((label, g.score, v.score))

    print(f"\n{'=' * 58}\nRINGKASAN\n{'=' * 58}")
    print(f"  {'':<10}{'tata bahasa':>13}{'kosakata':>11}")
    for label, g, v in hasil:
        print(f"  {label:<10}{g:>13}{v:>11}")

    # Dua dimensi ini berperilaku berbeda, jadi patokannya juga beda.
    #
    # Tata bahasa itu dimensi KEBENARAN: ada batas atasnya. Kalimat yang sudah
    # benar tidak bisa jadi "lebih benar". Wajar kalau SEDANG dan KUAT sama
    # tingginya, karena dua-duanya memang gramatikal. Yang harus terlihat
    # hanyalah LEMAH jatuh jelas di bawah keduanya.
    #
    # Kosakata itu dimensi KEKAYAAN: tidak mentok secepat itu, jadi ketiganya
    # memang harus naik berurutan.
    lemah_g, sedang_g, kuat_g = (h[1] for h in hasil)
    lemah_v, sedang_v, kuat_v = (h[2] for h in hasil)

    JURANG = 15
    g_benar = (sedang_g - lemah_g >= JURANG) and (kuat_g - lemah_g >= JURANG)
    v_benar = lemah_v < sedang_v < kuat_v

    print()
    if g_benar and v_benar:
        print("  Tata bahasa: LEMAH jatuh jauh di bawah dua lainnya, dan SEDANG")
        print("  setara KUAT. Itu benar, keduanya memang gramatikal.")
        print("  Kosakata: naik berurutan dari LEMAH ke KUAT.")
        print("  Rubriknya membedakan dengan tepat. Bagian ini siap dipakai.\n")
    else:
        print("  PERHATIAN: rubriknya belum membedakan seperti yang diharapkan.")
        if not g_benar:
            print(f"  - tata bahasa: LEMAH ({lemah_g}) seharusnya minimal {JURANG} "
                  f"poin di bawah SEDANG ({sedang_g}) dan KUAT ({kuat_g})")
        if not v_benar:
            print(f"  - kosakata seharusnya naik berurutan, dapatnya "
                  f"{lemah_v}, {sedang_v}, {kuat_v}")
        print("  API-nya jalan. Kirim tabel di atas, nanti jangkarnya disetel ulang.\n")


if __name__ == "__main__":
    main()
