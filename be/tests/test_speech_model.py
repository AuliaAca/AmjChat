"""
Pemuatan model terlatih dan jalur cadangannya.

Yang paling penting dijaga di sini: **sistem harus tetap jalan sebelum model
selesai dilatih.** Kalau test ini merah, backend mati total setiap kali
berkas checkpoint belum ada.
"""

from __future__ import annotations

import pytest
import torch

import analysis
import speech_model


@pytest.fixture(autouse=True)
def reset_state():
    """Modul menyimpan model di variabel global; dibersihkan tiap test."""
    speech_model._loaded = False
    speech_model._model = None
    speech_model._meta = None
    yield
    speech_model._loaded = False
    speech_model._model = None
    speech_model._meta = None


class StubModel:
    """Meniru SpeechScorer: keluaran sigmoid 0-1 untuk empat target."""

    def __init__(self, values=(0.82, 0.75, 0.69, 0.78)):
        self.values = values

    def __call__(self, x):
        return torch.tensor([list(self.values)])

    def eval(self):
        return self


def pasang_stub(values=(0.82, 0.75, 0.69, 0.78)):
    speech_model._loaded = True
    speech_model._model = StubModel(values)
    speech_model._meta = {
        "targets": ["accuracy", "fluency", "prosodic", "total"],
        "max_seconds": 8.0,
        "score_max": 10.0,
        "model_name": "stub",
    }


# Tanpa checkpoint
def test_checkpoint_tidak_ada_mengembalikan_none_bukan_error(tmp_path):
    assert speech_model.load(str(tmp_path / "tidakada.pt")) is None


def test_available_false_sebelum_model_dilatih(tmp_path):
    speech_model.load(str(tmp_path / "tidakada.pt"))
    assert speech_model.available() is False


def test_score_audio_none_tanpa_model(tmp_path, wav):
    speech_model.load(str(tmp_path / "tidakada.pt"))
    assert speech_model.score_audio(str(wav)) is None


def test_load_hanya_mencoba_sekali(tmp_path):
    """Berkas tidak ada tidak boleh diperiksa ulang tiap job."""
    p = str(tmp_path / "tidakada.pt")
    speech_model.load(p)
    assert speech_model._loaded is True
    assert speech_model.load(p) is None


# Dengan model
def test_keluaran_diskalakan_ke_nol_seratus(wav):
    pasang_stub((0.82, 0.75, 0.69, 0.78))
    out = speech_model.score_audio(str(wav))

    assert out == {"accuracy": 82.0, "fluency": 75.0,
                   "prosodic": 69.0, "total": 78.0}


def test_semua_nilai_dalam_rentang_wajar(wav):
    pasang_stub((0.0, 1.0, 0.5, 0.33))
    out = speech_model.score_audio(str(wav))
    assert all(0.0 <= v <= 100.0 for v in out.values())


def test_nama_kunci_diambil_dari_checkpoint(wav):
    pasang_stub()
    speech_model._meta["targets"] = ["a", "b", "c", "d"]
    assert set(speech_model.score_audio(str(wav))) == {"a", "b", "c", "d"}


def test_audio_terlalu_pendek_ditolak(tmp_path):
    import subprocess
    pasang_stub()
    p = tmp_path / "pendek.wav"
    subprocess.run(
        ["ffmpeg", "-hide_banner", "-loglevel", "error", "-y",
         "-f", "lavfi", "-i", "sine=frequency=200:duration=0.5:sample_rate=16000",
         "-ac", "1", str(p)],
        check=True, capture_output=True,
    )
    assert speech_model.score_audio(str(p)) is None


# Penggabungan dengan skor lain, seperti di worker.py
def test_pronunciation_masuk_dan_menggeser_bobot(wav):
    pasang_stub()
    ms = speech_model.score_audio(str(wav))

    skor = {"fluency": 80.0, "intonation": 70.0,
            "grammar": 90.0, "vocabulary": 60.0}
    assert analysis.weights_for(skor) is analysis.WEIGHTS_HEURISTIK

    skor["pronunciation"] = ms["accuracy"]
    skor["intonation"] = ms["prosodic"]
    assert analysis.weights_for(skor) is analysis.WEIGHTS_MODEL

    manual = sum(skor[k] * w for k, w in analysis.WEIGHTS_MODEL.items())
    assert analysis.overall_score(skor) == round(manual, 1)


def test_arsitektur_cocok_dengan_notebook():
    """
    AttentionPool dan head harus sama persis dengan amjchat_training.ipynb.
    Kalau salah satu diubah, checkpoint lama gagal dimuat dengan error soal
    key yang tidak cocok - dan itu baru ketahuan saat deploy.
    """
    pool = speech_model.AttentionPool(64)
    h = torch.randn(2, 10, 64)
    assert tuple(pool(h).shape) == (2, 64)

    mask = torch.ones(2, 10, dtype=torch.long)
    mask[:, 5:] = 0
    kotor = h.clone()
    kotor[:, 5:] = 999.0
    assert torch.allclose(pool(h, mask), pool(kotor, mask), atol=1e-5), \
        "padding harus diabaikan"
