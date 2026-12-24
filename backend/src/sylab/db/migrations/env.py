"""Alembic entry point, always run on a connection given by ``sylab.db.engine``.

To add a migration after editing ``models.py``, from ``backend/``:

    uv run python -m sylab.db.revise "what changed"
"""

from alembic import context

from sylab.db.models import Base

context.configure(
    connection=context.config.attributes["connection"],
    target_metadata=Base.metadata,
    compare_type=True,
    render_as_batch=True,  # SQLite cannot alter most things in place
)
with context.begin_transaction():
    context.run_migrations()
