"""Add raw (unadjusted) close to asset_price_daily for valuation caliber.

Revision ID: 0012_asset_price_raw_close
Revises: 0011_alert_lifecycle
Create Date: 2026-10-05
"""

from alembic import op
import sqlalchemy as sa


revision = "0012_asset_price_raw_close"
down_revision = "0011_alert_lifecycle"
branch_labels = None
depends_on = None


def _has_column(inspector, table_name: str, column_name: str) -> bool:
    return column_name in {column["name"] for column in inspector.get_columns(table_name)}


def upgrade() -> None:
    bind = op.get_bind()
    inspector = sa.inspect(bind)
    if "asset_price_daily" not in set(inspector.get_table_names()):
        # 0001 的 create_all 已按当前模型建表时无需处理；表缺失说明初始迁移未跑过。
        return
    if not _has_column(inspector, "asset_price_daily", "raw_close"):
        op.add_column("asset_price_daily", sa.Column("raw_close", sa.Numeric(20, 6), nullable=True))


def downgrade() -> None:
    # 与 0006/0007/0008/0010/0011 一致：新增列在降级时保留，避免破坏性丢失。
    return None
