"""Use the application connection without exposing credentials in a configuration file."""

from alembic import context

from app import (  # noqa: F401
    ai,
    auth,
    autopilot,
    cases,
    dependents,
    identity,
    migration,
    models,
    notify,
    rights,
    targets,
)
from app.db import Base, engine

with engine.connect() as connection:
    context.configure(connection=connection, target_metadata=Base.metadata, compare_type=True)
    with context.begin_transaction():
        context.run_migrations()
