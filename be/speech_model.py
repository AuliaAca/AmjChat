"""
AmjChat - pemuat model penilaian ucapan terlatih.

Arsitektur di sini HARUS sama persis dengan yang ada di
amjchat_training.ipynb. Kalau salah satu diubah, checkpoint lama tidak bisa
dimuat dan torch melempar error soal key yang tidak cocok.

Dipakai worker.py. Kalau berkas checkpoint belum ada, modul ini mengembalikan
None dan worker tetap jalan memakai rumus heuristik di analysis.py - jadi
sistem tidak pernah mati hanya karena model belum selesai dilatih.
"""

from __future__ import annotations

import logging
import os
from pathlib import Path

import librosa
import numpy as np
import torch
import torch.nn as nn

log = logging.getLogger("amjchat.model")

CHECKPOINT = os.getenv("SCORER_CHECKPOINT", "./amjchat_scorer.pt")


# Arsitektur - salinan persis dari notebook
class AttentionPool(nn.Module):
    """Bobot per bingkai yang dipelajari, menghormati padding mask."""

    def __init__(self, dim: int):
        super().__init__()
        self.score = nn.Sequential(nn.Linear(dim, 128), nn.Tanh(), nn.Linear(128, 1))

    def forward(self, h, mask=None):
        w = self.score(h).squeeze(-1)
        if mask is not None:
            w = w.masked_fill(mask == 0, float("-inf"))
        w = torch.softmax(w, dim=1).unsqueeze(-1)
        return (h * w).sum(dim=1)


class SpeechScorer(nn.Module):
    def __init__(self, model_name: str, n_targets: int = 4,
                 mode: str = "frozen", unfreeze_top: int = 4):
        super().__init__()
        from transformers import Wav2Vec2Model

        self.encoder = Wav2Vec2Model.from_pretrained(model_name)
        self.encoder.feature_extractor._freeze_parameters()

        if mode == "frozen":
            for p in self.encoder.parameters():
                p.requires_grad = False
        else:
            for p in self.encoder.parameters():
                p.requires_grad = False
            for layer in self.encoder.encoder.layers[-unfreeze_top:]:
                for p in layer.parameters():
                    p.requires_grad = True

        dim = self.encoder.config.hidden_size
        self.pool = AttentionPool(dim)
        self.head = nn.Sequential(
            nn.Linear(dim, 256), nn.GELU(), nn.Dropout(0.1),
            nn.Linear(256, n_targets),
        )

    def forward(self, input_values, attention_mask=None):
        h = self.encoder(input_values, attention_mask=attention_mask).last_hidden_state
        fmask = None
        if attention_mask is not None:
            flen = self.encoder._get_feat_extract_output_lengths(
                attention_mask.sum(-1)).to(h.device)
            fmask = (torch.arange(h.size(1), device=h.device)[None, :]
                     < flen[:, None]).long()
        return torch.sigmoid(self.head(self.pool(h, fmask)))


# Pemuatan - sekali saja, saat worker start
_model: SpeechScorer | None = None
_meta: dict | None = None
_loaded = False          # dibedakan dari _model is None: sudah dicoba atau belum


def load(path: str | None = None) -> SpeechScorer | None:
    """Memuat checkpoint sekali. Mengembalikan None kalau berkasnya belum ada."""
    global _model, _meta, _loaded
    if _loaded:
        return _model
    _loaded = True

    path = path or CHECKPOINT
    if not Path(path).exists():
        log.warning(
            "checkpoint tidak ditemukan di %s - memakai rumus heuristik. "
            "Latih model dengan amjchat_training.ipynb lalu taruh berkasnya di sini.",
            path,
        )
        return None

    ck = torch.load(path, map_location="cpu", weights_only=False)
    model = SpeechScorer(ck["model_name"], n_targets=len(ck["targets"]), mode="frozen")
    model.load_state_dict(ck["state_dict"])
    model.eval()

    _model, _meta = model, ck
    log.info("model dimuat dari %s (engine %s, target %s)",
             path, ck.get("mode"), ck["targets"])
    return _model


def available() -> bool:
    return load() is not None


# Inferensi
@torch.no_grad()
def score_audio(wav_path: str) -> dict[str, float] | None:
    """
    Mengembalikan skor 0-100 per dimensi, atau None kalau model belum ada.

    PENTING: `wav_path` harus WAV hasil to_wav() di worker.py, bukan berkas
    unggahan mentah. librosa membaca lewat libsndfile, yang tidak mengenal
    webm/opus dari Chrome maupun mp4/aac dari Safari - memberinya berkas
    mentah akan melempar LibsndfileError.

    Kunci yang keluar mengikuti nama target di checkpoint: biasanya
    accuracy, fluency, prosodic, dan total.
    """
    model = load()
    if model is None:
        return None

    max_sec = _meta.get("max_seconds", 8.0)

    y, _ = librosa.load(wav_path, sr=16000, mono=True)
    y = y[: int(max_sec * 16000)]
    if y.size < 16000:                     # kurang dari 1 detik, tidak layak dinilai
        return None

    x = torch.tensor(y, dtype=torch.float32).unsqueeze(0)
    raw = model(x).squeeze(0).numpy()

    # Keluaran model adalah sigmoid, jadi sudah 0-1. Dikali 100 langsung
    # supaya sepadan dengan skor lain di AmjChat yang berskala 0-100.
    return {name: round(float(v) * 100.0, 1)
            for name, v in zip(_meta["targets"], raw)}
