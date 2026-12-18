"""Backfill 不复权收盘价（asset_price_daily.raw_close）供估值口径使用。

估值与券商成本需要不复权价（raw_close），而历史上只抓了前复权价（close）。
本脚本为缺失 raw_close 的行情行补齐不复权价：

- 只补 ``raw_close IS NULL`` 的行，已有值不动；
- ``source="citic_screenshot"`` 的行如果上游取不到，按"券商快照本身即不复权价"把 close 复制过去
  （仅限截图来源，绝不用于 akshare 行）；
- 其余上游缺口按日期列出，退出码 1。

默认 dry-run 只预览不写入：
    python scripts/backfill_raw_prices.py
确认预览并备份数据库后再写入：
    docker exec fundpilot_postgres pg_dump -U postgres -Fc fund_watcher > backups/fund_watcher.dump
    python scripts/backfill_raw_prices.py --apply --yes
"""

from __future__ import annotations

import argparse
import sys
import time
from dataclasses import dataclass, field
from datetime import date
from decimal import Decimal

from sqlalchemy import bindparam, func, select, update
from sqlalchemy.engine import make_url

from app.core.config import get_settings
from app.data_source.akshare_client import AkshareFundDataSource
from app.db.models import AssetInfo, AssetPriceDaily
from app.db.session import SessionLocal

SCREENSHOT_SOURCE = "citic_screenshot"


@dataclass
class AssetPlan:
    asset_code: str
    asset_type: str
    total_rows: int
    fill_rows: int
    screenshot_copy_rows: int
    missing_dates: list[date] = field(default_factory=list)
    differ_rows: int = 0
    latest_date: date | None = None
    error: str | None = None


def _masked_database_url() -> str:
    try:
        return make_url(get_settings().database_url).render_as_string(hide_password=True)
    except Exception:  # noqa: BLE001 - 仅用于展示
        return "<无法解析 DATABASE_URL>"


def _parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="补齐 asset_price_daily.raw_close（不复权价）")
    parser.add_argument("--apply", action="store_true", help="真正写入（默认只预览）")
    parser.add_argument("--yes", action="store_true", help="确认已备份数据库")
    parser.add_argument("--asset-code", default=None, help="只处理指定资产代码")
    parser.add_argument("--sleep", type=float, default=0.5, help="每次上游请求之间的间隔秒数")
    return parser.parse_args()


def _collect_targets(db, asset_code: str | None) -> list[tuple[str, str, int]]:
    """返回 [(asset_code, asset_type, 待补行数)]，只包含存在 raw_close 为空行的资产。"""
    stmt = (
        select(AssetPriceDaily.asset_code, func.count())
        .where(AssetPriceDaily.raw_close.is_(None))
        .group_by(AssetPriceDaily.asset_code)
        .order_by(AssetPriceDaily.asset_code)
    )
    if asset_code:
        stmt = stmt.where(AssetPriceDaily.asset_code == asset_code)
    rows = db.execute(stmt).all()
    info = {item.asset_code: item.asset_type for item in db.scalars(select(AssetInfo))}
    targets = []
    for code, count in rows:
        targets.append((code, info.get(code, "stock"), int(count or 0)))
    return targets


def _plan_updates(rows: list[AssetPriceDaily], fetched: dict[date, Decimal]) -> tuple[
    list[tuple[int, Decimal]], int, list[date], int
]:
    """纯函数：按行规划回填。

    返回 (待写入的 (row_id, raw_close), 截图复制行数, 上游缺失日期, raw≠close 行数)。
    只处理 raw_close 为空的行；已有值不动。
    """
    updates: list[tuple[int, Decimal]] = []
    screenshot_copies = 0
    missing: list[date] = []
    differ = 0
    for row in rows:
        if row.raw_close is not None:
            continue
        value = fetched.get(row.price_date)
        if value is None:
            if row.source == SCREENSHOT_SOURCE and row.close is not None:
                value = Decimal(row.close)
                screenshot_copies += 1
            else:
                missing.append(row.price_date)
                continue
        if row.close is not None and Decimal(row.close) != Decimal(value):
            differ += 1
        updates.append((row.id, Decimal(value)))
    return updates, screenshot_copies, sorted(missing), differ


