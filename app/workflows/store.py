"""Durable transitions, per-subject encrypted payloads and immutable evidence."""

from dataclasses import dataclass

from fastapi import HTTPException
from sqlalchemy import BigInteger, ForeignKey, UniqueConstraint, select
from sqlalchemy.orm import Mapped, Session, mapped_column

from app.crypto import seal, unseal
from app.db import Base, audit, uid


class Case(Base):
    __tablename__ = "cases"
    __table_args__ = (UniqueConstraint("profile_id", "broker_id"),)
    id: Mapped[str] = mapped_column(primary_key=True, default=uid)
    profile_id: Mapped[str] = mapped_column(
        ForeignKey("profiles.id", ondelete="CASCADE"), index=True
    )
    broker_id: Mapped[str]
    exposure: Mapped[str] = mapped_column(default="unknown")
    progress: Mapped[str] = mapped_column(default="none")
    response: Mapped[str] = mapped_column(default="none")
    verification: Mapped[str] = mapped_column(default="unverified")
    health: Mapped[str] = mapped_column(default="healthy")
    created_at: Mapped[int] = mapped_column(BigInteger)
    updated_at: Mapped[int] = mapped_column(BigInteger)
    payload: Mapped[str]
    sequence: Mapped[int] = mapped_column(default=0)
    revision: Mapped[int] = mapped_column(nullable=False)
    __mapper_args__ = {"version_id_col": revision}


class Evidence(Base):
    __tablename__ = "case_evidence"
    __table_args__ = (UniqueConstraint("case_id", "sequence"),)
    id: Mapped[str] = mapped_column(primary_key=True, default=uid)
    case_id: Mapped[str] = mapped_column(ForeignKey("cases.id", ondelete="CASCADE"), index=True)
    sequence: Mapped[int]
    at: Mapped[int] = mapped_column(BigInteger)
    payload: Mapped[str]


class Submission(Base):
    """One operation per subject/controller/listing generation, even on replay."""

    __tablename__ = "case_submissions"
    __table_args__ = (UniqueConstraint("profile_id", "controller", "generation"),)
    id: Mapped[str] = mapped_column(primary_key=True, default=uid)
    profile_id: Mapped[str] = mapped_column(ForeignKey("profiles.id", ondelete="CASCADE"))
    controller: Mapped[str]
    generation: Mapped[int]
    at: Mapped[int] = mapped_column(BigInteger)
    confirmed: Mapped[bool] = mapped_column(default=False)


class FixtureListing(Base):
    """World state of a test site, separate from the workflow and its evidence."""

    __tablename__ = "fixture_listings"
    case_id: Mapped[str] = mapped_column(
        ForeignKey("cases.id", ondelete="CASCADE"), primary_key=True
    )
    generation: Mapped[int] = mapped_column(default=1)
    visible: Mapped[bool] = mapped_column(default=True)


def _context(case: Case) -> str:
    return f"case:{case.profile_id}:{case.id}:{case.broker_id}"


def dimensions(c: Case) -> dict:
    return {
        key: getattr(c, key)
        for key in ("exposure", "progress", "response", "verification", "health")
    }


def _evidence_context(c: Case, row: Evidence) -> str:
    return f"{_context(c)}:evidence:{row.id}:{row.sequence}:{row.at}"


@dataclass
class File:
    case: Case
    data: dict

    @classmethod
    def load(cls, case: Case):
        value = unseal(case.payload, _context(case) + f":state:{case.sequence}")
        if value["states"] != dimensions(case):
            raise ValueError("Case state integrity check failed")
        return cls(case, value["data"])

    def save(self, db: Session, event: str, at: int, **evidence):
        c = self.case
        if not c.sequence:
            self.data["individual_references"] = True
        c.sequence += 1
        c.updated_at = at
        self.data.setdefault("urls", [])
        c.payload = seal(
            {"data": self.data, "states": dimensions(c)}, _context(c) + f":state:{c.sequence}"
        )
        row = Evidence(case_id=c.id, id=uid(), sequence=c.sequence, at=at)
        row.payload = seal(
            {
                "at": at,
                "event": event,
                **dimensions(c),
                # Copy source URLs only on fresh observations. Failed checks
                # and owner reports must not extend retention of stale URLs.
                "urls": self.data["urls"]
                if event in {"matched", "reappeared", "owner_observation", "owner_reappeared"}
                else [],
                **evidence,
            },
            _evidence_context(c, row),
        )
        db.add(row)
        audit(db, None, c.profile_id, "case." + event, c.id)
        db.flush()


