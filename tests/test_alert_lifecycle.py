"""预警生命周期：只按最新快照评估、恢复即过期、再触发恢复未读、整轮一次提交。"""

from datetime import date
from decimal import Decimal

from sqlalchemy import event, select

from app.db.models import AlertEvent, FundIndicator, FundNav
from app.services import alert_service


def _add_nav(db_session, fund_code: str, day: date, daily_return: str | None) -> None:
    db_session.add(
        FundNav(
            fund_code=fund_code,
            nav_date=day,
            unit_nav=Decimal("1"),
            daily_return=Decimal(daily_return) if daily_return is not None else None,
        )
    )


def _count_commits(db_session):
    counter = {"count": 0}

    def _on_commit(session):  # noqa: ANN001
        counter["count"] += 1

    event.listen(db_session, "after_commit", _on_commit)
    return counter, _on_commit


def test_historical_drop_does_not_trigger_and_expires_old_alert(db_session):
    # 旧的一次大跌已恢复（最新一条恢复正常）
    _add_nav(db_session, "000001", date(2026, 5, 1), "-0.05")
    _add_nav(db_session, "000001", date(2026, 5, 2), "0.01")
    db_session.commit()

    first = alert_service.generate_alerts(db_session)
    assert first == []  # 只看最新快照，历史跌幅不再重复报

    # 模拟上轮生成的告警仍挂着，条件已恢复 → 本轮置 expired
    db_session.add(
        AlertEvent(
            alert_type="daily_drop",
            fund_code="000001",
            alert_level="high",
            title="旧告警",
            content="历史触发",
            status="unread",
        )
    )
    db_session.commit()

    alert_service.generate_alerts(db_session)

    stored = db_session.scalar(select(AlertEvent).where(AlertEvent.title == "旧告警"))
    assert stored.status == "expired"
    assert stored.resolved_at is not None
    assert stored.is_read is True


def test_recovery_then_retrigger_reuses_same_row(db_session):
    _add_nav(db_session, "000002", date(2026, 5, 1), "-0.05")
    db_session.commit()
    triggered = alert_service.generate_alerts(db_session)
    assert len(triggered) == 1
    alert_id = triggered[0].id

    # 恢复
    _add_nav(db_session, "000002", date(2026, 5, 2), "0.02")
    db_session.commit()
    alert_service.generate_alerts(db_session)
    assert db_session.get(AlertEvent, alert_id).status == "expired"

    # 再次触发：同一行回置未读，不新增行
    _add_nav(db_session, "000002", date(2026, 5, 3), "-0.06")
    db_session.commit()
    again = alert_service.generate_alerts(db_session)

    assert [item.id for item in again] == [alert_id]
    stored = db_session.get(AlertEvent, alert_id)
    assert stored.status == "unread"
    assert stored.resolved_at is None
    assert db_session.scalar(select(AlertEvent).where(AlertEvent.fund_code == "000002")) is not None
    assert len(list(db_session.scalars(select(AlertEvent)))) == 1


def test_handled_alerts_are_not_auto_expired(db_session):
    _add_nav(db_session, "000003", date(2026, 5, 1), "-0.05")
    db_session.commit()
    alert_service.generate_alerts(db_session)

    alert = db_session.scalar(select(AlertEvent).where(AlertEvent.fund_code == "000003"))
    alert.status = "handled"
    alert.is_read = True
    db_session.commit()

    _add_nav(db_session, "000003", date(2026, 5, 2), "0.03")  # 条件恢复
    db_session.commit()
    alert_service.generate_alerts(db_session)

    assert db_session.get(AlertEvent, alert.id).status == "handled"  # 尊重用户处理


def test_generate_alerts_commits_once_per_run(db_session):
    for index, code in enumerate(("000010", "000011", "000012"), start=1):
        _add_nav(db_session, code, date(2026, 5, 1), "-0.05")
        db_session.add(
            FundIndicator(
                fund_code=code,
                calc_date=date(2026, 5, 1),
                max_drawdown_1y=Decimal("-0.20"),
            )
        )
    db_session.commit()

    counter, listener = _count_commits(db_session)
    try:
        alerts = alert_service.generate_alerts(db_session)
    finally:
        event.remove(db_session, "after_commit", listener)

    assert len(alerts) == 6  # 3 单日跌幅 + 3 回撤
    assert counter["count"] == 1


def test_unread_alerts_limit_and_batch_update(db_session):
    for index in range(5):
        db_session.add(
            AlertEvent(
                alert_type="daily_drop",
                fund_code=f"00002{index}",
                alert_level="high",
                title=f"告警{index}",
                content="测试",
                status="unread",
            )
        )
    db_session.commit()

    assert len(alert_service.unread_alerts(db_session, limit=3)) == 3

    ids = [item["id"] for item in alert_service.unread_alerts(db_session)]
    updated = alert_service.update_alerts_status(db_session, ids[:2], "read")

    assert updated == 2
    assert all(item["status"] != "read" for item in alert_service.unread_alerts(db_session, limit=10) if item["id"] in ids[:2])
    assert len(alert_service.unread_alerts(db_session, limit=10)) == 3


def test_evidence_is_attached_to_generated_alerts(db_session):
    _add_nav(db_session, "000030", date(2026, 5, 1), "-0.05")
    db_session.commit()

    alerts = alert_service.generate_alerts(db_session)

    assert alerts[0].evidence_json["nav_date"] == "2026-05-01"
    assert alerts[0].evidence_json["route"] == "/funds/000030"
