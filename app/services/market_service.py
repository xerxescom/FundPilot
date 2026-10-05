from __future__ import annotations

from datetime import date

import pandas as pd
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.metrics import record_data_source_request
from app.data_source.akshare_client import AkshareFundDataSource
from app.db.models import MarketIndexDaily, MarketValuationDaily
from app.services.nav_service import decimal_or_none
from app.services.task_log_service import run_logged

DEFAULT_MARKET_INDEXES = {
    # Broad and style benchmarks
    "sh000300": "沪深300",
    "sh000905": "中证500",
    "sh000852": "中证1000",
    "sz399006": "创业板指",
    "sh000016": "上证50",
    "sh000001": "上证指数",
    "sh000688": "科创50",
    # Industry and theme valuation references
    "sh000932": "中证消费",
    "sh000933": "中证医药",
    "sh000993": "全指信息",
    "sh000819": "中证有色",
    "sh000813": "细分化工",
    "sz399808": "中证新能源",
    "sz399976": "CS新能车",
    "sz399986": "中证银行",
    "sz399975": "证券公司",
    "sz399967": "中证军工",
    "sz399971": "中证传媒",
    "sz399998": "中证煤炭",
    "sz399997": "中证白酒",
}


def upsert_market_rows(db: Session, index_name: str, rows: pd.DataFrame) -> int:
    count = 0
    for _, row in rows.iterrows():
        index_code = str(row["index_code"])
        trade_date: date = row["trade_date"]
        existing = db.scalar(
            select(MarketIndexDaily).where(
                MarketIndexDaily.index_code == index_code,
                MarketIndexDaily.trade_date == trade_date,
            )
        )
        values = {
            "index_name": index_name,
            "close": decimal_or_none(row.get("close"), "0.0001"),
            "daily_return": decimal_or_none(row.get("daily_return")),
            "source": row.get("source"),
        }
        if existing:
            for key, value in values.items():
                setattr(existing, key, value)
        else:
            db.add(MarketIndexDaily(index_code=index_code, trade_date=trade_date, **values))
        count += 1
    db.commit()
    return count


def upsert_market_valuation_rows(db: Session, index_name: str, rows: pd.DataFrame) -> int:
    count = 0
    for _, row in rows.iterrows():
        index_code = str(row["index_code"])
        trade_date: date = row["trade_date"]
        existing = db.scalar(
            select(MarketValuationDaily).where(
                MarketValuationDaily.index_code == index_code,
                MarketValuationDaily.trade_date == trade_date,
            )
        )
        values = {
            "index_name": index_name,
            "pe_ttm": decimal_or_none(row.get("pe_ttm"), "0.0001"),
            "pe_percentile": decimal_or_none(row.get("pe_percentile"), "0.0001"),
            "source": row.get("source"),
        }
        if existing:
            for key, value in values.items():
                setattr(existing, key, value)
        else:
            db.add(MarketValuationDaily(index_code=index_code, trade_date=trade_date, **values))
        count += 1
    db.commit()
    return count


def sync_market_index(db: Session, index_code: str, index_name: str) -> int:
    try:
        rows = AkshareFundDataSource().get_market_index_history(index_code)
        count = upsert_market_rows(db, index_name, rows)
    except Exception:
        record_data_source_request("akshare", "market_index", "failed")
        raise
    record_data_source_request("akshare", "market_index", "success")
    return count


def sync_market_valuation(db: Session, index_code: str, index_name: str) -> int:
    try:
        rows = AkshareFundDataSource().get_market_index_valuation(index_code, index_name)
        if rows.empty:
            record_data_source_request("akshare", "market_valuation", "empty")
            return 0
        count = upsert_market_valuation_rows(db, index_name, rows)
    except Exception:
        record_data_source_request("akshare", "market_valuation", "failed")
        raise
    record_data_source_request("akshare", "market_valuation", "success")
    return count


