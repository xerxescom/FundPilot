from __future__ import annotations

import ast
from collections import Counter, defaultdict
from datetime import date, datetime

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.db.models import (
    AIReport,
    FundIndicator,
    FundNav,
    FundScore,
    TaskBatch,
    TaskBatchItem,
    TaskRunLog,
    Watchlist,
)

STALE_NAV_DAYS = 7
NAV_GAP_DAYS = 10
SYNC_LOG_SCAN_LIMIT = 100  # 一次读取的最近任务日志条数（替代原先每只基金各读 20 条）
SYNC_STATUS_LABELS = {
    "success": "成功",
    "failed": "失败",
    "pending": "暂未发布",
    "interrupted": "中断",
}


def _needs_fund_report(
    latest_score_date: date | None,
    latest_score_created_at: datetime | None,
    latest_report_created_at: datetime | None,
) -> bool:
    if not latest_score_date:
        return False
    if not latest_report_created_at:
        return True
    if latest_score_created_at and latest_report_created_at >= latest_score_created_at:
        return False
    return latest_report_created_at.date() < latest_score_date


def _log_result_payload(log: TaskRunLog) -> object | None:
    """Prefer the structured result; fall back to legacy parseable message text."""
    if log.result_json is not None:
        return log.result_json
    if not log.message:
        return None
    text = log.message.lstrip()
    if not text.startswith(("{", "[")):
        return None
    try:
        return ast.literal_eval(text)
    except (SyntaxError, ValueError):
        return None


# ---------------------------------------------------------------- 批量数据源


def _nav_date_map(db: Session, codes: list[str]) -> dict[str, list[date]]:
    rows = db.execute(
        select(FundNav.fund_code, FundNav.nav_date)
        .where(FundNav.fund_code.in_(codes))
        .order_by(FundNav.fund_code.asc(), FundNav.nav_date.asc())
    ).all()
    dates: dict[str, list[date]] = defaultdict(list)
    for code, day in rows:
        dates[code].append(day)
    return dates


def _missing_return_map(db: Session, codes: list[str]) -> dict[str, int]:
    rows = db.execute(
        select(FundNav.fund_code, func.count())
        .where(FundNav.fund_code.in_(codes), FundNav.daily_return.is_(None))
        .group_by(FundNav.fund_code)
    ).all()
    return {code: int(count or 0) for code, count in rows}


def _latest_indicator_map(db: Session, codes: list[str]) -> dict[str, date]:
    rows = db.execute(
        select(FundIndicator.fund_code, func.max(FundIndicator.calc_date))
        .where(FundIndicator.fund_code.in_(codes))
        .group_by(FundIndicator.fund_code)
    ).all()
    return {code: day for code, day in rows if day is not None}


def _latest_score_map(db: Session, codes: list[str]) -> dict[str, tuple[date | None, datetime | None]]:
    ranked = (
        select(
            FundScore.fund_code.label("fund_code"),
            FundScore.score_date.label("score_date"),
            FundScore.created_at.label("created_at"),
            func.row_number()
            .over(
                partition_by=FundScore.fund_code,
                order_by=(FundScore.score_date.desc(), FundScore.created_at.desc()),
            )
            .label("rank"),
        )
        .where(FundScore.fund_code.in_(codes))
        .subquery()
    )
    rows = db.execute(
        select(ranked.c.fund_code, ranked.c.score_date, ranked.c.created_at).where(ranked.c.rank == 1)
    ).all()
    return {code: (score_date, created_at) for code, score_date, created_at in rows}


def _latest_report_map(db: Session, codes: list[str]) -> dict[str, datetime]:
    rows = db.execute(
        select(AIReport.target_code, func.max(AIReport.created_at))
        .where(AIReport.report_type == "fund", AIReport.target_code.in_(codes))
        .group_by(AIReport.target_code)
    ).all()
    return {code: created_at for code, created_at in rows if created_at is not None}