def _fetch_raw(datasource: AkshareFundDataSource, code: str, asset_type: str) -> dict[date, Decimal]:
    frame = datasource.get_asset_raw_close_history(code, asset_type)
    return {
        row["price_date"]: Decimal(str(row["raw_close"]))
        for _, row in frame.iterrows()
        if row.get("raw_close") is not None
    }


def _print_preview(plans: list[AssetPlan]) -> None:
    print(f"{'资产':<12}{'类型':<7}{'总行数':>7}{'待回填':>7}{'截图复制':>9}{'上游缺失':>9}{'raw≠close':>10}  最新日期")
    print("-" * 86)
    for plan in plans:
        latest = plan.latest_date.isoformat() if plan.latest_date else "-"
        print(
            f"{plan.asset_code:<12}{plan.asset_type:<7}{plan.total_rows:>7}{plan.fill_rows:>7}"
            f"{plan.screenshot_copy_rows:>9}{len(plan.missing_dates):>9}{plan.differ_rows:>10}  {latest}"
        )
        if plan.error:
            print(f"    ↳ 取数失败：{plan.error}")


def main() -> int:
    args = _parse_args()
    if args.apply and not args.yes:
        print("--apply 需要与 --yes 同用（确认已备份数据库）。")
        return 2

    print(f"数据库：{_masked_database_url()}")
    datasource = AkshareFundDataSource()
    with SessionLocal() as db:
        targets = _collect_targets(db, args.asset_code)
        if not targets:
            print("没有需要回填的资产（raw_close 全部已有值）。")
            return 0

        plans: list[AssetPlan] = []
        all_updates: list[tuple[int, Decimal]] = []
        failed = False
        for index, (code, asset_type, pending) in enumerate(targets):
            rows = list(
                db.scalars(
                    select(AssetPriceDaily)
                    .where(AssetPriceDaily.asset_code == code, AssetPriceDaily.raw_close.is_(None))
                    .order_by(AssetPriceDaily.price_date.asc())
                )
            )
            plan = AssetPlan(
                asset_code=code,
                asset_type=asset_type,
                total_rows=len(rows),
                fill_rows=0,
                screenshot_copy_rows=0,
                latest_date=rows[-1].price_date if rows else None,
            )
            try:
                fetched = _fetch_raw(datasource, code, asset_type)
            except ValueError as exc:
                plan.error = str(exc)
                failed = True
                plans.append(plan)
                continue
            updates, copies, missing, differ = _plan_updates(rows, fetched)
            plan.fill_rows = len(updates)
            plan.screenshot_copy_rows = copies
            plan.missing_dates = missing
            plan.differ_rows = differ
            all_updates.extend(updates)
            plans.append(plan)
            if index + 1 < len(targets):
                time.sleep(max(args.sleep, 0))

        _print_preview(plans)
        print("-" * 86)
        print(f"合计待回填 {len(all_updates)} 行；raw≠close 的行数可作为口径差异的参考（真实分红/拆分股上应大于 0）。")

        if not args.apply:
            print("预览模式：未写入任何数据。确认后加 --apply --yes。")
            return 1 if failed else 0

        for chunk_start in range(0, len(all_updates), 1000):
            chunk = all_updates[chunk_start:chunk_start + 1000]
            db.execute(
                update(AssetPriceDaily)
                .where(AssetPriceDaily.id == bindparam("row_id"))
                .values(raw_close=bindparam("raw_close")),
                [{"row_id": row_id, "raw_close": value} for row_id, value in chunk],
            )
        db.commit()
        print(f"已写入 {len(all_updates)} 行 raw_close。")
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
