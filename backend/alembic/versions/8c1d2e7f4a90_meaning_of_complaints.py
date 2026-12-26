"""Meaning of a complaint as a vector (pgvector)"""

from collections.abc import Sequence

import sqlalchemy as sa
from pgvector.sqlalchemy import Vector

from alembic import op

revision: str = "8c1d2e7f4a90"
down_revision: str | None = "572fac50ba54"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.execute("CREATE EXTENSION IF NOT EXISTS vector")
    op.add_column("complaints", sa.Column("embedding", Vector(384), nullable=True))
    op.create_index(
        "ix_complaints_embedding",
        "complaints",
        ["embedding"],
        postgresql_using="hnsw",
        postgresql_ops={"embedding": "vector_cosine_ops"},
    )


def downgrade() -> None:
    op.drop_index("ix_complaints_embedding", table_name="complaints")
    op.drop_column("complaints", "embedding")
