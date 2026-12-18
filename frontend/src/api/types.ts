export type Nullable<T> = T | null;

export interface WatchlistItem {
  id: number;
  fund_code: string;
  fund_name?: Nullable<string>;
  industry?: Nullable<string>;
  group_name: string;
  note?: Nullable<string>;
  is_active: boolean;
  analysis_status?: AnalysisStatus;
}

export interface Score {
  fund_code: string;
  fund_name?: Nullable<string>;
  score_date?: Nullable<string>;
  total_score?: Nullable<number>;
  return_score?: Nullable<number>;
  drawdown_score?: Nullable<number>;
  volatility_score?: Nullable<number>;
  stability_score?: Nullable<number>;
  size_score?: Nullable<number>;
  trade_status_score?: Nullable<number>;
  rating?: Nullable<string>;
  reason?: Nullable<string>;
  confidence_score?: Nullable<number>;
  confidence_level?: Nullable<"high" | "medium" | "low">;
  buy_window_signal?: Nullable<"favorable" | "watch" | "wait_pullback" | "cautious" | "blocked">;
  buy_window_reason?: Nullable<string>;
  risk_flags?: string[];
  risk_flag_labels?: string[];
  market_signal?: Nullable<"supportive" | "neutral" | "weak">;
  market_reason?: Nullable<string>;
  market_pe_percentile?: Nullable<number>;
  market_pe_ttm?: Nullable<number>;
  market_valuation_date?: Nullable<string>;
  market_fit_level?: Nullable<"high" | "medium" | "low">;
  market_fit_reason?: Nullable<string>;
  tracking_index?: Nullable<string>;
  valuation_index_code?: Nullable<string>;
  valuation_index_name?: Nullable<string>;
  industry_exposure_source?: Nullable<"tracking_index" | "holding" | "name_inference">;
  industry_exposure?: Nullable<string>;
  peer_group?: Nullable<string>;
  peer_group_size?: Nullable<number>;
  peer_percentile?: Nullable<number>;
  peer_reason?: Nullable<string>;
  peer_metric_percentiles?: Record<string, number>;
  portfolio_fit_score?: Nullable<number>;
  portfolio_fit_level?: Nullable<"high" | "medium" | "low">;
  portfolio_fit_reason?: Nullable<string>;
  strategy?: Nullable<string>;
  strategy_name?: Nullable<string>;
  strategy_scenario?: Nullable<string>;
}

export interface ScoreStrategy {
  key: string;
  name: string;
  scenario: string;
}

export interface ScoreSignalSummary {
  total_scored: number;
  signal_counts: Record<string, number>;
  confidence_counts: Record<string, number>;
  top_risks: Array<{ label: string; count: number }>;
  favorable_count: number;
  watch_count: number;
  cautious_count: number;
}

export interface ScoreTrendRow {
  fund_code: string;
  score_date: string;
  total_score?: Nullable<number>;
  score_change?: Nullable<number>;
  trend_direction: "baseline" | "up" | "down" | "flat";
  rating_changed: boolean;
  previous_rating?: Nullable<string>;
  rating?: Nullable<string>;
  return_score?: Nullable<number>;
  drawdown_score?: Nullable<number>;
  volatility_score?: Nullable<number>;
  stability_score?: Nullable<number>;
  size_score?: Nullable<number>;
  trade_status_score?: Nullable<number>;
}

export interface Alert {
  id: number;
  alert_type: string;
  fund_code?: Nullable<string>;
  fund_name?: Nullable<string>;
  alert_level?: Nullable<string>;
  title?: Nullable<string>;
  content?: Nullable<string>;
  status: string;
  is_read: boolean;
  created_at: string;
  /** 条件恢复自动过期的时间；再次触发会清空 */
  resolved_at?: Nullable<string>;
  /** 触发证据（净值日期、跳转路由等） */
  evidence?: Nullable<Record<string, unknown>>;
}

export interface AnalysisStep {
  key: string;
  label: string;
  done: boolean;
}

