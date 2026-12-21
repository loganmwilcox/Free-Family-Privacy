import time
from collections.abc import Iterator
from uuid import uuid4

from sqlalchemy import BigInteger, String, create_engine, event
from sqlalchemy.orm import DeclarativeBase, Mapped, Session, mapped_column, sessionmaker

from app.config import settings


class Base(DeclarativeBase):
    pass


def uid() -> str:
    return str(uuid4())


def now() -> int:
    return int(time.time())


def make_engine(url: str):
    options = {"check_same_thread": False, "timeout": 15} if url.startswith("sqlite") else {}
    engine = create_engine(url, pool_pre_ping=True, hide_parameters=True, connect_args=options)
    if engine.dialect.name == "sqlite":

        @event.listens_for(engine, "connect")
        def setup(conn, _):
            conn.execute("PRAGMA foreign_keys=ON")
            conn.execute("PRAGMA secure_delete=ON")

    return engine


engine = make_engine(settings.database_url)
Sessions = sessionmaker(engine, expire_on_commit=False)


def get_db() -> Iterator[Session]:
    with Sessions.begin() as db:
        yield db


class Audit(Base):
    __tablename__ = "audit"
    id: Mapped[str] = mapped_column(primary_key=True, default=uid)
    at: Mapped[int] = mapped_column(BigInteger, default=now, index=True)
    actor_id: Mapped[str | None]
    profile_id: Mapped[str | None] = mapped_column(index=True)
    event: Mapped[str] = mapped_column(String(100))
    target: Mapped[str | None] = mapped_column(String(160))


def audit(
    db: Session, actor_id: str | None, profile_id: str | None, event: str, target: str | None = None
):
    """Opaque identifiers and event codes only. Never pass exception text or form values."""
    db.add(Audit(actor_id=actor_id, profile_id=profile_id, event=event, target=target))
