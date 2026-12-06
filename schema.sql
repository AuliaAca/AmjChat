-- AmjChat - schema PostgreSQL
-- Tabel responses merangkap antrian job, jadi tidak perlu tabel jobs terpisah.

CREATE TYPE response_status AS ENUM
  ('uploaded', 'processing', 'scored', 'failed', 'rejected');

CREATE TABLE users (
  id            BIGSERIAL PRIMARY KEY,
  email         TEXT UNIQUE NOT NULL,
  password_hash TEXT NOT NULL,
  full_name     TEXT NOT NULL,
  created_at    TIMESTAMPTZ NOT NULL DEFAULT now()
);

CREATE TABLE questions (
  id             BIGSERIAL PRIMARY KEY,
  text           TEXT NOT NULL,
  category       TEXT NOT NULL,
  level          SMALLINT NOT NULL CHECK (level BETWEEN 1 AND 5),
  answer_seconds INT NOT NULL DEFAULT 120,
  is_active      BOOLEAN NOT NULL DEFAULT true
);

CREATE TABLE exam_sessions (
  id          BIGSERIAL PRIMARY KEY,
  user_id     BIGINT NOT NULL REFERENCES users (id),
  status      TEXT NOT NULL DEFAULT 'in_progress',
  started_at  TIMESTAMPTZ NOT NULL DEFAULT now(),
  finished_at TIMESTAMPTZ,
  total_score NUMERIC(5, 2),

  -- Soal yang ditetapkan untuk sesi ini, berurutan: question_ids[1] adalah
  -- soal nomor 1. WAJIB disimpan, bukan sekadar dikirim ke klien. Tanpa ini
  -- klien bisa mengirim jawaban untuk soal mana pun yang dia mau, termasuk
  -- soal level 1 yang mudah untuk sesi level 5.
  question_ids BIGINT[] NOT NULL DEFAULT '{}'
);

CREATE INDEX idx_sessions_user ON exam_sessions (user_id, started_at DESC);

CREATE TABLE responses (
  id             BIGSERIAL PRIMARY KEY,
  session_id     BIGINT NOT NULL
                 REFERENCES exam_sessions (id) ON DELETE CASCADE,
  question_id    BIGINT NOT NULL REFERENCES questions (id),
  question_order SMALLINT NOT NULL,

  -- file audio disimpan di disk / object storage, kolom ini hanya path
  audio_path     TEXT NOT NULL,
  audio_sha256   CHAR(64) NOT NULL,
  duration_ms    INT,

  -- kolom antrian
  status         response_status NOT NULL DEFAULT 'uploaded',
  attempts       SMALLINT NOT NULL DEFAULT 0,
  locked_at      TIMESTAMPTZ,
  error_message  TEXT,

  -- hasil evaluasi
  transcript     TEXT,
  word_timings   JSONB,   -- mentah dari Whisper, supaya rumus bisa dihitung ulang
  acoustic       JSONB,   -- metrik bicara + fitur librosa
  scores         JSONB,   -- {fluency, grammar, vocabulary, intonation, overall}
  feedback       TEXT,
  engine_version TEXT,    -- skor dari versi berbeda tidak boleh dibandingkan

  created_at     TIMESTAMPTZ NOT NULL DEFAULT now(),
  scored_at      TIMESTAMPTZ,

  -- cegah jawaban dobel kalau user klik submit dua kali
  UNIQUE (session_id, question_order)
);

-- index antrian: hanya baris yang mungkin diambil worker
CREATE INDEX idx_responses_queue
  ON responses (status, created_at)
  WHERE status IN ('uploaded', 'processing');

-- index cache: audio sama + engine sama = skor sama
CREATE INDEX idx_responses_cache ON responses (audio_sha256);
