"""Bring the schema to the models: unique emails, NOT NULL columns, missing indexes

Revision ID: 004
Revises: 003
Create Date: 2026-12-27 00:00:00.000000

What happens to rows that stand in the way:
  - Several users with one email: the oldest account keeps it, the others lose theirs (NULL)
    and are named in the log. Nobody is locked out, sign-in goes by username.
  - An empty timestamp becomes the time of this migration, an empty side of a defect box 0.
    The services never write either.

A downgrade restores the schema, not the emails.
"""
import logging
from typing import Sequence, Union
from alembic import op
import sqlalchemy as sa

revision: str = "004"
down_revision: Union[str, None] = "003"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

logger = logging.getLogger("alembic.runtime.migration")

_FILLED = [
    ("users", "created_at", "now()"),
    ("inspections", "inspected_at", "now()"),
    ("defect_detections", "created_at", "now()"),
    ("defect_detections", "x", "0"),
    ("defect_detections", "y", "0"),
    ("defect_detections", "w", "0"),
    ("defect_detections", "h", "0"),
    ("model_versions", "created_at", "now()"),
    ("audit_logs", "timestamp", "now()"),
]


def upgrade() -> None:
    cleared = op.get_bind().execute(sa.text(
        "UPDATE users SET email = NULL FROM ("
        "  SELECT id, row_number() OVER (PARTITION BY email ORDER BY created_at, id) AS place"
        "  FROM users WHERE email IS NOT NULL"
        ") AS ranked WHERE users.id = ranked.id AND ranked.place > 1 RETURNING users.username"
    )).scalars().all()
    if cleared:
        logger.warning("Email removed, an older account has the same one: %s", ", ".join(cleared))
    op.create_unique_constraint("users_email_key", "users", ["email"])

    for table, column, value in _FILLED:
        op.execute(f'UPDATE {table} SET "{column}" = {value} WHERE "{column}" IS NULL')
        op.alter_column(table, column, nullable=False)

    # The models ask for one unique index where 001 made a constraint
    op.create_index("ix_users_username", "users", ["username"], unique=True)
    op.drop_constraint("users_username_key", "users")
    op.create_index("ix_inspections_inspection_id", "inspections", ["inspection_id"], unique=True)
    op.drop_constraint("inspections_inspection_id_key", "inspections")

    op.create_index("ix_defect_detections_inspection_id", "defect_detections", ["inspection_id"])
    op.create_index("ix_model_versions_model_name", "model_versions", ["model_name"])


def downgrade() -> None:
    op.drop_index("ix_model_versions_model_name")
    op.drop_index("ix_defect_detections_inspection_id")
    op.create_unique_constraint("inspections_inspection_id_key", "inspections", ["inspection_id"])
    op.drop_index("ix_inspections_inspection_id")
    op.create_unique_constraint("users_username_key", "users", ["username"])
    op.drop_index("ix_users_username")
    for table, column, _ in reversed(_FILLED):
        op.alter_column(table, column, nullable=True)
    op.drop_constraint("users_email_key", "users")
