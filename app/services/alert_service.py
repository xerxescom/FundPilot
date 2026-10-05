"""风险预警：按当前快照评估条件、维护生命周期（恢复即过期、再触发即恢复未读）。

生成过程只读「每只基金的最新一条」快照，不再扫描全历史；整轮评估一次提交。
"""

from datetime import datetime
from decimal import Decimal

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.thresholds import get_thresholds
from app.db.models import AlertEvent, FundIndicator, FundNav, FundScore
from app.db.models.fund import FundInfo
from app.services import portfolio_service
from app.services.latest_rows import latest_per_code

ALERT_TYPES = ("daily_drop", "drawdown", "score_drop", "position_weight", "portfolio_drawdown")
ALERT_STATUSES = {"unread", "read", "handled", "ignored", "expired"}
UNREAD_ALERT_LIMIT = 100
UNREAD_ALERT_MAX = 500
# 用户主动处理过的状态不自动改写（尊重决定）；未处理的才随条件恢复而过期
_USER_SETTLED = {"handled", "ignored"}


def _build_name_map(db: Session, codes: list[str]) -> dict[str, str]:
    """Return {fund_code: fund_name} for the given codes, falling back to the code itself."""
    if not codes:
        return {}
    infos = db.scalars(select(FundInfo).where(FundInfo.fund_code.in_(codes))).all()
    return {info.fund_code: info.fund_name for info in infos}


def _fund_label(code: str, name_map: dict[str, str]) -> str:
    """Return 'Name(code)' if name is available, else just 'code'."""
    name = name_map.get(code)
    return f"{name}({code})" if name else code


def _alert_to_dict(alert: AlertEvent, name_map: dict[str, str]) -> dict:
    return {
        "id": alert.id,
        "alert_type": alert.alert_type,
        "fund_code": alert.fund_code,
        "fund_name": name_map.get(alert.fund_code) if alert.fund_code else None,
        "alert_level": alert.alert_level,
        "title": alert.title,
        "content": alert.content,
        "status": alert.status,
        "is_read": alert.is_read,
        "created_at": alert.created_at,
        "resolved_at": getattr(alert, "resolved_at", None),
        "evidence": getattr(alert, "evidence_json", None),
    }


def upsert_alert(
    db: Session,
    alert_type: str,
    fund_code: str | None,
    level: str,
    title: str,
    content: str,
    *,
    evidence: dict | None = None,
) -> AlertEvent:
    """单条 upsert（**不提交**，由调用方统一提交），供相关性预警等场景复用。

    已 expired 的告警在条件再次触发时回置 unread；用户已处理（handled/ignored）的不改写。
    """
    existing = db.scalar(
        select(AlertEvent).where(
            AlertEvent.alert_type == alert_type,
            AlertEvent.fund_code == fund_code,
            AlertEvent.title == title,
        )
    )
    if existing:
        existing.content = content
        existing.alert_level = level
        if existing.status == "expired":
            existing.status = "unread"
            existing.is_read = False
            existing.resolved_at = None
        elif not existing.status:
            existing.status = "unread"
        if evidence is not None:
            existing.evidence_json = evidence
        return existing
    alert = AlertEvent(
        alert_type=alert_type,
        fund_code=fund_code,
        alert_level=level,
        title=title,
        content=content,
        status="unread",
        evidence_json=evidence,
    )
    db.add(alert)
    return alert


def _latest_score_pairs(db: Session) -> dict[str, list]:
    """每只基金最近两条评分（一条窗口查询），用于评分下降判断。"""
    ranked = (
        select(
            FundScore.fund_code.label("fund_code"),
            FundScore.total_score.label("total_score"),
            FundScore.score_date.label("score_date"),
            func.row_number()
            .over(
                partition_by=FundScore.fund_code,
                order_by=(FundScore.score_date.desc(), FundScore.id.desc()),
            )
            .label("rank"),
        )
        .subquery()
    )
    rows = db.execute(
        select(ranked.c.fund_code, ranked.c.total_score, ranked.c.score_date, ranked.c.rank)
        .where(ranked.c.rank <= 2)
        .order_by(ranked.c.fund_code.asc(), ranked.c.rank.asc())
    ).all()
    pairs: dict[str, list] = {}
    for fund_code, total_score, score_date, _rank in rows:
        pairs.setdefault(fund_code, []).append((total_score, score_date))
    return pairs