export interface AnalysisStatus {
  fund_code: string;
  fund_name?: Nullable<string>;
  fund_type?: Nullable<string>;
  latest_nav_date?: Nullable<string>;
  latest_nav?: Nullable<number>;
  latest_indicator_date?: Nullable<string>;
  latest_score?: Nullable<number>;
  rating?: Nullable<string>;
  score_reason?: Nullable<string>;
  latest_report_at?: Nullable<string>;
  data_status: string;
  data_issues: string[];
  status: string;
  status_label: string;
  steps: AnalysisStep[];
  complete: boolean;
}

export interface SyncAttempt {
  source: string;
  attempt: number;
  status: string;
  row_count: number;
  issues: string[];
}

export interface NavQuality {
  valid: boolean;
  issues: string[];
  row_count: number;
  duplicate_count: number;
  missing_daily_return_count: number;
}

export interface SyncDiagnostics {
  fund_code: string;
  synced_rows: number;
  source: string;
  attempts: SyncAttempt[];
  quality: NavQuality;
  status?: string;
}

export interface AnalyzeWorkflowStep {
  key: string;
  label: string;
  status: string;
  result: unknown;
}

export interface AnalyzeResult {
  fund_code: string;
  steps: AnalyzeWorkflowStep[];
  sync_diagnostics?: SyncDiagnostics;
  status?: AnalysisStatus;
}

export interface DashboardTodo {
  key: string;
  title: string;
  description: string;
  action: string;
  route: string;
  level: "success" | "warning" | "info" | "danger";
}

export interface RiskItem {
  level: string;
  title: string;
  description: string;
}

export interface PortfolioDiagnosis {
  summary: {
    position_count: number;
    total_value?: Nullable<number>;
    known_value?: Nullable<number>;
    is_complete?: boolean;
    valuation_status?: "complete" | "partial" | "empty";
    missing_price_count?: number;
    profit_rate?: Nullable<number>;
    max_weight?: Nullable<number>;
    drawdown_1m?: Nullable<number>;
    drawdown_basis?: Nullable<DrawdownBasis>;
  };
  risk_items: RiskItem[];
  observation: string;
}

export interface PortfolioBuySimulation {
  fund_code: string;
  fund_name?: Nullable<string>;
  amount: number;
  total_value_before: number;
  total_value_after: number;
  target_weight_before: number;
  target_weight_after: number;
  max_weight_before?: Nullable<number>;
  max_weight_after?: Nullable<number>;
  position_count_before: number;
  position_count_after: number;
  max_correlation?: Nullable<number>;
  avg_correlation?: Nullable<number>;
  high_correlation_positions: Array<{
    fund_code: string;
    fund_name?: Nullable<string>;
    correlation: number;
  }>;
  risk_items: RiskItem[];
  observation: string;
}

export interface Report {
  id: number;
  report_type: string;
  target_code?: Nullable<string>;
  title?: Nullable<string>;
  content: string;
  model_name?: Nullable<string>;
  is_fallback: boolean;
  fallback_reason?: Nullable<string>;
  input_snapshot?: Nullable<string>;
  created_at: string;
}

export interface MarketContext {
  index_code: string;
  index_name: string;
  trade_date?: Nullable<string>;
  close?: Nullable<number>;
  daily_return?: Nullable<number>;
  return_1m?: Nullable<number>;
  pe_ttm?: Nullable<number>;
  pe_percentile?: Nullable<number>;
  valuation_date?: Nullable<string>;
  source?: Nullable<string>;
}

export interface FundNav {
  fund_code: string;
  nav_date: string;
  unit_nav?: Nullable<number>;
  accumulated_nav?: Nullable<number>;
  daily_return?: Nullable<number>;
  source?: Nullable<string>;
}

export interface FundHoldingStock {
  fund_code: string;
  report_date: string;
  stock_code: string;
  stock_name: string;
  weight?: Nullable<number>;
  source?: Nullable<string>;
}

export interface Indicator {
  fund_code: string;
  calc_date: string;
  return_1m?: Nullable<number>;
  return_3m?: Nullable<number>;
  return_6m?: Nullable<number>;
  return_1y?: Nullable<number>;
  max_drawdown_1y?: Nullable<number>;
  volatility_1y?: Nullable<number>;
  sharpe_1y?: Nullable<number>;
  win_rate_1y?: Nullable<number>;
}

