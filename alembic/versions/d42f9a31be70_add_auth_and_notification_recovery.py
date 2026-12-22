"""Add users, monitor ownership and notification recovery fields.

Revision ID: d42f9a31be70
Revises: cbc59a59f212
"""
import secrets

from alembic import op
from argon2 import PasswordHasher
import sqlalchemy as sa

revision = "d42f9a31be70"
down_revision = "cbc59a59f212"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "users",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("email", sa.String(254), nullable=False, unique=True),
        sa.Column("password_hash", sa.String(255), nullable=False),
        sa.Column("is_active", sa.Boolean(), server_default=sa.true(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=True),
    )
    op.add_column("monitors", sa.Column("owner_id", sa.Integer(), nullable=True))
    # Preserve pre-authentication monitors and their history without exposing
    # them to newly registered users. Pause these monitors until explicitly assigned.
    op.execute(
        sa.text(
            "INSERT INTO users (email, password_hash, is_active) "
            "SELECT :email, :password_hash, false "
            "WHERE EXISTS (SELECT 1 FROM monitors WHERE owner_id IS NULL)"
        ).bindparams(
            email="legacy-import@pulsewatch.invalid",
            password_hash=PasswordHasher().hash(secrets.token_urlsafe(48)),
        )
    )
    op.execute(
        sa.text(
            "UPDATE monitors SET owner_id = "
            "(SELECT id FROM users WHERE email = :email), is_active = false "
            "WHERE owner_id IS NULL"
        ).bindparams(email="legacy-import@pulsewatch.invalid")
    )
    op.alter_column("monitors", "owner_id", existing_type=sa.Integer(), nullable=False)
    op.create_foreign_key("monitors_owner_id_fkey", "monitors", "users", ["owner_id"], ["id"], ondelete="CASCADE")
    op.create_index("ix_monitors_owner_id", "monitors", ["owner_id"])

    op.add_column("notifications", sa.Column("reason", sa.String(200), nullable=True))
    op.add_column("notifications", sa.Column("processing_started_at", sa.DateTime(timezone=True), nullable=True))
    op.add_column("notifications", sa.Column("claim_token", sa.String(36), nullable=True))


def downgrade() -> None:
    op.drop_column("notifications", "claim_token")
    op.drop_column("notifications", "processing_started_at")
    op.drop_column("notifications", "reason")
    op.drop_index("ix_monitors_owner_id", table_name="monitors")
    op.drop_constraint("monitors_owner_id_fkey", "monitors", type_="foreignkey")
    op.drop_column("monitors", "owner_id")
    op.drop_table("users")