def _evaluate_conditions(db: Session) -> tuple[list[dict], set[tuple[str, str | None]]]:
    """按当前快照评估全部条件；返回 (候选告警, 本轮真正评估到的 (类型, 基金) 集合)。

    只有进入 evaluated 的组合才参与「恢复即过期」，数据缺失的基金不会被误判为已恢复。
    """
    thresholds = get_thresholds()
    candidates: list[dict] = []
    evaluated: set[tuple[str, str | None]] = set()

    latest_navs = latest_per_code(
        db, FundNav, FundNav.fund_code, None, order_by=(FundNav.nav_date.desc(), FundNav.id.desc())
    )
    latest_indicators = latest_per_code(
        db,
        FundIndicator,
        FundIndicator.fund_code,
        None,
        order_by=(FundIndicator.calc_date.desc(), FundIndicator.id.desc()),
    )
    score_pairs = _latest_score_pairs(db)

    codes = set(latest_navs) | set(latest_indicators) | set(score_pairs)
    overview = portfolio_service.portfolio_overview(db)
    codes |= {summary["position"].fund_code for summary in overview["positions"]}
    name_map = _build_name_map(db, sorted(codes))

    drop_threshold = Decimal(str(thresholds.daily_drop_alert))
    for code, nav in latest_navs.items():
        evaluated.add(("daily_drop", code))
        if nav.daily_return is not None and Decimal(nav.daily_return) <= drop_threshold:
            label = _fund_label(code, name_map)
            candidates.append(
                {
                    "alert_type": "daily_drop",
                    "fund_code": code,
                    "level": "high",
                    "title": f"{label} 单日跌幅超过 {abs(thresholds.daily_drop_alert):.0%}",
                    "content": f"{nav.nav_date} 日涨跌幅为 {nav.daily_return}",
                    "evidence": {"nav_date": str(nav.nav_date), "route": f"/funds/{code}"},
                }
            )

    for code, indicator in latest_indicators.items():
        evaluated.add(("drawdown", code))
        if (
            indicator.max_drawdown_1y is not None
            and Decimal(indicator.max_drawdown_1y) <= Decimal(str(thresholds.portfolio_drawdown_alert))
        ):
            label = _fund_label(code, name_map)
            candidates.append(
                {
                    "alert_type": "drawdown",
                    "fund_code": code,
                    "level": "medium",
                    "title": f"{label} 回撤超过阈值",
                    "content": f"近 1 年最大回撤为 {indicator.max_drawdown_1y}",
                    "evidence": {"calc_date": str(indicator.calc_date), "route": f"/funds/{code}"},
                }
            )

    score_drop_threshold = Decimal(str(thresholds.score_drop_alert))
    for code, pairs in score_pairs.items():
        if len(pairs) < 2:
            continue  # 只有一条评分时无法判断下降，不参与过期判定
        evaluated.add(("score_drop", code))
        (latest_score, _), (previous_score, _) = pairs[0], pairs[1]
        if latest_score is None or previous_score is None:
            continue
        if previous_score - latest_score >= score_drop_threshold:
            label = _fund_label(code, name_map)
            candidates.append(
                {
                    "alert_type": "score_drop",
                    "fund_code": code,
                    "level": "medium",
                    "title": f"{label} 评分下降超过 {thresholds.score_drop_alert:.0f} 分",
                    "content": f"评分由 {previous_score} 降至 {latest_score}",
                    "evidence": {"route": f"/funds/{code}"},
                }
            )

    # 持仓占比：估值不完整时跳过（只覆盖有报价子集会失真）
    total = overview["total_value"]
    if total:
        for summary in overview["positions"]:
            code = summary["position"].fund_code
            evaluated.add(("position_weight", code))
            value = summary["current_value"] or Decimal("0")
            if value / total > Decimal(str(thresholds.portfolio_concentration)):
                label = _fund_label(code, name_map)
                candidates.append(
                    {
                        "alert_type": "position_weight",
                        "fund_code": code,
                        "level": "medium",
                        "title": f"{label} 持仓占比超过 {thresholds.portfolio_concentration:.0%}",
                        "content": f"当前估算占比为 {(value / total):.2%}",
                        "evidence": {"route": "/portfolio"},
                    }
                )

    detail = portfolio_service.portfolio_drawdown_detail(db)
    drawdown_1m = detail["drawdown_1m"]
    evaluated.add(("portfolio_drawdown", None))
    if drawdown_1m is not None and drawdown_1m <= Decimal(str(thresholds.portfolio_drawdown_alert)):
        basis = detail["basis"]
        candidates.append(
            {
                "alert_type": "portfolio_drawdown",
                "fund_code": None,
                "level": "medium",
                "title": f"组合近 1 月回撤超过 {abs(thresholds.portfolio_drawdown_alert):.0%}",
                "content": f"当前估算近 1 月组合最大回撤为 {drawdown_1m:.2%}（{basis['label']}口径，{basis['window']}）",
                "evidence": {"route": "/portfolio"},
            }
        )
    return candidates, evaluated


