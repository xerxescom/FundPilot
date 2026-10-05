from datetime import datetime
from typing import Any

from sqlalchemy import JSON, Boolean, DateTime, String, Text, UniqueConstraint, func
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base


class AlertEvent(Base):
    __tablename__ = "alert_event"
    __table_args__ = (
        UniqueConstraint("alert_type", "fund_code", "title", name="uq_alert_type_code_title"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    alert_type: Mapped[str] = mapped_column(String(100), index=True)
    fund_code: Mapped[str | None] = mapped_column(String(20), index=True)
    alert_level: Mapped[str | None] = mapped_column(String(20))
    title: Mapped[str | None] = mapped_column(String(255))
    content: Mapped[str | None] = mapped_column(Text)
    status: Mapped[str] = mapped_column(String(20), default="unread", server_default="unread", index=True)
    is_read: Mapped[bool] = mapped_column(Boolean, default=False)
    created_at: Mapped[datetime] = mapped_column(DateTime, server_default=func.now())
    # 生命周期：条件恢复后置 expired 并记录时间；再次触发时回置 unread
    resolved_at: Mapped[datetime | None] = mapped_column(DateTime)
    evidence_json: Mapped[Any | None] = mapped_column(JSON)

    @property
    def evidence(self) -> Any | None:
        """响应字段别名（Pydantic from_attributes 直接读取）。"""
        return self.evidence_json
