"""Operational tables contain event codes, opaque IDs and encrypted payloads."""

from sqlalchemy import BigInteger, ForeignKey, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column

from app.db import Base, now, uid


def subject_key():
    return mapped_column(ForeignKey("profiles.id", ondelete="CASCADE"), index=True)


class Installation(Base):
    __tablename__ = "installation"
    id: Mapped[int] = mapped_column(primary_key=True)
    sentinel: Mapped[str]
    stopped: Mapped[bool] = mapped_column(default=False)
    last_seen: Mapped[int | None] = mapped_column(BigInteger)
    paused: Mapped[str] = mapped_column(default="[]")


class Task(Base):
    __tablename__ = "tasks"
    id: Mapped[str] = mapped_column(primary_key=True, default=uid)
    profile_id: Mapped[str] = subject_key()
    broker_id: Mapped[str | None]
    case_id: Mapped[str | None]
    kind: Mapped[str]
    reason: Mapped[str]
    created_at: Mapped[int] = mapped_column(BigInteger, default=now)
    due_at: Mapped[int | None] = mapped_column(BigInteger)
    completed_at: Mapped[int | None] = mapped_column(BigInteger)
    active_key: Mapped[str | None] = mapped_column(unique=True)


class Job(Base):
    __tablename__ = "jobs"
    id: Mapped[str] = mapped_column(primary_key=True, default=uid)
    profile_id: Mapped[str] = subject_key()
    broker_id: Mapped[str | None]
    key: Mapped[str] = mapped_column(unique=True)
    kind: Mapped[str]
    interval: Mapped[int]
    status: Mapped[str] = mapped_column(default="pending")
    due_at: Mapped[int] = mapped_column(BigInteger, index=True)
    attempts: Mapped[int] = mapped_column(default=0)
    lease: Mapped[str | None]
    lease_until: Mapped[int | None] = mapped_column(BigInteger)
    last_error: Mapped[str | None]
    last_run: Mapped[int | None] = mapped_column(BigInteger)


class Domain(Base):
    __tablename__ = "domain_limits"
    id: Mapped[str] = mapped_column(primary_key=True)
    available: Mapped[int] = mapped_column(BigInteger, default=0)
    lease: Mapped[str | None]
    failures: Mapped[int] = mapped_column(default=0)
    quarantined: Mapped[bool] = mapped_column(default=False)


class Report(Base):
    __tablename__ = "reports"
    id: Mapped[str] = mapped_column(primary_key=True, default=uid)
    profile_id: Mapped[str] = subject_key()
    at: Mapped[int] = mapped_column(BigInteger, default=now)
    encrypted: Mapped[str]


class Message(Base):
    __tablename__ = "messages"
    id: Mapped[str] = mapped_column(primary_key=True, default=uid)
    profile_id: Mapped[str] = subject_key()
    case_id: Mapped[str]
    digest: Mapped[str]
    at: Mapped[int] = mapped_column(BigInteger, default=now)
    encrypted: Mapped[str]
    __table_args__ = (UniqueConstraint("profile_id", "case_id", "digest"),)