def generate_alerts(db: Session) -> list[AlertEvent]:
    """评估当前快照 → upsert 候选告警 → 未触发且本轮评估过的告警置 expired → 一次提交。"""
    now = datetime.now()
    candidates, evaluated = _evaluate_conditions(db)
    active_keys = {(item["alert_type"], item["fund_code"]) for item in candidates}

    existing = list(
        db.scalars(select(AlertEvent).where(AlertEvent.alert_type.in_(ALERT_TYPES)))
    )
    by_key: dict[tuple[str, str | None, str | None], AlertEvent] = {
        (alert.alert_type, alert.fund_code, alert.title): alert for alert in existing
    }
    by_scope: dict[tuple[str, str | None], list[AlertEvent]] = {}
    for alert in existing:
        by_scope.setdefault((alert.alert_type, alert.fund_code), []).append(alert)

    alerts: list[AlertEvent] = []
    for item in candidates:
        key = (item["alert_type"], item["fund_code"], item["title"])
        alert = by_key.get(key)
        if alert is None:
            alert = AlertEvent(
                alert_type=item["alert_type"],
                fund_code=item["fund_code"],
                alert_level=item["level"],
                title=item["title"],
                content=item["content"],
                status="unread",
                evidence_json=item.get("evidence"),
            )
            db.add(alert)
            by_key[key] = alert
        else:
            alert.content = item["content"]
            alert.alert_level = item["level"]
            if alert.status == "expired":  # 条件再次触发：恢复为未读
                alert.status = "unread"
                alert.is_read = False
                alert.resolved_at = None
            elif not alert.status:
                alert.status = "unread"
            alert.evidence_json = item.get("evidence")
        alerts.append(alert)

    # 恢复即过期：本轮评估过、条件已不成立、且用户未处理过的告警
    for scope in evaluated - active_keys:
        for alert in by_scope.get(scope, []):
            if alert.status in _USER_SETTLED:
                continue
            if alert.resolved_at is not None:
                continue
            alert.status = "expired"
            alert.is_read = True
            alert.resolved_at = now

    db.commit()
    return alerts


def unread_alerts(db: Session, limit: int = UNREAD_ALERT_LIMIT) -> list[dict]:
    events = list(
        db.scalars(
            select(AlertEvent)
            .where(AlertEvent.status == "unread", AlertEvent.is_read.is_(False))
            .order_by(AlertEvent.created_at.desc(), AlertEvent.id.desc())
            .limit(limit)
        )
    )
    codes = [e.fund_code for e in events if e.fund_code]
    name_map = _build_name_map(db, codes)
    return [_alert_to_dict(e, name_map) for e in events]


def update_alert_status(db: Session, alert_id: int, status: str) -> AlertEvent | None:
    if status not in ALERT_STATUSES:
        raise ValueError(f"status must be one of {', '.join(sorted(ALERT_STATUSES))}")
    alert = db.get(AlertEvent, alert_id)
    if not alert:
        return None
    alert.status = status
    alert.is_read = status != "unread"
    db.commit()
    db.refresh(alert)
    return alert


def update_alerts_status(db: Session, alert_ids: list[int], status: str) -> int:
    """批量更新预警状态（一条 UPDATE），返回受影响行数。"""
    if status not in ALERT_STATUSES:
        raise ValueError(f"status must be one of {', '.join(sorted(ALERT_STATUSES))}")
    ids = list(dict.fromkeys(alert_ids))
    if not ids:
        return 0
    updated = (
        db.query(AlertEvent)
        .filter(AlertEvent.id.in_(ids))
        .update(
            {AlertEvent.status: status, AlertEvent.is_read: status != "unread"},
            synchronize_session=False,
        )
    )
    db.commit()
    return int(updated or 0)
