"""只读性能探针：统计主要服务与页面组合的耗时和 SQL 查询数。

用法：
    FUNDPILOT_PERF=1 DATABASE_URL=postgresql+psycopg2://.../fundpilot_perf \
        python scripts/perf_probe.py            # 只打印
        python scripts/perf_probe.py --check    # 按预算判定，超预算退出码 1

不会写入任何数据；配合 scripts/seed_perf_data.py 使用。
"""

from __future__ import annotations

import argparse
import sys
import time
from typing import Callable

from sqlalchemy import event

from app.db.session import SessionLocal
from app.services import account_service, market_service, portfolio_service

# 名称 -> (调用, 查询数预算)。预算在优化前会大面积超标，属预期基线。
BUDGETS: dict[str, int] = {
    "portfolio_service.portfolio_overview": 15,
    "portfolio_service.portfolio_diagnosis": 20,
    "account_service.cash_balance": 3,
    "account_service.account_summary(no returns)": 20,
    "account_service.account_summary": 30,
    "account_service.account_performance": 15,
    "data_health_service.data_health_overview": 10,
    "score_service.top_scores_by_strategy(default)": 30,
    "score_service.score_signal_summary": 30,
    "market_service.latest_market_context": 4,
    "dashboard_today": 60,
    "PortfolioPage 组合模拟": 80,
}


class Probe:
    def __init__(self) -> None:
        self.queries = 0

    def listen(self, engine) -> None:
        @event.listens_for(engine, "before_cursor_execute")
        def _count(conn, cursor, statement, parameters, context, executemany):  # noqa: ANN001
            self.queries += 1


PROBE = Probe()


def measure(label: str, fn: Callable[[], object]) -> tuple[float, int, str]:
    PROBE.queries = 0
    started = time.perf_counter()
    error = ""
    try:
        fn()
    except Exception as exc:  # noqa: BLE001 - 探针要报告失败而不是中断
        error = f"{type(exc).__name__}: {exc}"[:110]
    elapsed = (time.perf_counter() - started) * 1000
    return elapsed, PROBE.queries, error


def _session_scoped(fn: Callable[[object], object]) -> Callable[[], object]:
    """每个探针使用独立会话，等价于一次真实 HTTP 请求（请求级缓存不跨探针复用）。"""

    def runner() -> object:
        with SessionLocal() as db:
            return fn(db)

    return runner


def _portfolio_page_simulation() -> None:
    """模拟组合页一次加载：同一请求（同一会话）内的多个接口组合。"""
    with SessionLocal() as db:
        portfolio_service.portfolio_overview(db, include_diagnosis=True)
        account_service.account_summary(db, include_returns=False)
        account_service.account_performance(db)
        portfolio_service.list_transactions(db)


def run() -> int:
    with SessionLocal() as db:
        PROBE.listen(db.get_bind())

    probes: list[tuple[str, Callable[[], object]]] = [
        ("portfolio_service.portfolio_overview",
         _session_scoped(lambda db: portfolio_service.portfolio_overview(db))),
        ("portfolio_service.portfolio_diagnosis",
         _session_scoped(lambda db: portfolio_service.portfolio_diagnosis(db))),
        ("account_service.cash_balance", _session_scoped(lambda db: account_service.cash_balance(db))),
        ("account_service.account_summary(no returns)",
         _session_scoped(lambda db: account_service.account_summary(db, include_returns=False))),
        ("account_service.account_summary",
         _session_scoped(lambda db: account_service.account_summary(db))),
        ("account_service.account_performance",
         _session_scoped(lambda db: account_service.account_performance(db))),
        ("market_service.latest_market_context",
         _session_scoped(lambda db: market_service.latest_market_context(db))),
        ("PortfolioPage 组合模拟", _portfolio_page_simulation),
    ]
    try:
        from app.services import data_health_service

        probes.append(("data_health_service.data_health_overview",
                       _session_scoped(lambda db: data_health_service.data_health_overview(db))))
    except Exception as exc:  # noqa: BLE001
        print(f"[跳过] data_health_service：{exc}")
    try:
        from app.services import score_service

        probes.append(("score_service.top_scores_by_strategy(default)",
                       _session_scoped(lambda db: score_service.top_scores_by_strategy(db, strategy="default"))))
        probes.append(("score_service.score_signal_summary",
                       _session_scoped(lambda db: score_service.score_signal_summary(db))))
    except Exception as exc:  # noqa: BLE001
        print(f"[跳过] score_service：{exc}")
    try:
        from app.api.v1.dashboard import dashboard_today

        probes.append(("dashboard_today", _session_scoped(lambda db: dashboard_today(db))))
    except Exception as exc:  # noqa: BLE001
        print(f"[跳过] dashboard：{exc}")

    print(f"{'探针':<46}{'耗时':>10}{'查询数':>8}{'预算':>6}  判定")
    print("-" * 84)
    violations = 0
    for label, fn in probes:
        elapsed, queries, error = measure(label, fn)
        budget = BUDGETS.get(label)
        if error:
            verdict = f"失败：{error}"
            violations += 1
        elif budget is None:
            verdict = "-"
        elif queries <= budget:
            verdict = "OK"
        else:
            verdict = f"超预算（{queries - budget}）"
            violations += 1
        budget_text = str(budget) if budget is not None else "-"
        print(f"{label:<46}{elapsed:9.1f}ms{queries:8}{budget_text:>6}  {verdict}")

    print("-" * 84)
    if violations:
        print(f"未达标的探针：{violations} 项")
        return 1
    print("全部探针在预算内。")
    return 0


def main() -> int:
    parser = argparse.ArgumentParser(description="FundPilot 只读性能探针")
    parser.add_argument("--check", action="store_true", help="按预算判定，超预算返回退出码 1")
    args = parser.parse_args()
    exit_code = run()
    return exit_code if args.check else 0


if __name__ == "__main__":
    sys.exit(main())
