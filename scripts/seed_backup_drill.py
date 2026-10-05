"""为「备份 → 恢复 → 对账」演练写入一组确定性数据。

安全守卫：``DATABASE_URL`` 指向的库名必须包含 ``drill``，
避免误写到开发库或生产库。CI 的 postgres job 用它在演练库上造数。

Run:
    DATABASE_URL=postgresql+psycopg2://postgres:postgres@localhost:5432/fundpilot_drill \
        python scripts/seed_backup_drill.py
"""

from __future__ import annotations

import sys
from datetime import date
from decimal import Decimal

from sqlalchemy import func, insert, select
from sqlalchemy.engine import make_url

from app.core.config import get_settings
from app.db.models import (
    AIReport,
    FundNav,
    FundScore,
    PortfolioPosition,
    PortfolioTransaction,
    TaskBatch,
)
from app.db.session import SessionLocal

FUND_CODE = "000001"
TRADE_DATE = date(2026, 1, 5)


def _guard() -> None:
    database = make_url(get_settings().database_url).database or ""
    if "drill" not in database.lower():
        raise SystemExit(f"拒绝执行：DATABASE_URL 指向 {database!r}，库名需包含 'drill'")


def seed() -> dict[str, int]:
    with SessionLocal() as db:
        db.execute(insert(PortfolioPosition), [
            {
                "fund_code": FUND_CODE,
                "asset_type": "fund",
                "asset_code": FUND_CODE,
                "holding_share": Decimal("1000.0000"),
                "holding_amount": Decimal("1234.5678"),
                "cost_nav": Decimal("1.234568"),
                "buy_date": TRADE_DATE,
                "note": "演练数据",
            }
        ])
        db.execute(insert(PortfolioTransaction), [
            {
                "fund_code": FUND_CODE,
                "asset_type": "fund",
                "asset_code": FUND_CODE,
                "trade_date": TRADE_DATE,
                "trade_type": "opening",
                "amount": Decimal("1234.5678"),
                "nav": Decimal("1.234568"),
                "share": Decimal("1000.0000"),
                "fee": Decimal("0"),
                "note": "期初持仓",
                "source": "opening",
            }
        ])
        db.execute(insert(FundNav), [
            {
                "fund_code": FUND_CODE,
                "nav_date": date(2026, 1, 5 + offset),
                "unit_nav": Decimal("1.2000") + Decimal(offset) / 100,
                "accumulated_nav": Decimal("1.2000") + Decimal(offset) / 100,
                "daily_return": Decimal("0.0010"),
                "source": "drill",
            }
            for offset in range(5)
        ])
        db.execute(insert(FundScore), [
            {
                "fund_code": FUND_CODE,
                "score_date": date(2026, 1, 9),
                "total_score": Decimal("72.50"),
                "rating": "推荐",
                "reason": "演练数据",
            }
        ])
        db.execute(insert(AIReport), [
            {
                "report_type": "fund",
                "target_code": FUND_CODE,
                "content": "演练报告",
                "model_name": "drill",
                "is_fallback": True,
            }
        ])
        db.execute(insert(TaskBatch), [
            {
                "batch_type": "daily_update",
                "idempotency_key": "daily_update:2026-01-09:drill",
                "status": "success",
                "trade_date": date(2026, 1, 9),
            }
        ])
        db.commit()
        return {
            "portfolio_position": db.scalar(select(func.count()).select_from(PortfolioPosition)) or 0,
            "portfolio_transaction": db.scalar(select(func.count()).select_from(PortfolioTransaction)) or 0,
            "fund_nav": db.scalar(select(func.count()).select_from(FundNav)) or 0,
            "fund_score": db.scalar(select(func.count()).select_from(FundScore)) or 0,
            "ai_report": db.scalar(select(func.count()).select_from(AIReport)) or 0,
            "task_batch": db.scalar(select(func.count()).select_from(TaskBatch)) or 0,
        }


def main() -> int:
    _guard()
    counts = seed()
    print(f"演练数据写入完成：{counts}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