def _latest_batch_sync_map(
    db: Session, codes: list[str]
) -> dict[str, tuple[str | None, str | None, date | None]]:
    """每只基金最新一条批次同步项：pending（暂未发布）与 interrupted 只有批次知道。"""
    ranked = (
        select(
            TaskBatchItem.id.label("item_id"),
            TaskBatchItem.asset_code.label("asset_code"),
            func.row_number()
            .over(
                partition_by=TaskBatchItem.asset_code,
                order_by=(TaskBatch.created_at.desc(), TaskBatchItem.id.desc()),
            )
            .label("rank"),
        )
        .join(TaskBatch, TaskBatch.id == TaskBatchItem.batch_id)
        .where(
            TaskBatchItem.step == "sync_nav",
            TaskBatchItem.asset_type == "fund",
            TaskBatchItem.asset_code.in_(codes),
        )
        .subquery()
    )
    rows = db.execute(
        select(TaskBatchItem, TaskBatch)
        .join(ranked, TaskBatchItem.id == ranked.c.item_id)
        .join(TaskBatch, TaskBatch.id == TaskBatchItem.batch_id)
        .where(ranked.c.rank == 1)
    ).all()
    result: dict[str, tuple[str | None, str | None, date | None]] = {}
    for item, batch in rows:
        sync_date = item.finished_at.date() if item.finished_at else batch.trade_date
        if item.status == "success":
            result[item.asset_code] = ("success", None, sync_date)
        elif item.status == "failed":
            result[item.asset_code] = ("failed", item.error_message, sync_date)
        elif item.status == "pending":
            result[item.asset_code] = ("pending", None, sync_date)
        elif item.status == "interrupted":
            result[item.asset_code] = ("interrupted", item.error_message, sync_date)
        # queued/running/skipped：不写入，回落到任务日志
    return result


def _latest_log_sync_map(db: Session) -> dict[str, tuple[str | None, str | None, date | None]]:
    """从最近的任务日志构建 基金 → 同步状态 映射（新到旧扫描，每只基金取第一条命中）。"""
    logs = db.scalars(
        select(TaskRunLog)
        .where(
            TaskRunLog.task_name.in_(
                ["update_fund_nav", "manual_sync_watchlist_nav", "queued_sync_watchlist_nav"]
            )
        )
        .order_by(TaskRunLog.created_at.desc())
        .limit(SYNC_LOG_SCAN_LIMIT)
    ).all()
    result: dict[str, tuple[str | None, str | None, date | None]] = {}
    for log in logs:
        data = _log_result_payload(log)
        if not isinstance(data, dict):
            continue
        for fund_code, value in data.items():
            if not isinstance(fund_code, str) or fund_code in result:
                continue
            if isinstance(value, dict):
                status = value.get("status")
                if status == "failed":
                    quality = value.get("quality")
                    issues = quality.get("issues", []) if isinstance(quality, dict) else []
                    reason = "；".join(str(issue) for issue in issues) if issues else None
                    result[fund_code] = ("failed", reason, log.created_at.date())
                else:
                    result[fund_code] = ("success", None, log.created_at.date())
            elif isinstance(value, str) and value.startswith("failed:"):
                result[fund_code] = ("failed", value.removeprefix("failed:").strip(), log.created_at.date())
            else:
                result[fund_code] = ("success", None, log.created_at.date())
    return result


# ---------------------------------------------------------------- 明细与总览


