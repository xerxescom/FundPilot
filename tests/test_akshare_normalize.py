"""数据源数值归一化：按中位数判量纲，单条异常值不再翻转整段尺度。"""

import pandas as pd
import pytest

from app.data_source.akshare_client import AkshareFundDataSource


def test_percentage_encoded_returns_are_scaled():
    series = pd.Series(["1.2", "-0.5", "0.3"])

    normalized = AkshareFundDataSource._normalize_daily_return(series)

    assert normalized.tolist() == [0.012, -0.005, 0.003]


def test_decimal_encoded_returns_are_kept():
    series = pd.Series(["0.012", "-0.005", "0.003"])

    normalized = AkshareFundDataSource._normalize_daily_return(series)

    assert normalized.tolist() == [0.012, -0.005, 0.003]


def test_single_extreme_value_does_not_rescale_whole_series():
    # 中位数仍是小数尺度：单条 1.5 只置为缺失，不把整段 /100
    series = pd.Series(["0.012", "-0.005", "1.5"])

    normalized = AkshareFundDataSource._normalize_daily_return(series)

    assert normalized.iloc[0] == 0.012
    assert normalized.iloc[1] == -0.005
    assert pd.isna(normalized.iloc[2])


def test_percentage_series_below_one_still_scaled():
    # 百分数编码但数值都很小（如 0.42 表示 0.42%）：中位数判定仍能识别
    series = pd.Series(["0.42", "-0.31", "0.12"])

    normalized = AkshareFundDataSource._normalize_daily_return(series)

    assert normalized.tolist() == [0.0042, -0.0031, 0.0012]


def test_percent_sign_and_empty_values():
    series = pd.Series(["1.2%", "", "--"])

    normalized = AkshareFundDataSource._normalize_daily_return(series)

    assert normalized.iloc[0] == 0.012
    assert pd.isna(normalized.iloc[1])
    assert pd.isna(normalized.iloc[2])


def test_weight_normalization_scales_percentages_and_clamps():
    series = pd.Series(["5.23", "0.42", "-1", "120"])

    normalized = AkshareFundDataSource._normalize_weight(series)

    assert normalized.iloc[0] == pytest.approx(0.0523)
    assert normalized.iloc[1] == pytest.approx(0.0042)
    assert pd.isna(normalized.iloc[2])  # 负权重视为无效
    assert pd.isna(normalized.iloc[3])  # 缩放后仍 >1 视为无效


def test_decimal_weight_series_kept():
    series = pd.Series(["0.05", "0.12"])

    normalized = AkshareFundDataSource._normalize_weight(series)

    assert normalized.tolist() == [0.05, 0.12]


def test_empty_series_does_not_raise():
    normalized = AkshareFundDataSource._normalize_daily_return(pd.Series([], dtype=str))
    assert normalized.empty
