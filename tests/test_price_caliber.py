"""价格口径：估值用不复权价、缺失回退前复权并标注；除息日不再产生假收益。"""

from datetime import date, datetime
from decimal import Decimal
from types import SimpleNamespace

import pandas as pd

from app.db.models import AssetPriceDaily
from app.services import account_service, asset_service, daily_batch_steps, portfolio_service

CODE = "600519"


def _price(db, day: date, close: str | None, raw_close: str | None) -> None:
    db.add(
        AssetPriceDaily(
            asset_code=CODE,
            price_date=day,
            close=Decimal(close) if close is not None else None,
            raw_close=Decimal(raw_close) if raw_close is not None else None,
            daily_return=Decimal("0.005") if close is not None else None,
            source="test",
        )
    )


def _buy_stock(db, shares: str = "100", price: str = "10", day: date = date(2026, 1, 1)) -> None:
    amount = Decimal(shares) * Decimal(price)
    account_service.create_cash_event(
        db,
        {"event_date": day, "event_type": "opening_balance", "amount": amount + Decimal("9000")},
    )
    portfolio_service.create_transaction(
        db,
        {
            "fund_code": CODE,
            "asset_type": "stock",
            "trade_date": day,
            "trade_type": "buy",
            "amount": amount,
            "nav": Decimal(price),
            "share": Decimal(shares),
        },
    )


def test_valuation_prefers_raw_and_flags_fallback(db_session):
    _buy_stock(db_session)
    _price(db_session, date(2026, 1, 1), close="10", raw_close="10")
    _price(db_session, date(2026, 1, 2), close="10", raw_close="9.8")
    db_session.commit()

    overview = portfolio_service.portfolio_overview(db_session)
    position = overview["positions"][0]

    assert position["latest_price"] == Decimal("9.8")  # 估值取不复权价
    assert position["price_caliber"] == "raw"
    assert position["price_note"] is None
    assert overview["price_caliber_note"] is None


def test_missing_raw_falls_back_with_note(db_session):
    _buy_stock(db_session)
    _price(db_session, date(2026, 1, 1), close="10", raw_close=None)
    db_session.commit()

    overview = portfolio_service.portfolio_overview(db_session)
    position = overview["positions"][0]

    assert position["latest_price"] == Decimal("10")  # 回退前复权价
    assert position["price_caliber"] == "adjusted_fallback"
    assert "不复权" in position["price_note"]
    assert overview["price_caliber_note"] is not None
    assert CODE in overview["price_caliber_note"]


def test_drawdown_uses_raw_series_and_reports_caliber(db_session):
    _buy_stock(db_session)
    for offset, raw in enumerate(["10", "10", "9.5", "9.5"]):
        _price(db_session, date(2026, 1, 1 + offset), close="10", raw_close=raw)
    db_session.commit()

    detail = portfolio_service.portfolio_drawdown_detail(db_session)

    assert detail["drawdown_1m"] == Decimal("-0.050000")  # 1000 → 950
    assert detail["basis"]["price_caliber"] == "raw"
    assert detail["basis"]["adjusted_fallback_asset_codes"] == []


def test_drawdown_falls_back_when_raw_missing(db_session):
    _buy_stock(db_session)
    for offset in range(4):
        _price(db_session, date(2026, 1, 1 + offset), close="10", raw_close=None)
    db_session.commit()

    detail = portfolio_service.portfolio_drawdown_detail(db_session)

    assert detail["drawdown_1m"] == Decimal("0.000000")  # 前复权序列持平
    assert detail["basis"]["price_caliber"] == "raw_with_adjusted_fallback"
    assert detail["basis"]["adjusted_fallback_asset_codes"] == [CODE]


