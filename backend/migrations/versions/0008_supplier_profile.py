"""supplier public profile fields from blueprint section D

Revision ID: 0008
Revises: 0007
Create Date: 2026-11-26

Adds region, country, story and photo_url. company_name stays the column name;
the API already exposes it as business_name.
"""
from typing import Sequence, Union
from alembic import op
import sqlalchemy as sa

revision: str = "0008"
down_revision: Union[str, None] = "0007"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column("suppliers", sa.Column("region", sa.String(100), nullable=True))
    op.add_column("suppliers", sa.Column("country", sa.String(100), nullable=True))
    op.add_column("suppliers", sa.Column("story", sa.Text(), nullable=True))
    op.add_column("suppliers", sa.Column("photo_url", sa.Text(), nullable=True))
    op.create_check_constraint(
        "ck_suppliers_photo_url_https", "suppliers",
        "photo_url IS NULL OR (photo_url LIKE 'https://%' AND length(photo_url) <= 500)",
    )


def downgrade() -> None:
    op.drop_constraint("ck_suppliers_photo_url_https", "suppliers", type_="check")
    op.drop_column("suppliers", "photo_url")
    op.drop_column("suppliers", "story")
    op.drop_column("suppliers", "country")
    op.drop_column("suppliers", "region")
