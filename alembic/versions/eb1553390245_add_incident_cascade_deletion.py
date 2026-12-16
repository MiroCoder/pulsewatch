"""add incident cascade deletion

Revision ID: eb1553390245
Revises: 3688fb917c25
"""
from typing import Sequence, Union

from alembic import op

revision: str = "eb1553390245"
down_revision: Union[str, Sequence[str], None] = "3688fb917c25"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.drop_constraint("incidents_monitor_id_fkey", "incidents", type_="foreignkey")
    op.create_foreign_key(
        "incidents_monitor_id_fkey", "incidents", "monitors",
        ["monitor_id"], ["id"], ondelete="CASCADE"
    )


def downgrade() -> None:
    op.drop_constraint("incidents_monitor_id_fkey", "incidents", type_="foreignkey")
    op.create_foreign_key(
        "incidents_monitor_id_fkey", "incidents", "monitors",
        ["monitor_id"], ["id"]
    )
