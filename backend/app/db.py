"""การเชื่อมต่อฐานข้อมูล PostgreSQL (connection pool) และตัวช่วยเรียก SQL"""
import os
from contextlib import contextmanager

from psycopg.rows import dict_row
from psycopg_pool import ConnectionPool

DSN = os.environ.get("DATABASE_URL") or (
    "host={h} port=5432 user={u} password={p} dbname={d}".format(
        h=os.environ.get("DB_HOST", "db"),
        u=os.environ.get("POSTGRES_USER", "smartorder"),
        p=os.environ.get("POSTGRES_PASSWORD", "change_me"),
        d=os.environ.get("POSTGRES_DB", "smartorder"),
    )
)

pool = ConnectionPool(DSN, min_size=2, max_size=12, open=False, kwargs={"row_factory": dict_row})


def open_pool():
    pool.open(wait=True, timeout=60)


def close_pool():
    pool.close()


@contextmanager
def tx():
    """เปิด transaction: สำเร็จ = commit, error = rollback อัตโนมัติ"""
    with pool.connection() as conn:
        with conn.cursor() as cur:
            yield cur


def one(sql, args=None):
    with tx() as cur:
        cur.execute(sql, args)
        return cur.fetchone()


def all_(sql, args=None):
    with tx() as cur:
        cur.execute(sql, args)
        return cur.fetchall()


def get_setting(key, default):
    r = one("SELECT value FROM app_settings WHERE key=%s", (key,))
    return r["value"] if r else default