export interface MissingAsset {
  asset_type: string;
  asset_code: string;
  asset_name?: Nullable<string>;
  reason: string;
}

export interface DrawdownBasis {
  basis: string;
  label: string;
  window: string;
  window_days: number;
  aligned_days: number;
  included_asset_count: number;
  excluded_asset_codes: string[];
  price_caliber?: string;
  adjusted_fallback_asset_codes?: string[];
  start_date?: Nullable<string>;
  end_date?: Nullable<string>;
}

export interface PortfolioOverview {
  as_of: string;
  price_as_of?: Nullable<string>;
  valuation_status: "complete" | "partial" | "empty";
  is_complete: boolean;
  known_value: number;
  priced_position_count: number;
  missing_price_assets: MissingAsset[];
  missing_cost_assets: MissingAsset[];
  total_value?: Nullable<number>;
  total_cost?: Nullable<number>;
  profit_amount?: Nullable<number>;
  profit_rate?: Nullable<number>;
  max_weight?: Nullable<number>;
  drawdown_1m?: Nullable<number>;
  drawdown_basis?: Nullable<DrawdownBasis>;
  /** 有持仓缺少不复权价时的汇总提示（估值口径降级） */
  price_caliber_note?: Nullable<string>;
  /** 仅 ?include_diagnosis=true 时返回，复用同一次总览计算 */
  diagnosis?: Nullable<PortfolioDiagnosis>;
  positions: Array<{
    position: {
      id: number;
      fund_code: string;
      asset_code?: Nullable<string>;
      asset_type: "fund" | "stock" | "etf";
      holding_amount?: Nullable<number>;
      holding_share?: Nullable<number>;
      cost_nav?: Nullable<number>;
      buy_date?: Nullable<string>;
      note?: Nullable<string>;
    };
    latest_nav?: Nullable<number>;
    latest_price?: Nullable<number>;
    /** 估值价格口径：raw（不复权）/ adjusted_fallback（缺不复权价，回退前复权）/ nav（基金净值） */
    price_caliber?: Nullable<"raw" | "adjusted_fallback" | "nav">;
    price_note?: Nullable<string>;
    price_date?: Nullable<string>;
    price_source?: Nullable<string>;
    missing_reason?: Nullable<string>;
    asset_code?: Nullable<string>;
    asset_type: "fund" | "stock" | "etf";
    asset_name?: Nullable<string>;
    fund_name?: Nullable<string>;
    current_value?: Nullable<number>;
    profit_amount?: Nullable<number>;
    profit_rate?: Nullable<number>;
  }>;
}

export interface HoldingScreenshotDraft {
  asset_code: string;
  asset_type: "fund" | "stock" | "etf";
  asset_name?: Nullable<string>;
  holding_share: number;
  cost_price?: Nullable<number>;
  current_price?: Nullable<number>;
  market_value?: Nullable<number>;
  confidence?: Nullable<number>;
}

export interface HoldingScreenshotRecognition {
  provider: string;
  model: string;
  holdings: HoldingScreenshotDraft[];
  warning: string;
}

export interface HoldingScreenshotImportResult {
  created: number;
  updated: number;
  skipped: Array<{ asset_code: string; reason: string }>;
}

export interface Asset {
  id: number;
  asset_code: string;
  asset_type: "stock" | "etf";
  asset_name: string;
  market?: Nullable<string>;
  currency: string;
  source?: Nullable<string>;
}

export interface ImportPreviewRow {
  row_index: number;
  target: "trade" | "cash" | "ignore";
  status: "ok" | "duplicate" | "suspect" | "error";
  reason?: Nullable<string>;
  parsed?: Nullable<Record<string, unknown>>;
  raw?: Record<string, string>;
  external_ref?: Nullable<string>;
  warnings?: string[];
  force_import?: boolean;
  trade_date?: Nullable<string>;
}

export interface ImportDetection {
  source_kind?: Nullable<string>;
  label?: Nullable<string>;
  kind?: Nullable<string>;
  header_row?: Nullable<number>;
  columns: Record<string, string[]>;
}