def sync_market_context(db: Session) -> dict[str, int | str]:
    def _sync() -> dict[str, int | str]:
        result: dict[str, int | str] = {}
        for index_code, index_name in DEFAULT_MARKET_INDEXES.items():
            try:
                result[index_code] = sync_market_index(db, index_code, index_name)
                result[f"{index_code}_valuation"] = sync_market_valuation(db, index_code, index_name)
            except Exception as exc:
                result[index_code] = f"failed: {exc}"
        return result

    return run_logged(db, "sync_market_context", _sync)


def _recent_index_rows(db: Session, codes: list[str], limit: int = 60) -> dict[str, list[MarketIndexDaily]]:
    """每个指数最近 N 条行情（一条窗口查询），按日期倒序。"""
    if not codes:
        return {}
    ranked = (
        select(
            MarketIndexDaily.id.label("row_id"),
            func.row_number()
            .over(
                partition_by=MarketIndexDaily.index_code,
                order_by=(MarketIndexDaily.trade_date.desc(), MarketIndexDaily.id.desc()),
            )
            .label("rank"),
        )
        .where(MarketIndexDaily.index_code.in_(codes))
        .subquery()
    )
    rows = db.scalars(
        select(MarketIndexDaily)
        .join(ranked, MarketIndexDaily.id == ranked.c.row_id)
        .where(ranked.c.rank <= limit)
        .order_by(MarketIndexDaily.index_code.asc(), MarketIndexDaily.trade_date.desc())
    )
    grouped: dict[str, list[MarketIndexDaily]] = {}
    for row in rows:
        grouped.setdefault(row.index_code, []).append(row)
    return grouped


def _latest_valuation_map(db: Session, codes: list[str]) -> dict[str, MarketValuationDaily]:
    if not codes:
        return {}
    ranked = (
        select(
            MarketValuationDaily.id.label("row_id"),
            func.row_number()
            .over(
                partition_by=MarketValuationDaily.index_code,
                order_by=(MarketValuationDaily.trade_date.desc(), MarketValuationDaily.id.desc()),
            )
            .label("rank"),
        )
        .where(MarketValuationDaily.index_code.in_(codes))
        .subquery()
    )
    rows = db.scalars(
        select(MarketValuationDaily)
        .join(ranked, MarketValuationDaily.id == ranked.c.row_id)
        .where(ranked.c.rank == 1)
    )
    return {row.index_code: row for row in rows}


def latest_market_context(db: Session) -> list[dict]:
    codes = list(DEFAULT_MARKET_INDEXES)
    rows_by_code = _recent_index_rows(db, codes)
    valuations = _latest_valuation_map(db, codes)
    context = []
    for index_code, index_name in DEFAULT_MARKET_INDEXES.items():
        rows = rows_by_code.get(index_code, [])
        if not rows:
            context.append(
                {
                    "index_code": index_code,
                    "index_name": index_name,
                    "trade_date": None,
                    "close": None,
                    "daily_return": None,
                    "return_1m": None,
                    "pe_ttm": None,
                    "pe_percentile": None,
                    "valuation_date": None,
                    "source": None,
                }
            )
            continue
        latest = rows[0]
        oldest = rows[-1]
        valuation = valuations.get(index_code)
        return_1m = (
            float(latest.close / oldest.close - 1)
            if latest.close is not None and oldest.close is not None and oldest.close
            else None
        )
        context.append(
            {
                "index_code": latest.index_code,
                "index_name": latest.index_name,
                "trade_date": latest.trade_date,
                "close": float(latest.close) if latest.close is not None else None,
                "daily_return": float(latest.daily_return) if latest.daily_return is not None else None,
                "return_1m": return_1m,
                "pe_ttm": float(valuation.pe_ttm) if valuation and valuation.pe_ttm is not None else None,
                "pe_percentile": float(valuation.pe_percentile)
                if valuation and valuation.pe_percentile is not None
                else None,
                "valuation_date": valuation.trade_date if valuation else None,
                "source": latest.source,
            }
        )
    return context
