from __future__ import annotations

import pandas as pd
from loguru import logger

from app.data_source.base import FundDataSource
from app.services.fund_profile_service import infer_tracking_index


class AkshareFundDataSource(FundDataSource):
    source_name = "akshare"

    def get_fund_info(self, fund_code: str) -> dict:
        fund_code = fund_code.zfill(6)
        try:
            import akshare as ak

            rows = ak.fund_name_em()
            code_col = self._pick_column(rows, ["基金代码", "fund_code", "代码"])
            name_col = self._pick_column(rows, ["基金简称", "基金名称", "name"])
            type_col = self._pick_optional_column(rows, ["基金类型", "类型"])
            match = rows[rows[code_col].astype(str).str.zfill(6) == fund_code]
            if match.empty:
                raise ValueError(f"Fund code not found: {fund_code}")
            row = match.iloc[0]
            return {
                "fund_code": fund_code,
                "fund_name": str(row.get(name_col, fund_code)),
                "fund_type": str(row.get(type_col, "")) if type_col else None,
                "tracking_index": infer_tracking_index(str(row.get(name_col, fund_code)), str(row.get(type_col, "")) if type_col else None),
                "source": self.source_name,
            }
        except Exception as exc:
            logger.warning("Failed to fetch fund info for {}: {}", fund_code, exc)
            return {
                "fund_code": fund_code,
                "fund_name": fund_code,
                "fund_type": None,
                "tracking_index": None,
                "source": self.source_name,
            }

    def get_fund_nav_history(self, fund_code: str) -> pd.DataFrame:
        fund_code = fund_code.zfill(6)
        try:
            import akshare as ak

            raw = ak.fund_open_fund_info_em(symbol=fund_code, indicator="单位净值走势")
        except Exception as exc:
            logger.error("Failed to fetch NAV history for {}: {}", fund_code, exc)
            raise ValueError(f"Failed to fetch NAV history for {fund_code}") from exc

        if raw is None or raw.empty:
            raise ValueError(f"No NAV history returned for {fund_code}")

        date_col = self._pick_column(raw, ["净值日期", "日期", "x"])
        unit_col = self._pick_column(raw, ["单位净值", "净值", "y"])
        return_col = self._pick_optional_column(raw, ["日增长率", "日涨跌幅", "涨跌幅"])
        acc_col = self._pick_optional_column(raw, ["累计净值"])

        df = pd.DataFrame(
            {
                "fund_code": fund_code,
                "nav_date": pd.to_datetime(raw[date_col], errors="coerce").dt.date,
                "unit_nav": pd.to_numeric(raw[unit_col], errors="coerce"),
                "accumulated_nav": pd.to_numeric(raw[acc_col], errors="coerce") if acc_col else None,
                "daily_return": self._normalize_daily_return(raw[return_col]) if return_col else None,
                "source": self.source_name,
            }
        )
        df = df.dropna(subset=["nav_date", "unit_nav"]).drop_duplicates(["fund_code", "nav_date"])
        return df.sort_values("nav_date").reset_index(drop=True)

    def get_fund_rank_list(self) -> pd.DataFrame:
        try:
            import akshare as ak

            return ak.fund_open_fund_rank_em(symbol="全部")
        except Exception as exc:
            logger.warning("Failed to fetch fund rank list: {}", exc)
            return pd.DataFrame()

    def get_fund_holding_industries(self, fund_code: str) -> pd.DataFrame:
        stocks = self.get_fund_holding_stocks(fund_code)
        if stocks.empty or "industry" not in stocks.columns or stocks["industry"].isna().all():
            return pd.DataFrame()
        rows = stocks.dropna(subset=["industry", "weight"])
        grouped = rows.groupby(["fund_code", "report_date", "industry", "source"], as_index=False)["weight"].sum()
        return grouped.sort_values("weight", ascending=False).reset_index(drop=True)

    def get_fund_holding_stocks(self, fund_code: str) -> pd.DataFrame:
        fund_code = fund_code.zfill(6)
        try:
            import akshare as ak
        except Exception as exc:
            logger.warning("Failed to import akshare for fund holdings {}: {}", fund_code, exc)
            return pd.DataFrame()

        frames: list[pd.DataFrame] = []
        for year in range(pd.Timestamp.today().year, pd.Timestamp.today().year - 3, -1):
            try:
                raw = ak.fund_portfolio_hold_em(symbol=fund_code, date=str(year))
            except Exception as exc:
                logger.warning("Failed to fetch fund holdings for {} {}: {}", fund_code, year, exc)
                continue
            if raw is None or raw.empty:
                continue
            code_col = self._pick_optional_column(raw, ["股票代码", "证券代码", "代码", "stock_code"])
            name_col = self._pick_optional_column(raw, ["股票名称", "证券名称", "名称", "stock_name"])
            industry_col = self._pick_optional_column(raw, ["行业", "所属行业", "申万行业", "industry"])
            weight_col = self._pick_optional_column(raw, ["占净值比例", "持仓占比", "占比", "weight"])
            report_col = self._pick_optional_column(raw, ["季度", "报告期", "报告日期", "date"])
            if not code_col or not name_col or not weight_col:
                continue
            frame = pd.DataFrame(
                {
                    "fund_code": fund_code,
                    "stock_code": raw[code_col].astype(str).str.extract(r"(\d+)", expand=False).fillna(raw[code_col].astype(str)),
                    "stock_name": raw[name_col].astype(str),
                    "industry": raw[industry_col].astype(str) if industry_col else None,
                    "weight": self._normalize_weight(raw[weight_col]),
                    "report_date": pd.to_datetime(raw[report_col], errors="coerce").dt.date if report_col else None,
                    "source": self.source_name,
                }
            )
            frames.append(frame)

        if not frames:
            return pd.DataFrame()
        rows = pd.concat(frames, ignore_index=True)
        rows = rows.dropna(subset=["industry", "weight"])
        if rows.empty:
            return pd.DataFrame()
        if "report_date" not in rows.columns or rows["report_date"].isna().all():
            rows["report_date"] = pd.Timestamp.today().date()
        latest_date = rows["report_date"].dropna().max()
        latest = rows[rows["report_date"] == latest_date]
        return latest.sort_values("weight", ascending=False).head(10).reset_index(drop=True)

    def get_market_index_history(self, index_code: str) -> pd.DataFrame:
        try:
            import akshare as ak

            raw = ak.stock_zh_index_daily(symbol=index_code)
        except Exception as exc:
            logger.error("Failed to fetch market index history for {}: {}", index_code, exc)
            raise ValueError(f"Failed to fetch market index history for {index_code}") from exc

        if raw is None or raw.empty:
            raise ValueError(f"No market index history returned for {index_code}")

        date_col = self._pick_column(raw, ["date", "日期"])
        close_col = self._pick_column(raw, ["close", "收盘"])
        df = pd.DataFrame(
            {
                "index_code": index_code,
                "trade_date": pd.to_datetime(raw[date_col], errors="coerce").dt.date,
                "close": pd.to_numeric(raw[close_col], errors="coerce"),
                "source": self.source_name,
            }
        )
        df = df.dropna(subset=["trade_date", "close"]).drop_duplicates(["index_code", "trade_date"])
        df = df.sort_values("trade_date").reset_index(drop=True)
        df["daily_return"] = df["close"].pct_change()
        return df

    def get_market_index_valuation(self, index_code: str, index_name: str) -> pd.DataFrame:
        symbol_map = {
            "sh000300": "沪深300",
            "sh000905": "中证500",
            "sh000852": "中证1000",
            "sz399006": "创业板",
            "sh000016": "上证50",
            "sh000001": "上证",
            "sh000688": "科创50",
            "sh000932": "中证消费",
            "sh000933": "中证医药",
            "sh000993": "全指信息",
            "sh000819": "中证有色",
            "sh000813": "细分化工",
            "sz399808": "中证新能源",
            "sz399976": "CS新能车",
            "sz399986": "中证银行",
            "sz399975": "证券公司",
            "sz399967": "中证军工",
            "sz399971": "中证传媒",
            "sz399998": "中证煤炭",
            "sz399997": "中证白酒",
        }
        symbol = symbol_map.get(index_code, index_name)
        try:
            import akshare as ak

            raw = ak.stock_index_pe_lg(symbol=symbol)
        except Exception as exc:
            logger.warning("Failed to fetch market valuation for {} {}: {}", index_code, symbol, exc)
            return pd.DataFrame()
        if raw is None or raw.empty:
            return pd.DataFrame()

        date_col = self._pick_column(raw, ["日期", "date"])
        pe_col = self._pick_column(raw, ["滚动市盈率", "PE_TTM", "pe_ttm"])
        df = pd.DataFrame(
            {
                "index_code": index_code,
                "index_name": index_name,
                "trade_date": pd.to_datetime(raw[date_col], errors="coerce").dt.date,
                "pe_ttm": pd.to_numeric(raw[pe_col], errors="coerce"),
                "source": self.source_name,
            }
        )
        df = df.dropna(subset=["trade_date", "pe_ttm"]).drop_duplicates(["index_code", "trade_date"])
        df = df.sort_values("trade_date").reset_index(drop=True)
        df["pe_percentile"] = df["pe_ttm"].rank(pct=True)
        return df

    def get_asset_info(self, asset_code: str, asset_type: str = "stock") -> dict:
        """Return a lightweight, normalized record for a listed stock or ETF.

        Quote history is the source of truth for price data.  This method intentionally
        avoids loading an entire market-wide spot table merely to create one asset.
        """
        code = self._normalize_asset_code(asset_code)
        if asset_type not in {"stock", "etf"}:
            raise ValueError(f"Unsupported listed asset type: {asset_type}")
        return {
            "asset_code": code,
            "asset_type": asset_type,
            "asset_name": code,
            "market": self._infer_market(code),
            "currency": "CNY",
            "source": self.source_name,
        }

    def _fetch_listed_price_frame(self, code: str, asset_type: str, adjust: str) -> pd.DataFrame:
        """按复权口径取原始行情表；``adjust=""`` 为不复权，``"qfq"`` 为前复权。"""
        import akshare as ak

        end_date = pd.Timestamp.today().strftime("%Y%m%d")
        if asset_type == "stock":
            return ak.stock_zh_a_hist(
                symbol=code, period="daily", start_date="20100101", end_date=end_date, adjust=adjust
            )
        if asset_type == "etf":
            return ak.fund_etf_hist_em(
                symbol=code, period="daily", start_date="20100101", end_date=end_date, adjust=adjust
            )
        raise ValueError(f"Unsupported listed asset type: {asset_type}")

    def _listed_close_frame(self, code: str, asset_type: str, adjust: str) -> pd.DataFrame:
        """取数并投影为 (asset_code, price_date, close, daily_return) 三列框架。"""
        try:
            raw = self._fetch_listed_price_frame(code, asset_type, adjust)
        except Exception as exc:
            logger.error("Failed to fetch {} history for {} (adjust={}): {}", asset_type, code, adjust, exc)
            raise ValueError(f"Failed to fetch {asset_type} history for {code}") from exc
        if raw is None or raw.empty:
            raise ValueError(f"No {asset_type} history returned for {code}")

        date_col = self._pick_column(raw, ["日期", "date"])
        close_col = self._pick_column(raw, ["收盘", "close"])
        return_col = self._pick_optional_column(raw, ["涨跌幅", "日涨跌幅", "daily_return"])
        df = pd.DataFrame(
            {
                "asset_code": code,
                "price_date": pd.to_datetime(raw[date_col], errors="coerce").dt.date,
                "close": pd.to_numeric(raw[close_col], errors="coerce"),
                "daily_return": self._normalize_daily_return(raw[return_col]) if return_col else None,
                "source": self.source_name,
            }
        )
        df = df.dropna(subset=["price_date", "close"]).drop_duplicates(["asset_code", "price_date"])
        df = df.sort_values("price_date").reset_index(drop=True)
        if return_col is None:
            df["daily_return"] = df["close"].pct_change()
        return df

    def _fetch_raw_close_frame(self, code: str, asset_type: str) -> pd.DataFrame | None:
        """尽力取不复权序列；失败返回 None（同步项仍按前复权落地，由质量步骤显性提示）。"""
        try:
            frame = self._listed_close_frame(code, asset_type, "")
        except ValueError as exc:
            logger.warning("Raw (unadjusted) close unavailable for {}: {}", code, exc)
            return None
        return frame.rename(columns={"close": "raw_close"})[["asset_code", "price_date", "raw_close"]]

    def get_asset_price_history(self, asset_code: str, asset_type: str = "stock") -> pd.DataFrame:
        """前复权（收益序列）+ 不复权（估值序列）双口径。"""
        code = self._normalize_asset_code(asset_code)
        df = self._listed_close_frame(code, asset_type, "qfq")
        raw_frame = self._fetch_raw_close_frame(code, asset_type)
        if raw_frame is None:
            df["raw_close"] = None
            return df
        return df.merge(raw_frame, on=["asset_code", "price_date"], how="left")

    def get_asset_raw_close_history(self, asset_code: str, asset_type: str = "stock") -> pd.DataFrame:
        """只取不复权收盘价（供回填脚本使用）；失败抛 ValueError。"""
        code = self._normalize_asset_code(asset_code)
        try:
            raw = self._fetch_listed_price_frame(code, asset_type, "")
        except Exception as exc:
            logger.error("Failed to fetch raw history for {}: {}", code, exc)
            raise ValueError(f"Failed to fetch raw {asset_type} history for {code}") from exc
        if raw is None or raw.empty:
            raise ValueError(f"No raw {asset_type} history returned for {code}")
        date_col = self._pick_column(raw, ["日期", "date"])
        close_col = self._pick_column(raw, ["收盘", "close"])
        df = pd.DataFrame(
            {
                "asset_code": code,
                "price_date": pd.to_datetime(raw[date_col], errors="coerce").dt.date,
                "raw_close": pd.to_numeric(raw[close_col], errors="coerce"),
            }
        )
        return (
            df.dropna(subset=["price_date", "raw_close"])
            .drop_duplicates(["asset_code", "price_date"])
            .sort_values("price_date")
            .reset_index(drop=True)
        )

    @staticmethod
    def _pick_column(df: pd.DataFrame, candidates: list[str]) -> str:
        col = AkshareFundDataSource._pick_optional_column(df, candidates)
        if not col:
            raise ValueError(f"None of columns {candidates} found in {list(df.columns)}")
        return col

    @staticmethod
    def _pick_optional_column(df: pd.DataFrame, candidates: list[str]) -> str | None:
        for col in candidates:
            if col in df.columns:
                return col
        return None

    @staticmethod
    def _normalize_daily_return(series: pd.Series) -> pd.Series:
        """日涨跌幅归一化：按**中位数**判断量纲，单条异常值不会翻转整段尺度。

        中位数绝对值 > 0.05（5%）说明上游按百分数编码（如 1.2 表示 1.2%），整体 /100；
        随后把 |x| > 0.5（单日 ±50%，现实中不存在）的值置为缺失，而不是当成真实收益。
        """
        values = series.astype(str).str.replace("%", "", regex=False)
        numeric = pd.to_numeric(values, errors="coerce")
        median_abs = numeric.abs().median(skipna=True)
        if pd.notna(median_abs) and median_abs > 0.05:
            numeric = numeric / 100
        numeric = numeric.where(numeric.abs() <= 0.5)
        return numeric

    def _normalize_weight(series: pd.Series) -> pd.Series:
        """持仓权重归一化：中位数 > 0.5 视为百分数编码；结果限制在 [0, 1]。"""
        values = series.astype(str).str.replace("%", "", regex=False)
        numeric = pd.to_numeric(values, errors="coerce")
        median_abs = numeric.abs().median(skipna=True)
        if pd.notna(median_abs) and median_abs > 0.5:
            numeric = numeric / 100
        return numeric.where((numeric >= 0) & (numeric <= 1))

    @staticmethod
    def _normalize_asset_code(asset_code: str) -> str:
        code = str(asset_code).strip().upper()
        digits = "".join(char for char in code if char.isdigit())
        return digits or code

    @staticmethod
    def _infer_market(asset_code: str) -> str:
        if asset_code.startswith(("600", "601", "603", "605", "688")):
            return "SH"
        if asset_code.startswith(("000", "001", "002", "003", "300", "301")):
            return "SZ"
        return "CN"
