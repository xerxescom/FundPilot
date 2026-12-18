"""回填脚本的规划逻辑（纯函数）：只补空值、截图行按原始价复制、上游缺口如实列出。"""

from datetime import date
from decimal import Decimal
from types import SimpleNamespace

from scripts.backfill_raw_prices import _plan_updates


def _row(row_id: int, day: date, close: str | None, raw_close: str | None, source: str = "akshare"):
    return SimpleNamespace(
        id=row_id,
        price_date=day,
        close=Decimal(close) if close is not None else None,
        raw_close=Decimal(raw_close) if raw_close is not None else None,
        source=source,
    )


def test_plan_fills_only_missing_rows():
    rows = [
        _row(1, date(2026, 1, 1), "10", None),
        _row(2, date(2026, 1, 2), "10", "9.5"),  # 已有 raw：不动
    ]
    fetched = {date(2026, 1, 1): Decimal("9.8"), date(2026, 1, 2): Decimal("9.5")}

    updates, copies, missing, differ = _plan_updates(rows, fetched)

    assert updates == [(1, Decimal("9.8"))]
    assert copies == 0 and missing == []
    assert differ == 1  # 10 != 9.8，提示口径差异


def test_plan_reports_upstream_gaps_for_akshare_rows():
    rows = [_row(1, date(2026, 1, 1), "10", None)]

    updates, copies, missing, _ = _plan_updates(rows, {})

    assert updates == [] and copies == 0
    assert missing == [date(2026, 1, 1)]  # akshare 行缺上游：不猜


def test_plan_copies_screenshot_rows_without_upstream():
    rows = [_row(1, date(2026, 1, 1), "9.9", None, source="citic_screenshot")]

    updates, copies, missing, _ = _plan_updates(rows, {})

    assert updates == [(1, Decimal("9.9"))]  # 券商快照本身即不复权价
    assert copies == 1 and missing == []


def test_plan_handles_empty_input():
    assert _plan_updates([], {}) == ([], 0, [], 0)
