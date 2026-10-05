from __future__ import annotations

from datetime import date

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.db.models import FundInfo
from app.services import data_health_service, indicator_service, nav_service, score_service
from app.services.ai.report_service import generate_fund_explanation, latest_fund_report_map


def analysis_status(db: Session, fund_code: str) -> dict:
    return analysis_status_batch(db, [fund_code])[0]


def analysis_status_batch(db: Session, fund_codes: list[str]) -> list[dict]:
    """批量分析状态：约 6 条查询覆盖全部基金（自选页由 N 个请求降为 1 个）。"""
    codes = list(dict.fromkeys(code.zfill(6) for code in fund_codes))
    if not codes:
        return []
    funds = {
        item.fund_code: item
        for item in db.scalars(select(FundInfo).where(FundInfo.fund_code.in_(codes)))
    }
    navs = nav_service.latest_nav_map(db, codes)
    indicators = indicator_service.latest_indicator_map(db, codes)
    scores = score_service.latest_score_map(db, codes)
    reports = latest_fund_report_map(db, codes)
    health = data_health_service._health_rows(db, codes, date.today())
    return [
        _status_payload(
            code,
            funds.get(code),
            navs.get(code),
            indicators.get(code),
            scores.get(code),
            reports.get(code),
            health[code],
        )
        for code in codes
    ]


def _status_payload(
    fund_code: str, fund, nav, indicator, score, report, health: dict
) -> dict:
    steps = [
        {"key": "nav", "label": "净值已同步", "done": nav is not None},
        {"key": "indicator", "label": "指标已计算", "done": indicator is not None},
        {"key": "score", "label": "评分已生成", "done": score is not None},
        {"key": "report", "label": "报告已生成", "done": report is not None},
    ]
    if not nav:
        status = "not_synced"
        label = "未同步"
    elif not indicator:
        status = "nav_synced"
        label = "净值已同步"
    elif not score:
        status = "indicator_ready"
        label = "指标已计算"
    elif not report:
        status = "score_ready"
        label = "评分已生成"
    else:
        status = "complete"
        label = "分析完成"

    return {
        "fund_code": fund_code,
        "fund_name": fund.fund_name if fund else fund_code,
        "fund_type": fund.fund_type if fund else None,
        "industry": None,
        "latest_nav_date": nav.nav_date if nav else None,
        "latest_nav": nav.unit_nav if nav else None,
        "latest_indicator_date": indicator.calc_date if indicator else None,
        "latest_score": score.total_score if score else None,
        "rating": score.rating if score else None,
        "score_reason": score.reason if score else None,
        "latest_report_at": report.created_at if report else None,
        "data_status": health["status"],
        "data_issues": health["issues"],
        "status": status,
        "status_label": label,
        "steps": steps,
        "complete": status == "complete",
    }


def analyze_fund(db: Session, fund_code: str, generate_report: bool = False) -> dict:
    fund_code = fund_code.zfill(6)
    result: dict[str, object] = {"fund_code": fund_code, "steps": []}
    sync_detail = nav_service.sync_fund_nav_detailed(db, fund_code)
    result["steps"].append(
        {
            "key": "sync_nav",
            "label": "同步净值",
            "status": "success",
            "result": f"{sync_detail['synced_rows']} 行，数据源：{sync_detail['source']}",
        }
    )
    indicator = indicator_service.calculate_and_save_indicators(db, fund_code)
    result["steps"].append({"key": "calc_indicator", "label": "计算指标", "status": "success", "result": indicator.calc_date})
    score = score_service.calculate_and_save_score(db, fund_code)
    result["steps"].append({"key": "calc_score", "label": "计算评分", "status": "success", "result": score.total_score})
    if generate_report:
        report = generate_fund_explanation(db, fund_code)
        result["steps"].append({"key": "fund_report", "label": "生成基金解释", "status": "success", "result": report.id})
    else:
        result["steps"].append(
            {
                "key": "fund_report",
                "label": "生成基金解释",
                "status": "skipped",
                "result": "已跳过耗时的 AI 解释生成，可在基金详情中单独触发。",
            }
        )
    result["sync_diagnostics"] = sync_detail
    result["status"] = analysis_status(db, fund_code)
    return result
