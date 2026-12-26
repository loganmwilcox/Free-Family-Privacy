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


class CatalogBaseline(Base):
    """Release IDs seen by this owner. No external lookups or personal data."""

    __tablename__ = "catalog_baselines"
    profile_id: Mapped[str] = mapped_column(
        ForeignKey("profiles.id", ondelete="CASCADE"), primary_key=True
    )
    encrypted: Mapped[str]


class Capture(Base):
    """One bounded owner-redacted image for each phase of a case."""

    __tablename__ = "case_captures"
    case_id: Mapped[str] = mapped_column(
        ForeignKey("cases.id", ondelete="CASCADE"), primary_key=True
    )
    phase: Mapped[str] = mapped_column(primary_key=True)
    at: Mapped[int] = mapped_column(BigInteger)
    encrypted: Mapped[str] = mapped_column(deferred=True)


class AssistantGrant(Base):
    __tablename__ = "assistant_grants"
    profile_id: Mapped[str] = mapped_column(
        ForeignKey("profiles.id", ondelete="CASCADE"), primary_key=True
    )
    session_id: Mapped[str] = mapped_column(ForeignKey("web_sessions.id", ondelete="CASCADE"))
    digest: Mapped[str] = mapped_column(unique=True)
    expires: Mapped[int] = mapped_column(BigInteger)
    encrypted: Mapped[str]


class BrowserGrant(Base):
    """One short-lived, explicitly approved batch per adult. Never backed up."""

    __tablename__ = "browser_grants"
    profile_id: Mapped[str] = mapped_column(
        ForeignKey("profiles.id", ondelete="CASCADE"), primary_key=True
    )
    id: Mapped[str] = mapped_column(unique=True)
    session_id: Mapped[str] = mapped_column(ForeignKey("web_sessions.id", ondelete="CASCADE"))
    digest: Mapped[str] = mapped_column(unique=True)
    expires: Mapped[int] = mapped_column(BigInteger)
    encrypted: Mapped[str]


class BrowserWork(Base):
    """Execution details for an existing task. Completion stays on the task."""

    __tablename__ = "browser_work"
    task_id: Mapped[str] = mapped_column(
        ForeignKey("tasks.id", ondelete="CASCADE"), primary_key=True
    )
    grant_id: Mapped[str] = mapped_column(index=True)
    state: Mapped[str]
    lease_until: Mapped[int] = mapped_column(BigInteger, default=0)
    encrypted: Mapped[str]


class BrowserFollowup(Base):
    """An accepted, exact listing. No transferable browser or mailbox authority."""

    __tablename__ = "browser_followups"
    task_id: Mapped[str] = mapped_column(
        ForeignKey("tasks.id", ondelete="CASCADE"), primary_key=True
    )
    active: Mapped[bool]
    encrypted: Mapped[str]
    handle: Mapped[str | None]


class WebVisit(Base):
    """One authority per adult and case. Extra local cases have a server-generated suffix."""

    __tablename__ = "web_visits"
    profile_id: Mapped[str] = mapped_column(
        ForeignKey("profiles.id", ondelete="CASCADE"), primary_key=True
    )
    site: Mapped[str] = mapped_column(primary_key=True)
    state: Mapped[str]
    until: Mapped[int] = mapped_column(BigInteger)
    encrypted: Mapped[str]
    transient: Mapped[str | None] = mapped_column(deferred=True)
    storage: Mapped[str | None] = mapped_column(deferred=True)

    @property
    def product(self):
        # Recipe IDs cannot contain a dot. Keep old primary keys and encryption contexts.
        return self.site.partition(".")[0]

    @property
    def context(self):
        return f"web:{self.profile_id}:{self.site}"


class HouseholdInvite(Base):
    """A single-use capability. No handle, credentials or enrollment seed."""

    __tablename__ = "household_invites"
    id: Mapped[str] = mapped_column(primary_key=True, default=uid)
    issuer_id: Mapped[str] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"))
    digest: Mapped[str] = mapped_column(unique=True)
    expires_at: Mapped[int] = mapped_column(BigInteger)


class HouseholdMandate(Base):
    """One independent checklist grant per pair. Erasing either profile ends it."""

    __tablename__ = "household_mandates"
    __table_args__ = (UniqueConstraint("profile_id", "manager_profile_id"),)
    id: Mapped[str] = mapped_column(primary_key=True, default=uid)
    profile_id: Mapped[str] = mapped_column(ForeignKey("profiles.id", ondelete="CASCADE"))
    manager_profile_id: Mapped[str] = mapped_column(ForeignKey("profiles.id", ondelete="CASCADE"))
    scope: Mapped[str]
    revocation_digest: Mapped[str] = mapped_column(unique=True)
    granted_at: Mapped[int] = mapped_column(BigInteger)


class DropFiling(Base):
    __tablename__ = "drop_filings"
    profile_id: Mapped[str] = mapped_column(
        ForeignKey("profiles.id", ondelete="CASCADE"), primary_key=True
    )
    revision: Mapped[str]
    encrypted: Mapped[str]


class MailMandate(Base):
    """One exact permission from an adult to another enrolled household member."""

    __tablename__ = "mail_mandates"
    id: Mapped[str] = mapped_column(primary_key=True)
    profile_id: Mapped[str] = mapped_column(
        ForeignKey("profiles.id", ondelete="CASCADE"), unique=True
    )
    manager_profile_id: Mapped[str] = subject_key()
    revocation_digest: Mapped[str] = mapped_column(unique=True)
    granted_at: Mapped[int] = mapped_column(BigInteger)
    accepted_at: Mapped[int | None] = mapped_column(BigInteger)
    encrypted: Mapped[str]


class InspectionRun(Base):
    """One revocable, public-read schedule per owner. Never restored."""

    __tablename__ = "inspection_runs"
    profile_id: Mapped[str] = mapped_column(
        ForeignKey("profiles.id", ondelete="CASCADE"), primary_key=True
    )
    due: Mapped[int | None] = mapped_column(BigInteger)
    started: Mapped[int] = mapped_column(BigInteger)
    encrypted: Mapped[str]

    @property
    def context(self):
        return f"inspection:{self.profile_id}"
