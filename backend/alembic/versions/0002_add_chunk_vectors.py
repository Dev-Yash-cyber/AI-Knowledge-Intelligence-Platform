"""Add chunk_vectors table for PostgreSQL serverless vector retrieval.

Revision ID: 0002_add_chunk_vectors
Revises: 0001_initial_schema
Create Date: 2026-12-08 18:48:00
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0002_add_chunk_vectors"
down_revision: str | Sequence[str] | None = "0001_initial_schema"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "chunk_vectors",
        sa.Column("chunk_id", sa.String(length=36), nullable=False),
        sa.Column("workspace_id", sa.String(length=36), nullable=False),
        sa.Column("document_id", sa.String(length=36), nullable=False),
        sa.Column("page_number", sa.Integer(), nullable=False),
        sa.Column("chunk_index", sa.Integer(), nullable=False),
        sa.Column("dense_vector", sa.JSON(), nullable=False),
        sa.Column("tokens", sa.JSON(), nullable=False),
        sa.ForeignKeyConstraint(
            ["chunk_id"],
            ["chunks.id"],
            name=op.f("fk_chunk_vectors_chunk_id_chunks"),
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["document_id"],
            ["documents.id"],
            name=op.f("fk_chunk_vectors_document_id_documents"),
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["workspace_id"],
            ["workspaces.id"],
            name=op.f("fk_chunk_vectors_workspace_id_workspaces"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("chunk_id", name=op.f("pk_chunk_vectors")),
    )
    op.create_index(op.f("ix_chunk_vectors_document_id"), "chunk_vectors", ["document_id"], unique=False)
    op.create_index(op.f("ix_chunk_vectors_workspace_id"), "chunk_vectors", ["workspace_id"], unique=False)
    op.create_index("ix_chunk_vectors_ws_doc", "chunk_vectors", ["workspace_id", "document_id"], unique=False)


def downgrade() -> None:
    op.drop_index("ix_chunk_vectors_ws_doc", table_name="chunk_vectors")
    op.drop_index(op.f("ix_chunk_vectors_workspace_id"), table_name="chunk_vectors")
    op.drop_index(op.f("ix_chunk_vectors_document_id"), table_name="chunk_vectors")
    op.drop_table("chunk_vectors")
