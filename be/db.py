"""
AmjChat - koneksi database.

Memakai psycopg langsung, bukan SQLAlchemy. Alasannya: schema sudah ditulis
tangan di schema.sql, antrian job butuh FOR UPDATE SKIP LOCKED yang lebih jelas
ditulis sebagai SQL mentah, dan untuk tim tiga orang satu lapisan abstraksi
lebih sedikit berarti satu sumber bug lebih sedikit.

Kalau nanti kalian memang butuh ORM, titik gantinya cuma file ini dan query di
main.py; worker.py tidak perlu diubah.
"""

from __future__ import annotations

from collections.abc import Iterator
from contextlib import contextmanager

from psycopg.rows import dict_row
from psycopg_pool import ConnectionPool

from config import settings

pool = ConnectionPool(
    settings.database_url,
    min_size=1,
    max_size=10,
    open=False,          # dibuka di lifespan FastAPI, bukan saat import
    kwargs={"row_factory": dict_row},
)


@contextmanager
def tx() -> Iterator:
    """
    Satu transaksi per blok. Commit otomatis kalau tidak ada exception,
    rollback kalau ada.

        with tx() as cur:
            cur.execute("SELECT 1")
    """
    with pool.connection() as conn:
        with conn.cursor() as cur:
            yield cur


def one(cur) -> dict | None:
    return cur.fetchone()


def all_rows(cur) -> list[dict]:
    return cur.fetchall()
