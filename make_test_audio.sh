#!/usr/bin/env bash
#
# AmjChat - generator audio uji.
#
# Kamu hanya perlu merekam SATU file: jawaban wajar 60-90 detik dalam Bahasa
# Inggris, direkam di browser atau HP. Script ini menurunkan delapan file uji
# lainnya dari situ, masing-masing menguji satu jalur kode di worker.py.
#
# Pakai suaramu sendiri, bukan audio dari korpus riset: aksen Indonesia adalah
# populasi pengguna kalian, dan itu yang perlu diuji.
#
# Pemakaian:
#   ./make_test_audio.sh rekaman_saya.webm [folder_output]
#
# Hasil di folder output (default: ./test_audio):
#
#   normal.webm      jalur bahagia, seluruh pipeline
#   safari.m4a       isi sama, kontainer mp4/aac  -> jalur konversi ffmpeg
#   short.webm       2 detik                      -> guard audio_too_short
#   silence.webm     20 detik derau ruangan       -> guard too_few_words
#   mumble.webm      4 detik bicara + 26 hening   -> guard mostly_silence
#   fast.webm        tempo 1.6x                   -> batas atas rumus fluency
#   slow.webm        tempo 0.65x                  -> batas bawah rumus fluency
#   long.webm        120 detik penuh              -> waktu proses, timeout
#   corrupt.webm     file terpotong separuh       -> deteksi audio_truncated
#   garbage.webm     byte acak                    -> jalur failed + retry
#
# Catatan: filter atempo mengubah kecepatan TANPA mengubah pitch. Jadi fast dan
# slow menguji rumus fluency (words_per_minute) tanpa ikut mengacaukan skor
# intonasi yang dihitung dari f0. Satu variabel berubah per file.

set -euo pipefail

SRC="${1:-}"
OUT="${2:-./test_audio}"

if [[ -z "$SRC" ]]; then
  sed -n '3,30p' "$0" | sed 's/^# \{0,1\}//'
  exit 1
fi

command -v ffmpeg  >/dev/null || { echo "ffmpeg tidak ditemukan di PATH."  >&2; exit 1; }
command -v ffprobe >/dev/null || { echo "ffprobe tidak ditemukan di PATH." >&2; exit 1; }
[[ -f "$SRC" ]] || { echo "File tidak ada: $SRC" >&2; exit 1; }

mkdir -p "$OUT"
FF="ffmpeg -hide_banner -loglevel error -y"

dur() { ffprobe -v error -show_entries format=duration -of csv=p=0 "$1"; }

SRC_DUR=$(dur "$SRC")
echo "Sumber : $SRC (${SRC_DUR%.*} detik)"
echo "Output : $OUT"
echo

# Opus dalam webm: inilah yang dihasilkan MediaRecorder di Chrome.
OPUS=(-c:a libopus -b:a 48k -ar 48000 -ac 1)
# AAC dalam mp4: inilah yang dihasilkan Safari. Dua kontainer berbeda yang
# harus ditangani to_wav() di worker.py.
AAC=(-c:a aac -b:a 64k -ar 44100 -ac 1)

echo "  normal.webm"
$FF -i "$SRC" "${OPUS[@]}" "$OUT/normal.webm"

echo "  safari.m4a"
$FF -i "$SRC" "${AAC[@]}" "$OUT/safari.m4a"

echo "  short.webm"
$FF -i "$SRC" -t 2 "${OPUS[@]}" "$OUT/short.webm"

# Derau ruangan pelan, bukan hening digital murni: lebih mirip rekaman asli
# orang yang menekan tombol rekam lalu diam.
echo "  silence.webm"
$FF -f lavfi -i "anoisesrc=d=20:c=pink:a=0.003:r=48000" "${OPUS[@]}" "$OUT/silence.webm"

echo "  mumble.webm"
$FF -i "$SRC" -af "atrim=0:4,asetpts=N/SR/TB,apad" -t 30 "${OPUS[@]}" "$OUT/mumble.webm"

echo "  fast.webm"
$FF -i "$SRC" -af "atempo=1.6" "${OPUS[@]}" "$OUT/fast.webm"

echo "  slow.webm"
$FF -i "$SRC" -af "atempo=0.65" "${OPUS[@]}" "$OUT/slow.webm"

# Ulang sumber sampai melewati 120 detik, lalu potong tepat di 120.
echo "  long.webm"
LOOPS=$(python3 -c "import math,sys; print(max(1, math.ceil(120/float(sys.argv[1]))))" "$SRC_DUR")
$FF -stream_loop $((LOOPS - 1)) -i "$SRC" -t 120 "${OPUS[@]}" "$OUT/long.webm"

# Potong separuh byte: header utuh, isi terpenggal. ffmpeg akan gagal membuka
# ini, dan worker harus menandainya failed setelah 3 percobaan, bukan hang.
echo "  corrupt.webm"
BYTES=$(stat -c%s "$OUT/normal.webm" 2>/dev/null || stat -f%z "$OUT/normal.webm")
head -c $((BYTES / 2)) "$OUT/normal.webm" > "$OUT/corrupt.webm"

# File terpotong TIDAK membuat ffmpeg gagal - ia hanya memberi peringatan dan
# menghasilkan audio separuh. Ini file yang benar-benar tidak bisa dibuka, untuk
# menguji jalur exception di worker.
echo "  garbage.webm"
head -c 40000 /dev/urandom > "$OUT/garbage.webm"

echo
printf '%-16s %10s  %s\n' FILE DURASI KODEK
printf '%-16s %10s  %s\n' ---------------- ---------- --------
for f in normal.webm safari.m4a short.webm silence.webm mumble.webm \
         fast.webm slow.webm long.webm corrupt.webm garbage.webm; do
  p="$OUT/$f"
  d=$(dur "$p" 2>/dev/null || echo "")
  c=$(ffprobe -v error -select_streams a:0 -show_entries stream=codec_name \
        -of csv=p=0 "$p" 2>/dev/null || echo "")
  [[ -z "$d" ]] && d="rusak"   || d=$(printf '%.1fs' "$d")
  [[ -z "$c" ]] && c="tidak terbaca"
  printf '%-16s %10s  %s\n' "$f" "$d" "$c"
done

echo
echo "Catatan: corrupt.webm tetap terbaca ffmpeg (hanya peringatan) dan"
echo "menghasilkan audio separuh - worker harus mendeteksinya lewat selisih"
echo "durasi, bukan lewat exception. garbage.webm yang memicu exception."