def _health_row(
    fund_code: str,
    dates: list[date],
    missing_return_count: int,
    latest_indicator_date: date | None,
    latest_score: tuple[date | None, datetime | None],
    latest_report_created_at: datetime | None,
    sync_status: tuple[str | None, str | None, date | None],
    today: date,
) -> dict:
    latest_nav_date = dates[-1] if dates else None
    duplicate_date_count = sum(1 for _, count in Counter(dates).items() if count > 1)
    gap_count = sum(1 for left, right in zip(dates, dates[1:]) if (right - left).days > NAV_GAP_DAYS)
    latest_score_date, latest_score_created_at = latest_score
    latest_report_date = latest_report_created_at.date() if latest_report_created_at else None
    latest_sync_status, latest_failure_reason, latest_sync_date = sync_status
    is_stale = latest_nav_date is None or (today - latest_nav_date).days > STALE_NAV_DAYS
    stale_days = (today - latest_nav_date).days if latest_nav_date else None
    needs_indicator = bool(latest_nav_date and (latest_indicator_date is None or latest_indicator_date < latest_nav_date))
    needs_score = bool(
        latest_indicator_date and (latest_score_date is None or latest_score_date < latest_indicator_date)
    )
    needs_report = _needs_fund_report(latest_score_date, latest_score_created_at, latest_report_created_at)
    status = "正常"
    issues = []
    if not dates:
        status = "缺少净值"
        issues.append("尚未同步净值")
    if is_stale:
        status = "需关注"
        issues.append("最新净值日期过时")
    if gap_count:
        status = "需关注"
        issues.append(f"存在 {gap_count} 处净值日期断档")
    if duplicate_date_count:
        status = "需关注"
        issues.append(f"存在 {duplicate_date_count} 个重复净值日期")
    if missing_return_count:
        status = "需关注"
        issues.append(f"存在 {missing_return_count} 条缺失日涨跌幅")
    if latest_sync_status == "pending":
        issues.append("最新净值暂未发布（不算失败，稍后补跑）")
    elif latest_sync_status == "failed":
        status = "需关注"
        issues.append(f"最近一次净值同步失败：{latest_failure_reason or '原因未知'}")
    elif latest_sync_status == "interrupted":
        status = "需关注"
        issues.append("最近一次同步被中断，可单独重试")
    if needs_indicator:
        issues.append("指标需要重新计算")
    if needs_score:
        issues.append("评分需要重新生成")
    if needs_report:
        issues.append("基金解释报告待生成")

    return {
        "fund_code": fund_code,
        "latest_nav_date": latest_nav_date,
        "nav_count": len(dates),
        "gap_count": gap_count,
        "duplicate_date_count": duplicate_date_count,
        "missing_daily_return_count": missing_return_count,
        "latest_indicator_date": latest_indicator_date,
        "latest_score_date": latest_score_date,
        "latest_report_date": latest_report_date,
        "latest_sync_status": latest_sync_status,
        "latest_failure_reason": latest_failure_reason,
        "latest_sync_date": latest_sync_date,
        "stale_days": stale_days,
        "needs_indicator": needs_indicator,
        "needs_score": needs_score,
        "needs_report": needs_report,
        "is_stale": is_stale,
        "status": status,
        "issues": issues,
    }


def _health_rows(db: Session, codes: list[str], today: date) -> dict[str, dict]:
    normalized = list(dict.fromkeys(code.zfill(6) for code in codes))
    if not normalized:
        return {}
    nav_dates = _nav_date_map(db, normalized)
    missing_returns = _missing_return_map(db, normalized)
    indicators = _latest_indicator_map(db, normalized)
    scores = _latest_score_map(db, normalized)
    reports = _latest_report_map(db, normalized)
    batch_sync = _latest_batch_sync_map(db, normalized)
    log_sync = _latest_log_sync_map(db)
    rows: dict[str, dict] = {}
    for code in normalized:
        rows[code] = _health_row(
            code,
            nav_dates.get(code, []),
            missing_returns.get(code, 0),
            indicators.get(code),
            scores.get(code, (None, None)),
            reports.get(code),
            batch_sync.get(code) or log_sync.get(code) or (None, None, None),
            today,
        )
    return rows


def fund_data_health(db: Session, fund_code: str, today: date | None = None) -> dict:
    fund_code = fund_code.zfill(6)
    today = today or date.today()
    return _health_rows(db, [fund_code], today)[fund_code]


def data_health_overview(db: Session, today: date | None = None) -> dict:
    today = today or date.today()
    items = list(
        db.scalars(select(Watchlist).where(Watchlist.is_active.is_(True)).order_by(Watchlist.fund_code))
    )
    rows = _health_rows(db, [item.fund_code for item in items], today)
    funds = [rows[item.fund_code.zfill(6)] for item in items]
    status_counts = Counter(item["status"] for item in funds)
    latest_dates = [item["latest_nav_date"] for item in funds if item["latest_nav_date"]]
    latest_available_trade_date = max(latest_dates) if latest_dates else None
    return {
        "watchlist_count": len(items),
        "latest_nav_date": max(latest_dates) if latest_dates else None,
        "latest_available_trade_date": latest_available_trade_date,
        "stale_fund_count": sum(1 for item in funds if item["is_stale"]),
        "failed_fund_count": sum(1 for item in funds if item["nav_count"] == 0),
        "pending_indicator_count": sum(1 for item in funds if item["needs_indicator"]),
        "pending_score_count": sum(1 for item in funds if item["needs_score"]),
        "pending_report_count": sum(1 for item in funds if item["needs_report"]),
        "missing_daily_return_count": sum(item["missing_daily_return_count"] for item in funds),
        "gap_count": sum(item["gap_count"] for item in funds),
        "duplicate_date_count": sum(item["duplicate_date_count"] for item in funds),
        "status_counts": dict(status_counts),
        "funds": funds,
    }