def test_ex_dividend_with_recorded_cash_keeps_curve_flat(db_session):
    """除息日：不复权价下跌 + 已记录现金分红 → 总资产不出现假跌，TWR ≈ 0。"""
    _buy_stock(db_session)
    for offset, raw in enumerate(["10", "10", "9.5", "9.5"]):
        _price(db_session, date(2026, 1, 1 + offset), close="10", raw_close=raw)
    # 每份 0.5 元现金分红，100 份 = 50 元，除息日入账
    account_service.create_cash_event(
        db_session,
        {
            "event_date": date(2026, 1, 3),
            "event_type": "dividend",
            "amount": Decimal("50"),
            "asset_type": "stock",
            "asset_code": CODE,
        },
    )

    result = account_service.account_performance(db_session, end=date(2026, 1, 4))
    points = {point["point_date"]: point for point in result["points"]}

    assert points[date(2026, 1, 2)]["total_assets"] == Decimal("10000.0000")
    assert points[date(2026, 1, 3)]["total_assets"] == Decimal("10000.0000")  # 950 市值 + 9050 现金
    assert result["returns"]["twr"] == Decimal("0")
    assert result["coverage"]["adjusted_fallback_assets"] == []


def test_ex_dividend_with_qfq_shows_fake_gain(db_session):
    """对照：缺少不复权价时回退前复权，同期会出现 +0.5% 的假收益并给出提示。"""
    _buy_stock(db_session)
    for offset in range(4):
        _price(db_session, date(2026, 1, 1 + offset), close="10", raw_close=None)
    account_service.create_cash_event(
        db_session,
        {
            "event_date": date(2026, 1, 3),
            "event_type": "dividend",
            "amount": Decimal("50"),
            "asset_type": "stock",
            "asset_code": CODE,
        },
    )

    result = account_service.account_performance(db_session, end=date(2026, 1, 4))

    assert result["coverage"]["adjusted_fallback_assets"] == [CODE]
    assert result["returns"]["twr"] == Decimal("0.005")
    assert any("回退为前复权价" in note for note in result["notes"])
    assert any("回退为前复权价" in note for note in result["returns"]["notes"])


def test_quality_step_fails_when_raw_missing(db_session):
    _price(db_session, date(2026, 1, 1), close="10", raw_close=None)
    db_session.commit()

    outcome = daily_batch_steps._execute_quality_listed(
        db_session, SimpleNamespace(asset_code=CODE), SimpleNamespace(), datetime(2026, 1, 2)
    )

    assert outcome.status == "failed"
    assert outcome.error_class == "data_quality"
    assert "不复权" in outcome.error_message
    assert outcome.result_json["raw_close"] is None


def test_quality_step_reports_both_calibers(db_session):
    _price(db_session, date(2026, 1, 1), close="10", raw_close="9.8")
    db_session.commit()

    outcome = daily_batch_steps._execute_quality_listed(
        db_session, SimpleNamespace(asset_code=CODE), SimpleNamespace(), datetime(2026, 1, 2)
    )

    assert outcome.status == "success"
    assert outcome.result_json["raw_close"] == "9.800000"
    assert outcome.result_json["close"] == "10.000000"


def test_upsert_prices_writes_both_and_preserves_raw_on_missing(db_session):
    frame = pd.DataFrame(
        [
            {
                "asset_code": CODE,
                "price_date": date(2026, 1, 1),
                "close": 10.0,
                "raw_close": 9.8,
                "daily_return": 0.01,
                "source": "test",
            }
        ]
    )
    asset_service._upsert_prices(db_session, frame)
    db_session.commit()
    stored = db_session.query(AssetPriceDaily).one()
    assert stored.close == Decimal("10.000000")
    assert stored.raw_close == Decimal("9.800000")

    # 上游缺失不复权价时，不能把已有 raw_close 覆写为 NULL
    frame_missing = frame.assign(raw_close=None, close=10.2)
    asset_service._upsert_prices(db_session, frame_missing)
    db_session.commit()
    db_session.refresh(stored)
    assert stored.close == Decimal("10.200000")
    assert stored.raw_close == Decimal("9.800000")
