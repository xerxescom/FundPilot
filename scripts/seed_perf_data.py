"""为性能复测造一份确定性的合成数据（仅供 scratch 库使用）。

安全守卫（两道，缺一不可）：
1. 环境变量 ``FUNDPILOT_PERF=1``；
2. ``DATABASE_URL`` 指向的库名必须包含 ``perf``。

脚本会清空上述库里的业务表，请在专用临时库上运行，例如：
    docker exec fundpilot_postgres psql -U postgres -c "CREATE DATABASE fundpilot_perf"
    FUNDPILOT_PERF=1 DATABASE_URL=postgresql+psycopg2://postgres:postgres@localhost:5432/fundpilot_perf \
        python scripts/seed_perf_data.py

数据规模：30 只基金（自选 + 净值 750 天 + 指标 + 评分）、10 只股票（日线 750 天）、
25 个持仓（含定投买卖/红利再投/拆分等价事件口径的流水）、31 条现金事件。
"""

from __future__ import annotations

import os
import random
import sys
import time
from datetime import date, timedelta
from decimal import Decimal

from sqlalchemy import delete, func, insert, select
from sqlalchemy.engine import make_url

from app.core.config import get_settings
from app.db.models import (
    AssetInfo,
    AssetPriceDaily,
    FundIndicator,
    FundInfo,
    FundNav,
    FundScore,
    PortfolioCashEvent,
    PortfolioPosition,
    PortfolioTransaction,
    Watchlist,
)
from app.db.session import SessionLocal

PERF_ENV_FLAG = "FUNDPILOT_PERF"
FUND_COUNT = 30
STOCK_COUNT = 10


def _guard() -> None:
    if os.environ.get(PERF_ENV_FLAG) != "1":
        raise SystemExit(f"请设置 {PERF_ENV_FLAG}=1 再运行（脚本会清空目标库的业务表）")
    database = make_url(get_settings().database_url).database or ""
    if "perf" not in database.lower():
        raise SystemExit(f"拒绝执行：DATABASE_URL 指向 {database!r}，库名需包含 'perf'（防误伤真实库）")


def _trading_days(start: date, end: date) -> list[date]:
    days, current = [], start
    while current <= end:
        if current.weekday() < 5:
            days.append(current)
        current += timedelta(days=1)
    return days


