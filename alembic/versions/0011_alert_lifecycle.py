"""Add alert lifecycle columns (resolved_at / evidence_json) and status index.

Revision ID: 0011_alert_lifecycle
Revises: 0010_import_batch_rollback
Create Date: 2026-10-04
"""

from alembic import op
import sqlalchemy as sa


revision = "0011_alert_lifecycle"
down_revision = "0010_import_batch_rollback"
branch_labels = None
depends_on = None


def _has_column(inspector, table_name: str, column_name: str) -> bool:
    return column_name in {column["name"] for column in inspector.get_columns(table_name)}


def _has_index(inspector, table_name: str, index_name: str) -> bool:
    return index_name in {index["name"] for index in inspector.get_indexes(table_name)}


def upgrade() -> None:
    bind = op.get_bind()
    inspector = sa.inspect(bind)
    if "alert_event" not in set(inspector.get_table_names()):
        # 0001 的 create_all 已按当前模型建表时无需处理；表缺失说明初始迁移未跑过。
        return
    for column_name, column_type in (
        ("resolved_at", sa.DateTime()),
        ("evidence_json", sa.JSON()),
    ):
        if not _has_column(inspector, "alert_event", column_name):
            op.add_column("alert_event", sa.Column(column_name, column_type, nullable=True))
    if not _has_index(inspector, "alert_event", "ix_alert_event_status_created_at"):
        op.create_index(
            "ix_alert_event_status_created_at", "alert_event", ["status", "created_at"]
        )


def downgrade() -> None:
    # 与 0006/0007/0008/0010 一致：新增列与索引在降级时保留，避免破坏性丢失。
    return None
