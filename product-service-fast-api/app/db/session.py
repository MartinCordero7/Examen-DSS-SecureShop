from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from app.core.config import settings

engine = create_engine(
    settings.DATABASE_URL,
    pool_pre_ping=True,
    hide_parameters=True,
    pool_size=10,
    max_overflow=5,
    pool_timeout=3,
    connect_args={"connect_timeout": 3, "options": "-c statement_timeout=5000 -c lock_timeout=2500"},
)

SessionLocal = sessionmaker(
    autocommit=False,
    autoflush=False,
    bind=engine,
)
