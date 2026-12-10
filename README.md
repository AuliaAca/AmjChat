# AmjChat

Penilaian ujian lisan Bahasa Inggris otomatis. Mahasiswa menjawab pertanyaan
terbuka secara lisan, sistem mentranskripsi jawabannya dan memberi skor
kelancaran, intonasi, tata bahasa, dan kosakata beserta umpan balik.

**COMP6826001 - Deep Learning**
School of Computer Science, BINUS University, 2025/2026

| Anggota | Peran |
| --- | --- |
| Jolin Takeshia | Frontend & UI/UX |
| Matthew | AI & evaluation |
| Aulia Aca Azzahra | Database & backend |

## Komponen deep learning

Model regresi multi-target berbasis **wav2vec2** yang memprediksi skor
penilaian langsung dari audio mentah.

| | |
| --- | --- |
| Dataset | speechocean762 - 5.000 ucapan, 250 penutur non-native, dinilai 5 pakar independen. Lisensi CC BY 4.0 ([OpenSLR SLR101](https://www.openslr.org/101)) |
| Arsitektur | wav2vec2-base + attention pooling + MLP head, 4 target |
| Baseline | 36 fitur akustik buatan tangan + regresi Ridge |
| Metrik | Koefisien korelasi Pearson per dimensi, MSE sebagai pendukung |
| Notebook | `training/amjchat_training.ipynb`, beserta seluruh output ([buka di Colab](https://colab.research.google.com/github/AuliaAca/AmjChat/blob/main/training/amjchat_training.ipynb)) |

## Hasil

Koefisien korelasi Pearson pada test set, 2.500 ucapan yang tidak pernah
dilihat selama pelatihan. Semakin tinggi semakin baik.

| Model | accuracy | fluency | prosodic | total | rata-rata r |
| --- | --- | --- | --- | --- | --- |
| Tebakan rata-rata | 0,000 | 0,000 | 0,000 | 0,000 | 0,000 |
| Baseline: fitur tangan + Ridge | 0,568 | 0,696 | 0,665 | 0,596 | 0,631 |
| wav2vec2, encoder beku | 0,587 | 0,671 | 0,671 | 0,605 | 0,633 |
| wav2vec2, fine-tune 4 layer | 0,685 | 0,760 | 0,759 | 0,704 | **0,727** |

Temuan utamanya: encoder beku (0,633) hampir sama saja dengan baseline Ridge
(0,631). Artinya keunggulan tidak datang dari representasi wav2vec2 yang sudah
jadi, melainkan dari proses fine-tune itu sendiri. Fine-tune menaikkan jumlah
parameter terlatih dari 0,3 juta ke 28,6 juta, dan menambah 0,094 pada r
rata-rata.

Angka 0,727 berada di dalam rentang yang dilaporkan literatur untuk
speechocean762, yaitu 0,65 sampai 0,76.

Rincian lengkap beserta MSE ada di `training/hasil_perbandingan.csv` dan
`training/perbandingan.png`.

## Tautan

| | |
| --- | --- |
| Dataset | [speechocean762, OpenSLR SLR101](https://www.openslr.org/101) |
| Notebook asli di Colab | [buka](https://colab.research.google.com/drive/1i5n2A7aOEv0uqfU3et05Gxzz3M8CBZNq?usp=sharing) |
| Notebook versi repo | [buka di Colab](https://colab.research.google.com/github/AuliaAca/AmjChat/blob/main/training/amjchat_training.ipynb) |
| Video demo | `[belum ada]` |
| Laporan | `[belum ada]` |

Checkpoint model terlatih tidak disertakan di repo ini: ukurannya 361 MB,
sedangkan GitHub menolak berkas di atas 100 MB. Backend tetap berjalan tanpa
checkpoint, `speech_model.py` akan melewati skor model dan memakai skor
heuristik saja. Seluruh bukti pelatihan ada di notebook beserta outputnya.

## Arsitektur sistem

Dua proses terpisah berbagi satu basis data PostgreSQL.

```
React  --- POST audio (202) --->  FastAPI  --- INSERT --->  PostgreSQL
  |                                                             |
  +--- GET polling tiap 2 detik ---+                            |
                                                                |
            Worker (proses terpisah)  <------ claim job --------+
            ffmpeg -> faster-whisper -> librosa -> model terlatih
```

API tidak pernah menunggu evaluasi selesai. Evaluasi memakan 5-20 detik, jadi
dikerjakan worker secara asinkron; klien melakukan polling sampai hasilnya siap.

## Struktur repositori

```
be/         backend: API, worker, basis data, pemuat model
fe/         frontend React
training/   notebook pelatihan model dan hasil eksperimen
```

Seluruh perintah di bawah dijalankan dari dalam folder `be/`.

## Struktur berkas backend

| Berkas | Isi |
| --- | --- |
| `schema.sql` | DDL seluruh tabel dan index |
| `seed_questions.sql` | 30 soal awal |
| `config.py` | Pembacaan `.env` |
| `db.py` | Connection pool psycopg |
| `auth.py` | Hash password, JWT, dependency `current_user` |
| `schemas.py` | Model Pydantic request/response |
| `main.py` | Seluruh endpoint API |
| `worker.py` | Loop antrian dan pipeline evaluasi |
| `analysis.py` | Rumus kelancaran dan intonasi, tanpa LLM |
| `scoring.py` | Penilaian tata bahasa dan kosakata |
| `fixtures.json` | Data contoh untuk pengembangan frontend |
| `speech_model.py` | Pemuat model terlatih, dengan jalur cadangan |
| `make_test_audio.sh` | Generator berkas audio uji |
| `try_it.py` | Coba pipeline suara di terminal, tanpa server |
| `tests/` | Test otomatis, jalankan dengan `pytest` |

## Menjalankan

### Prasyarat

- Python 3.11
- PostgreSQL 14 ke atas
- `ffmpeg` di PATH

```bash
# Ubuntu / WSL
sudo apt install ffmpeg postgresql
# macOS
brew install ffmpeg postgresql
```

### Pemasangan

```bash
cd be
pip install -r requirements.txt

cp .env.example .env
# isi JWT_SECRET dan GEMINI_API_KEY di .env

createdb amjchat
psql -d amjchat -f schema.sql
psql -d amjchat -f seed_questions.sql
```

### Menjalankan

Dua terminal terpisah:

```bash
cd be
uvicorn main:app --reload --port 8000   # terminal 1
python worker.py                         # terminal 2
```

Dokumentasi API otomatis: <http://localhost:8000/docs>

## Pengujian

### Test otomatis

```bash
cd be
pytest                 # 29 test unit, tanpa database
```

Untuk ikut menjalankan 29 test integrasi API:

```bash
createdb amjchat_test
TEST_DATABASE_URL=postgresql://postgres@localhost/amjchat_test pytest
```

Test integrasi dilewati otomatis kalau `TEST_DATABASE_URL` tidak diisi, jadi
`pytest` tetap hijau di mesin yang belum memasang PostgreSQL.

| Berkas | Cakupan |
| --- | --- |
| `tests/test_analysis.py` | Rumus kelancaran dan intonasi, bobot skor, kasus batas |
| `tests/test_speech_model.py` | Pemuatan model, jalur cadangan tanpa checkpoint, penskalaan |
| `tests/test_api.py` | Seluruh endpoint, isolasi antar pengguna, semua jalur penolakan |

### Berkas audio uji

```bash
./make_test_audio.sh rekaman.webm       # turunkan 10 berkas uji dari 1 rekaman
```

Berkas yang dihasilkan menguji jalur kode berbeda: jalur normal, rekaman
terlalu pendek, hening, terpotong, rusak, serta dua kontainer audio yang
dihasilkan Chrome dan Safari.

### Coba cepat tanpa server

```bash
python try_it.py rekamanku.webm
```

Menjalankan pipeline suara langsung di terminal dan mencetak transkrip,
skor, serta angka mentahnya. Tanpa database, tanpa API.

## Catatan

Tidak ada berkas audio pengguna yang masuk ke repositori ini. `AUDIO_DIR`
menunjuk ke lokasi di luar folder repo, dan `.gitignore` menyaring seluruh
berkas audio.
