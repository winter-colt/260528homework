from __future__ import annotations

import os
from contextlib import contextmanager

from sqlalchemy import create_engine
from sqlalchemy.engine import make_url
from sqlalchemy.orm import declarative_base, sessionmaker
import pymysql

from backend.config import (
    MYSQL_DATABASE,
    MYSQL_HOST,
    MYSQL_PASSWORD,
    MYSQL_PORT,
    MYSQL_USER,
    ensure_data_dirs,
)

Base = declarative_base()

DEFAULT_DATABASE_URL = (
    f"mysql+pymysql://{MYSQL_USER}:{MYSQL_PASSWORD}@{MYSQL_HOST}:{MYSQL_PORT}/{MYSQL_DATABASE}"
    "?charset=utf8mb4"
)
DATABASE_URL = os.getenv("DATABASE_URL", DEFAULT_DATABASE_URL)

engine = create_engine(DATABASE_URL, future=True, pool_pre_ping=True)
SessionLocal = sessionmaker(bind=engine, autoflush=False, autocommit=False, future=True)


def database_backend_name() -> str:
    return engine.url.get_backend_name()


def database_location_label() -> str:
    url = make_url(DATABASE_URL)
    backend = url.get_backend_name()
    host = url.host or "localhost"
    port = url.port or 0
    database = url.database or ""
    return f"{backend}@{host}:{port}/{database}"


def ensure_database_exists() -> None:
    url = make_url(DATABASE_URL)
    if url.get_backend_name() != "mysql":
        return

    connection = pymysql.connect(
        host=url.host or MYSQL_HOST,
        port=url.port or MYSQL_PORT,
        user=url.username or MYSQL_USER,
        password=url.password or MYSQL_PASSWORD,
        charset="utf8mb4",
        autocommit=True,
    )
    try:
        with connection.cursor() as cursor:
            cursor.execute(
                f"CREATE DATABASE IF NOT EXISTS `{url.database}` "
                "CHARACTER SET utf8mb4 COLLATE utf8mb4_unicode_ci"
            )
    finally:
        connection.close()


def init_database() -> None:
    ensure_data_dirs()
    ensure_database_exists()
    from backend.storage import models  # noqa: F401

    Base.metadata.create_all(bind=engine)


@contextmanager
def session_scope():
    session = SessionLocal()
    try:
        yield session
        session.commit()
    except Exception:
        session.rollback()
        raise
    finally:
        session.close()