def upgrade_references(db, at):
    """Convert cumulative owner URL lists using only provable first appearances.

    A missing prefix of the history gives no date for the oldest retained list.
    An additional URL in the next list can still be dated. Never guess a later
    timestamp from a different sighting. Preserve the encrypted event metadata.
    """
    from app.identity import Profile

    for c, days in db.execute(
        select(Case, Profile.retention_days)
        .join(Profile, Case.profile_id == Profile.id)
        .order_by(Case.id)
        .with_for_update(of=Case)
    ):
        file = File.load(c)
        d = file.data
        if d.get("source") != "owner" or d.get("individual_references"):
            continue
        cutoff = at - days * 86400
        dated = {}
        previous = set()
        known = True
        sequence = 0
        for row in db.scalars(select(Evidence).filter_by(case_id=c.id).order_by(Evidence.sequence)):
            if row.sequence != sequence + 1:
                known = False
                dated.clear()
            sequence = row.sequence
            context = _evidence_context(c, row)
            event = unseal(row.payload, context)
            if event["event"] in {"dispute", "evidence_expired"}:
                known = True
                previous.clear()
                dated.clear()
            if event["event"] not in {"owner_observation", "owner_reappeared"}:
                continue
            current = set(event.get("urls", []))
            delta = current - previous if known and row.at >= cutoff else set()
            if len(delta) != 1:
                delta.clear()
            dated = {k: v for k, v in dated.items() if k in current}
            dated.update(dict.fromkeys(delta, row.at))
            previous, known = current, True
            if current != delta:
                event["urls"] = sorted(delta)
                row.payload = seal(event, context)
        d["urls"] = [u for u in d["urls"] if u in dated]
        d["observed_urls"] = {u: dated[u] for u in d["urls"]}
        d["individual_references"] = True
        d.pop("checks", None)
        file.save(db, "listing_dates_reviewed", at)


def by_broker(db: Session, profile_id: str, broker_id: str, at: int) -> File:
    row = db.scalar(
        select(Case)
        .filter_by(profile_id=profile_id, broker_id=broker_id)
        .with_for_update()
        .execution_options(populate_existing=True)
    )
    if row:
        return File.load(row)
    case = Case(
        id=uid(),
        profile_id=profile_id,
        broker_id=broker_id,
        created_at=at,
        updated_at=at,
        payload="",
    )
    db.add(case)
    db.flush()
    return File(case, {"urls": []})


def case_group(db: Session, profile_id: str, brokers: tuple[str, ...]) -> dict[str, File]:
    rows = db.scalars(
        select(Case)
        .where(Case.profile_id == profile_id, Case.broker_id.in_(brokers))
        .order_by(Case.broker_id)
        .with_for_update()
        .execution_options(populate_existing=True)
    )
    return {c.broker_id: File.load(c) for c in rows}


def find(db: Session, profile_id: str, case_id: str) -> Case:
    c = db.scalar(select(Case).filter_by(profile_id=profile_id, id=case_id))
    if not c:
        raise HTTPException(404, "Case unavailable")
    return c


def histories(db: Session, profile_id: str, redacted: bool) -> dict[str, list[dict]]:
    histories = {}
    rows = db.execute(
        select(Case, Evidence)
        .join(Evidence)
        .where(Case.profile_id == profile_id)
        .order_by(Evidence.case_id, Evidence.sequence)
    )
    for case, row in rows:
        value = unseal(row.payload, _evidence_context(case, row))
        if redacted:
            value = {key: value[key] for key in ("at", "event", *dimensions(case))}
        histories.setdefault(case.id, []).append(value)
    return histories
