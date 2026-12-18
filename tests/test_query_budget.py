"""查询预算回归：热路径必须保持批量查询，不能回退成逐持仓 N+1。

预算取实测值的两倍上下（见 scripts/perf_probe.py），足够宽以免噪声误报，
又足以在重新引入逐持仓查询时立刻失败。
"""

from datetime import date, timedelta
from decimal import Decimal

from app.db.models import AssetPriceDaily, FundNav
from app.services import account_service, portfolio_service

START = date(2026, 1, 1)
DAYS = 40


def _seed(db, fund_count: int = 3, stock_count: int = 3) -> None:
    for index in range(fund_count):
        code = f"0001{index:02d}"
        portfolio_service.create_transaction(
            db,
            {
                "fund_code": code,
                "trade_date": START,
                "trade_type": "opening",
                "amount": Decimal("10000"),
                "nav": Decimal("1"),
                "share": Decimal("10000"),
            },
        )
        for offset in range(DAYS):
            db.add(
                FundNav(
                    fund_code=code,
                    nav_date=START + timedelta(days=offset),
                    unit_nav=Decimal("1") + Decimal(offset) / 1000,
                )
            )
    for index in range(stock_count):
        code = f"6001{index:02d}"
        portfolio_service.create_transaction(
            db,
            {
                "fund_code": code,
                "asset_type": "stock",
                "trade_date": START,
                "trade_type": "opening",
                "amount": Decimal("10000"),
                "nav": Decimal("10"),
                "share": Decimal("1000"),
            },
        )
        for offset in range(DAYS):
            db.add(
                AssetPriceDaily(
                    asset_code=code,
                    price_date=START + timedelta(days=offset),
                    close=Decimal("10") + Decimal(offset) / 100,
                    raw_close=Decimal("10") + Decimal(offset) / 100,
                )
            )
    account_service.create_cash_event(
        db,
        {"event_date": START, "event_type": "opening_balance", "amount": Decimal("50000")},
    )
    db.commit()


def test_portfolio_overview_stays_batched(db_session, query_counter):
    _seed(db_session)
    query_counter["count"] = 0

    overview = portfolio_service.portfolio_overview(db_session)

    assert len(overview["positions"]) == 6
    assert query_counter["count"] <= 15


def test_drawdown_and_diagnosis_reuse_request_cache(db_session, query_counter):
    _seed(db_session)
    portfolio_service.portfolio_overview(db_session)  # 预热缓存

    query_counter["count"] = 0
    portfolio_service.portfolio_diagnosis(db_session)

    assert query_counter["count"] == 0  # 同一请求内复用总览与回撤，不再查询


def test_account_summary_and_performance_stay_batched(db_session, query_counter):
    _seed(db_session)

    query_counter["count"] = 0
    account_service.account_summary(db_session, include_returns=False)
    assert query_counter["count"] <= 20

    query_counter["count"] = 0
    account_service.account_summary(db_session)
    assert query_counter["count"] <= 30

    query_counter["count"] = 0
    performance = account_service.account_performance(db_session)
    assert performance["coverage"]["points"] > 0
    assert query_counter["count"] <= 15


def test_cash_balance_uses_aggregate_queries(db_session, query_counter):
    _seed(db_session)

    query_counter["count"] = 0
    balance = account_service.cash_balance(db_session)

    assert query_counter["count"] <= 3
    assert balance == Decimal("50000.0000")  # 期初现金；期初持仓不动现金


def test_cache_invalidates_after_writes(db_session):
    _seed(db_session)
    first = portfolio_service.portfolio_overview(db_session)
    before = first["known_value"]

    portfolio_service.create_transaction(
        db_session,
        {
            "fund_code": "000100",
            "trade_date": START + timedelta(days=1),
            "trade_type": "buy",
            "amount": Decimal("5000"),
            "nav": Decimal("1"),
            "share": Decimal("5000"),
        },
    )

    after = portfolio_service.portfolio_overview(db_session)["known_value"]
    assert after > before  # 写入后缓存失效，不会读到旧总览
