from datetime import datetime

from pydantic import BaseModel, ConfigDict, Field


class AlertOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    alert_type: str
    fund_code: str | None = None
    fund_name: str | None = None
    alert_level: str | None = None
    title: str | None = None
    content: str | None = None
    status: str = "unread"
    is_read: bool
    created_at: datetime
    resolved_at: datetime | None = None
    evidence: dict | None = None


class AlertUpdate(BaseModel):
    status: str


class AlertBatchUpdate(BaseModel):
    ids: list[int] = Field(min_length=1, max_length=500)
    status: str


class AlertBatchUpdateOut(BaseModel):
    updated: int