export interface ImportPreview {
  batch_id: number;
  file_name: string;
  file_hash: string;
  encoding: string;
  delimiter: string;
  detected: ImportDetection;
  counts: { total: number; importable: number; duplicate: number; suspect: number; ignored: number; error: number };
  warnings: string[];
  rows: ImportPreviewRow[];
}

export interface ImportCommitResult {
  batch_id: number;
  status: string;
  counts: { imported: number; duplicate: number; skipped: number; error: number };
  position_effects: Array<{
    asset_type: string;
    asset_code: string;
    holding_share?: Nullable<number>;
    holding_amount?: Nullable<number>;
    cost_nav?: Nullable<number>;
    realized_pnl_total?: Nullable<number>;
  }>;
}

export interface ImportRollbackResult {
  batch_id: number;
  status: string;
  counts: { transactions: number; cash_events: number };
  position_effects: Array<{
    asset_type: string;
    asset_code: string;
    holding_share?: Nullable<number>;
    holding_amount?: Nullable<number>;
    cost_nav?: Nullable<number>;
    realized_pnl_total?: Nullable<number>;
  }>;
  note: string;
}

export interface ImportBatch {
  id: number;
  source_kind: string;
  file_name?: Nullable<string>;
  file_hash?: Nullable<string>;
  status: string;
  total_count: number;
  imported_count: number;
  duplicate_count: number;
  skipped_count: number;
  error_count: number;
  created_at: string;
  committed_at?: Nullable<string>;
  rolled_back_at?: Nullable<string>;
  rollback_reason?: Nullable<string>;
  mapping_json?: unknown;
  notes_json?: unknown;
}

export interface CashEvent {
  id: number;
  event_date: string;
  event_type: string;
  event_type_label: string;
  amount: number;
  asset_type?: Nullable<string>;
  asset_code?: Nullable<string>;
  note?: Nullable<string>;
  source: string;
  external_ref?: Nullable<string>;
  import_batch_id?: Nullable<number>;
  created_at: string;
}

export interface AccountReturns {
  status: "ok" | "no_data";
  twr?: Nullable<number>;
  twr_annualized?: Nullable<number>;
  xirr?: Nullable<number>;
  xirr_status: string;
  /** 逐点 TWR 指数（首点 1.0）；汇总接口不返回该字段 */
  twr_index?: Array<{ point_date: string; index: Nullable<number> }>;
  start_date?: Nullable<string>;
  end_date?: Nullable<string>;
  days: number;
  flow_count: number;
  flow_total: number;
  quality: { is_complete: boolean; cost_fallback_days: number; missing_price_assets: string[] };
  notes: string[];
  basis: string;
}

export interface AccountSummary {
  as_of: string;
  valuation_status: "complete" | "partial" | "empty";
  is_complete: boolean;
  cash_balance: number;
  market_value?: Nullable<number>;
  known_market_value: number;
  total_assets?: Nullable<number>;
  known_total_assets: number;
  initial_investment: number;
  opening_balance: number;
  deposits_total: number;
  withdrawals_total: number;
  net_invested: number;
  cumulative_pnl?: Nullable<number>;
  return_rate?: Nullable<number>;
  realized_pnl_total: number;
  unrealized_pnl_total?: Nullable<number>;
  other_income_total: number;
  reconciliation_difference?: Nullable<number>;
  missing_price_assets: MissingAsset[];
  notes: string[];
  /** include_returns=false 时不下发（页面已单独取 performance） */
  returns?: AccountReturns;
}

export interface ReconcileRow {
  nav_date: string;
  akshare_unit_nav?: Nullable<number>;
  eastmoney_unit_nav?: Nullable<number>;
  akshare_daily_return?: Nullable<number>;
  eastmoney_daily_return?: Nullable<number>;
  unit_nav_diff?: Nullable<number>;
  daily_return_diff?: Nullable<number>;
  status?: Nullable<string>;
}

