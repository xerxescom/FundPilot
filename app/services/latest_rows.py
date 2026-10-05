"""按代码取「最新一行」的通用窗口查询，避免逐代码 N+1。

用法：``latest_per_code(db, FundNav, FundNav.fund_code, codes, order_by=(FundNav.nav_date.desc(),))``
返回 ``{code: 实体}``；排序完全由调用方给定（多加 ``id.desc()`` 可让并列时结果确定）。
"""

from __future__ import annotations

from typing import Any

from sqlalchemy import func, select
from sqlalchemy.orm import Session


def latest_per_code(
    db: Session,
    model: Any,
    code_column: Any,
    codes: list[str] | None,
    *,
    order_by: tuple[Any, ...],
    extra_filters: tuple[Any, ...] = (),
) -> dict[str, Any]:
    """``codes=None`` 表示不限代码（覆盖全表），其余按给定代码过滤。"""
    unique = None if codes is None else list(dict.fromkeys(codes))
    if unique is not None and not unique:
        return {}
    filters = list(extra_filters)
    if unique is not None:
        filters.append(code_column.in_(unique))
    ranked = (
        select(
            model.id.label("row_id"),
            code_column.label("code"),
            func.row_number().over(partition_by=code_column, order_by=order_by).label("rank"),
        )
        .where(*filters)
        .subquery()
    )
    rows = db.scalars(
        select(model).join(ranked, model.id == ranked.c.row_id).where(ranked.c.rank == 1)
    )
    return {getattr(row, code_column.key): row for row in rows}
