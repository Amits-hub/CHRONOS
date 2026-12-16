"""Engine / session factory driven by DATABASE_URL."""

from __future__ import annotations

import os
from functools import lru_cache

from dotenv import load_dotenv
from sqlalchemy import Engine, create_engine
from sqlalchemy.orm import Session, sessionmaker

load_dotenv()


@lru_cache(maxsize=1)
def get_engine(url: str | None = None) -> Engine:
    database_url = url or os.environ.get(
        "DATABASE_URL",
        "postgresql+psycopg://chronos:chronos@127.0.0.1:5433/chronos",
    )
    return create_engine(database_url, pool_pre_ping=True)


def get_session(url: str | None = None) -> Session:
    factory = sessionmaker(bind=get_engine(url), autoflush=False, autocommit=False)
    return factory()