def seed() -> dict[str, int]:
    random.seed(42)
    today = date.today()
    start = today - timedelta(days=750)
    funds = [f"{index:06d}" for index in range(1, FUND_COUNT + 1)]
    stocks = [f"6000{index:02d}" for index in range(1, STOCK_COUNT + 1)]
    days = _trading_days(start, today)

    with SessionLocal() as db:
        for model in (
            PortfolioTransaction, PortfolioCashEvent, PortfolioPosition, AssetPriceDaily,
            AssetInfo, FundNav, FundIndicator, FundScore, FundInfo, Watchlist,
        ):
            db.execute(delete(model))

        db.execute(insert(FundInfo), [
            {"fund_code": code, "fund_name": f"合成基金{index:02d}", "fund_type": "混合型",
             "fund_company": "合成基金公司", "tracking_index": "沪深300", "buy_status": "开放申购"}
            for index, code in enumerate(funds, start=1)
        ])
        db.execute(insert(Watchlist), [
            {"fund_code": code, "fund_name": f"合成基金{index:02d}", "industry": "宽基",
             "group_name": "default", "is_active": True}
            for index, code in enumerate(funds, start=1)
        ])

        nav_rows, indicator_rows, score_rows = [], [], []
        nav_index: dict[str, list[Decimal]] = {}
        for code in funds:
            nav = Decimal(str(round(random.uniform(1.0, 3.0), 4)))
            series: list[Decimal] = []
            for day in days:
                nav = max(Decimal("0.2"), nav * (Decimal("1") + Decimal(str(round(random.uniform(-0.02, 0.02), 5)))))
                series.append(nav)
                nav_rows.append({"fund_code": code, "nav_date": day,
                                 "unit_nav": nav.quantize(Decimal("0.0001")),
                                 "accumulated_nav": nav.quantize(Decimal("0.0001")),
                                 "daily_return": None, "source": "perf"})
            nav_index[code] = series
            indicator_rows.append({"fund_code": code, "calc_date": days[-1], "return_1w": Decimal("0.01"),
                                   "return_1m": Decimal("0.02"), "return_3m": Decimal("0.03"),
                                   "return_6m": Decimal("0.05"), "return_1y": Decimal("0.08"),
                                   "max_drawdown_1y": Decimal("-0.15"), "volatility_1y": Decimal("0.18"),
                                   "sharpe_1y": Decimal("0.5"), "win_rate_1y": Decimal("0.55")})
            score_rows.append({"fund_code": code, "score_date": days[-1], "total_score": Decimal("72.5"),
                               "return_score": Decimal("15"), "drawdown_score": Decimal("12"),
                               "volatility_score": Decimal("12"), "stability_score": Decimal("12"),
                               "size_score": Decimal("10"), "trade_status_score": Decimal("11.5"),
                               "rating": "推荐", "reason": "合成数据"})
        for chunk in range(0, len(nav_rows), 5000):
            db.execute(insert(FundNav), nav_rows[chunk:chunk + 5000])
        db.execute(insert(FundIndicator), indicator_rows)
        db.execute(insert(FundScore), score_rows)

        price_rows: list[dict] = []
        price_index: dict[str, list[Decimal]] = {}
        db.execute(insert(AssetInfo), [
            {"asset_code": code, "asset_type": "stock", "asset_name": f"合成股票{index}",
             "market": "SH", "currency": "CNY", "industry": "制造"}
            for index, code in enumerate(stocks, start=1)
        ])
        for code in stocks:
            price = Decimal(str(round(random.uniform(8, 60), 2)))
            series = []
            for day in days:
                price = max(Decimal("1"), price * (Decimal("1") + Decimal(str(round(random.uniform(-0.03, 0.03), 5)))))
                series.append(price)
                price_rows.append({"asset_code": code, "price_date": day,
                                   "close": price.quantize(Decimal("0.01")),
                                   "raw_close": price.quantize(Decimal("0.01")),
                                   "daily_return": None, "source": "perf"})
            price_index[code] = series
        for chunk in range(0, len(price_rows), 5000):
            db.execute(insert(AssetPriceDaily), price_rows[chunk:chunk + 5000])

        transactions: list[dict] = []
        positions: list[dict] = []
        asset_streams = [("fund", code, nav_index[code]) for code in funds[:15]]
        asset_streams += [("stock", code, price_index[code]) for code in stocks]
        for order, (asset_type, code, series) in enumerate(asset_streams):
            entry = days[order % 30]
            price = series[days.index(entry)]
            share = (Decimal("20000") / price).quantize(Decimal("0.0001"))
            transactions.append({"fund_code": code, "asset_type": asset_type, "asset_code": code,
                                 "trade_date": entry, "trade_type": "opening", "amount": Decimal("20000"),
                                 "nav": price.quantize(Decimal("0.000001")), "share": share,
                                 "fee": Decimal("0"), "note": "期初持仓", "source": "opening",
                                 "realized_pnl": None})
            held = share
            month_index = 0
            for day in days[days.index(entry) + 20::45]:
                price = series[days.index(day)]
                kind = month_index % 6
                if kind == 5 and held > Decimal("50"):
                    sell_share = (held * Decimal("0.1")).quantize(Decimal("0.0001"))
                    transactions.append({"fund_code": code, "asset_type": asset_type, "asset_code": code,
                                         "trade_date": day, "trade_type": "sell",
                                         "amount": (sell_share * price).quantize(Decimal("0.0001")),
                                         "nav": price.quantize(Decimal("0.000001")), "share": sell_share,
                                         "fee": Decimal("1"), "note": "定投卖出", "source": "perf",
                                         "realized_pnl": None})
                    held -= sell_share
                elif kind == 4:
                    add_share = (Decimal("200") / price).quantize(Decimal("0.0001"))
                    transactions.append({"fund_code": code, "asset_type": asset_type, "asset_code": code,
                                         "trade_date": day, "trade_type": "dividend_reinvest",
                                         "amount": Decimal("200"), "nav": price.quantize(Decimal("0.000001")),
                                         "share": add_share, "fee": Decimal("0"), "note": "红利再投",
                                         "source": "perf", "realized_pnl": None})
                    held += add_share
                else:
                    amount = Decimal(str(random.randint(500, 2000)))
                    add_share = (amount / price).quantize(Decimal("0.0001"))
                    transactions.append({"fund_code": code, "asset_type": asset_type, "asset_code": code,
                                         "trade_date": day, "trade_type": "buy", "amount": amount,
                                         "nav": price.quantize(Decimal("0.000001")), "share": add_share,
                                         "fee": Decimal("1"), "note": "定投", "source": "perf",
                                         "realized_pnl": None})
                    held += add_share
                month_index += 1
            last_price = series[-1]
            positions.append({"fund_code": code, "asset_type": asset_type, "asset_code": code,
                              "holding_share": held,
                              "holding_amount": (held * last_price).quantize(Decimal("0.0001")),
                              "cost_nav": last_price.quantize(Decimal("0.000001")), "buy_date": entry,
                              "note": "由交易记录自动汇总"})
        for chunk in range(0, len(transactions), 2000):
            db.execute(insert(PortfolioTransaction), transactions[chunk:chunk + 2000])
        db.execute(insert(PortfolioPosition), positions)

        cash = [{"event_date": start, "event_type": "opening_balance", "amount": Decimal("200000"),
                 "note": "期初现金", "source": "perf"}]
        for step in range(30):
            day = days[(step + 1) * 20] if (step + 1) * 20 < len(days) else days[-1]
            if step % 3 == 2:
                cash.append({"event_date": day, "event_type": "withdraw", "amount": Decimal("3000"),
                             "note": "取出", "source": "perf"})
            else:
                cash.append({"event_date": day, "event_type": "deposit", "amount": Decimal("5000"),
                             "note": "追加", "source": "perf"})
        db.execute(insert(PortfolioCashEvent), cash)
        db.commit()

        return {
            "positions": db.scalar(select(func.count()).select_from(PortfolioPosition)) or 0,
            "transactions": db.scalar(select(func.count()).select_from(PortfolioTransaction)) or 0,
            "cash_events": db.scalar(select(func.count()).select_from(PortfolioCashEvent)) or 0,
            "fund_nav": db.scalar(select(func.count()).select_from(FundNav)) or 0,
            "asset_price": db.scalar(select(func.count()).select_from(AssetPriceDaily)) or 0,
            "watchlist": db.scalar(select(func.count()).select_from(Watchlist)) or 0,
        }


def main() -> int:
    _guard()
    started = time.perf_counter()
    counts = seed()
    print(f"合成数据完成（{time.perf_counter() - started:.1f}s）：{counts}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