export interface ReconcileResult {
  fund_code: string;
  status: "ok" | "warning" | "failed" | "degraded";
  summary: string;
  source_errors?: { akshare?: Nullable<string>; eastmoney?: Nullable<string> };
  counts?: {
    akshare_missing: number;
    eastmoney_missing: number;
    unit_nav_diff: number;
    daily_return_diff: number;
  };
  rows: ReconcileRow[];
}

export interface BenchmarkComparison {
  index_code: string;
  index_name: string;
  status: "ok" | "no_index_data" | "insufficient_overlap";
  coverage: {
    start_date?: Nullable<string>;
    end_date?: Nullable<string>;
    aligned_days: number;
    account_points: number;
    index_points: number;
    missing_index_days: number;
    index_latest_date?: Nullable<string>;
  };
  metrics: {
    account_cumulative?: Nullable<number>;
    benchmark_cumulative?: Nullable<number>;
    excess_return?: Nullable<number>;
    account_annualized?: Nullable<number>;
    benchmark_annualized?: Nullable<number>;
    account_volatility?: Nullable<number>;
    benchmark_volatility?: Nullable<number>;
    account_max_drawdown?: Nullable<number>;
    benchmark_max_drawdown?: Nullable<number>;
    beta?: Nullable<number>;
    alpha?: Nullable<number>;
    correlation?: Nullable<number>;
  };
  series: Array<{ point_date: string; account_index: Nullable<number>; benchmark_index: Nullable<number> }>;
  notes: string[];
}

export interface AccountPerformancePoint {
  point_date: string;
  total_assets: number;
  cash: number;
  market_value: number;
  net_invested: number;
  cumulative_pnl: number;
  return_rate?: Nullable<number>;
}

export interface AccountPerformance {
  points: AccountPerformancePoint[];
  coverage: {
    start_date?: Nullable<string>;
    end_date?: Nullable<string>;
    points: number;
    included_assets: number;
    excluded_assets: string[];
    cost_fallback_days: number;
    missing_price_assets: string[];
    adjusted_fallback_assets?: string[];
  };
  is_complete: boolean;
  basis: string;
  label: string;
  notes: string[];
  returns: AccountReturns;
  benchmark?: BenchmarkComparison;
}

export interface BatchCoverage {
  trade_date?: Nullable<string>;
  calendar_source?: Nullable<string>;
  steps?: Record<string, Record<string, number>>;
  asset_counts?: { total: number; success: number; pending: number; failed: number };
  notes?: string[];
}

export interface TaskBatchInfo {
  id: number;
  batch_type: string;
  status: string;
  effective_status: string;
  trade_date?: Nullable<string>;
  created_at?: Nullable<string>;
  started_at?: Nullable<string>;
  finished_at?: Nullable<string>;
  heartbeat_at?: Nullable<string>;
  lease_expires_at?: Nullable<string>;
  total_count: number;
  success_count: number;
  failure_count: number;
  skipped_count: number;
  pending_count: number;
  interrupted_count: number;
  params_json?: unknown;
  coverage_json?: Nullable<BatchCoverage>;
}

export interface BatchItem {
  id: number;
  step: string;
  step_label: string;
  asset_type: string;
  asset_code: string;
  display_name?: Nullable<string>;
  status: string;
  effective_status: string;
  error_class?: Nullable<string>;
  error_message?: Nullable<string>;
  retry_count: number;
  max_retries: number;
  result_json?: unknown;
  started_at?: Nullable<string>;
  finished_at?: Nullable<string>;
}

export interface DailyBatchResult {
  created: boolean;
  batch: TaskBatchInfo;
}

export interface BatchDetail {
  batch: TaskBatchInfo;
  items: BatchItem[];
}

export interface BatchRetryResult {
  retried: number;
  batch: TaskBatchInfo;
}

export interface DataHealth {
  watchlist_count: number;
  latest_nav_date?: Nullable<string>;
  latest_available_trade_date?: Nullable<string>;
  stale_fund_count: number;
  failed_fund_count: number;
  pending_indicator_count: number;
  pending_score_count: number;
  pending_report_count: number;
  missing_daily_return_count: number;
  gap_count: number;
  duplicate_date_count: number;
  status_counts: Record<string, number>;
  funds: Array<Record<string, unknown>>;
}
