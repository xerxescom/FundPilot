import { apiClient, deleteJson, getJson, patchJson, postJson, putJson, type RequestOptions } from "./client";
import type {
  AccountPerformance,
  AnalysisStatus,
  AccountSummary,
  Alert,
  AnalyzeResult,
  BatchDetail,
  BatchRetryResult,
  CashEvent,
  DailyBatchResult,
  DataHealth,
  ImportBatch,
  ImportCommitResult,
  ImportPreview,
  ImportPreviewRow,
  ImportRollbackResult,
  TaskBatchInfo,
  FundHoldingStock,
  FundNav,
  Indicator,
  MarketContext,
  PortfolioBuySimulation,
  PortfolioOverview,
  HoldingScreenshotImportResult,
  HoldingScreenshotRecognition,
  ReconcileResult,
  Report,
  Score,
  ScoreSignalSummary,
  ScoreStrategy,
  ScoreTrendRow,
  SyncDiagnostics,
  WatchlistItem,
  Asset,
} from "./types";

export const api = {
  assets: (assetType?: string) => getJson<Asset[]>("/assets", assetType ? { asset_type: assetType } : undefined),
  syncAsset: (code: string, assetType: "stock" | "etf") =>
    postJson<{ asset: Asset; synced_rows: number }>(`/assets/${code}/sync`, { asset_type: assetType }),
  dashboard: () => getJson<unknown>("/dashboard/overview"),
  dashboardToday: () => getJson<unknown>("/dashboard/today"),
  watchlist: (options?: RequestOptions) => getJson<WatchlistItem[]>("/watchlist", undefined, options),
  addWatchlist: (data: Record<string, unknown>) => postJson<WatchlistItem>("/watchlist", data),
  removeWatchlist: (code: string) => deleteJson(`/watchlist/${code}`),
  syncWatchlistNav: () => postJson<Record<string, SyncDiagnostics>>("/watchlist/sync-nav"),
  syncFundNav: (code: string) => postJson<SyncDiagnostics>(`/funds/${code}/sync-nav`),
  analyzeFund: (code: string, generateReport = false) =>
    postJson<AnalyzeResult>(`/funds/${code}/analyze`, undefined, { generate_report: generateReport }),
  analysisStatus: (code: string, options?: RequestOptions) =>
    getJson<unknown>(`/funds/${code}/analysis-status`, undefined, options),
  watchlistAnalysisStatus: (options?: RequestOptions) =>
    getJson<AnalysisStatus[]>("/watchlist/analysis-status", undefined, options),
  nav: (code: string, options?: RequestOptions) => getJson<FundNav[]>(`/funds/${code}/nav`, undefined, options),
  holdingStocks: (code: string, options?: RequestOptions) =>
    getJson<FundHoldingStock[]>(`/funds/${code}/holdings/stocks`, undefined, options),
  syncHoldingStocks: (code: string) => postJson<{ fund_code: string; synced_rows: number }>(`/funds/${code}/holdings/stocks/sync`),
  calcIndicators: (code: string) => postJson<Indicator>(`/funds/${code}/calc-indicators`),
  indicators: (code: string, options?: RequestOptions) =>
    getJson<Indicator>(`/funds/${code}/indicators`, undefined, options),
  calcScore: (code: string) => postJson<Score>(`/funds/${code}/calc-score`),
  score: (code: string, options?: RequestOptions) => getJson<Score>(`/funds/${code}/score`, undefined, options),
  topScores: (limit = 100) => getJson<Score[]>("/recommendations/top", { limit }),
  scoreStrategies: (options?: RequestOptions) => getJson<ScoreStrategy[]>("/scores/strategies", undefined, options),
  scoreSummary: () => getJson<ScoreSignalSummary>("/scores/summary"),
  strategyTopScores: (strategy = "default", limit = 100, options?: RequestOptions) =>
    getJson<Score[]>("/scores/top", { strategy, limit }, options),
  scoreTrend: (code: string, options?: RequestOptions) =>
    getJson<ScoreTrendRow[]>(`/scores/trend/${code}`, undefined, options),
  dataHealth: (options?: RequestOptions) => getJson<DataHealth>("/data/health", undefined, options),
  reconcile: (code: string, options?: RequestOptions) =>
    getJson<ReconcileResult>(`/data/reconcile/${code}`, undefined, options),
  market: (options?: RequestOptions) => getJson<MarketContext[]>("/market/context", undefined, options),
  syncMarket: () => postJson<unknown>("/market/sync"),
  alerts: () => getJson<Alert[]>("/alerts/unread"),
  generateAlerts: () => postJson<Alert[]>("/alerts/generate"),
  updateAlert: (id: number, status: string) => patchJson<Alert>(`/alerts/${id}`, { status }),
  updateAlertsBatch: (ids: number[], status: string) =>
    patchJson<{ updated: number }>("/alerts/batch-status", { ids, status }),
  portfolioOverview: (includeDiagnosis = true, options?: RequestOptions) =>
    getJson<PortfolioOverview>("/portfolio/overview", { include_diagnosis: includeDiagnosis }, options),
  recognizeHoldingScreenshot: async (file: File) => {
    const data = new FormData();
    data.append("file", file);
    const response = await apiClient.post<HoldingScreenshotRecognition>("/portfolio/screenshot/recognize", data);
    return response.data;
  },
  importHoldingScreenshot: (data: { holdings: unknown[]; as_of_date: string }) =>
    postJson<HoldingScreenshotImportResult>("/portfolio/screenshot/import", data),
  portfolioDiagnosis: () => getJson<unknown>("/portfolio/diagnosis"),
  simulatePortfolioBuy: (data: { fund_code: string; amount: number }) =>
    postJson<PortfolioBuySimulation>("/portfolio/simulate-buy", data),
  previewPortfolioImport: async (
    file: File,
    options?: { sourceKind?: string; mappingJson?: string; headerRow?: number; defaultAssetType?: string }
  ) => {
    const data = new FormData();
    data.append("file", file);
    if (options?.sourceKind) data.append("source_kind", options.sourceKind);
    if (options?.mappingJson) data.append("mapping_json", options.mappingJson);
    if (options?.headerRow !== undefined) data.append("header_row", String(options.headerRow));
    if (options?.defaultAssetType) data.append("default_asset_type", options.defaultAssetType);
    const response = await apiClient.post<ImportPreview>("/portfolio/imports/preview", data);
    return response.data;
  },
  commitPortfolioImport: (batchId: number, rows: ImportPreviewRow[]) =>
    postJson<ImportCommitResult>("/portfolio/imports/commit", { batch_id: batchId, rows }),
  rollbackPortfolioImport: (batchId: number, reason?: string) =>
    postJson<ImportRollbackResult>(`/portfolio/imports/${batchId}/rollback`, { reason }),
  portfolioImports: (limit = 20) => getJson<ImportBatch[]>("/portfolio/imports", { limit }),
  portfolioImportDetail: (id: number) => getJson<ImportBatch>(`/portfolio/imports/${id}`),
  cashEvents: (limit = 500) => getJson<CashEvent[]>("/portfolio/cash-events", { limit }),
  addCashEvent: (data: Record<string, unknown>) => postJson<CashEvent>("/portfolio/cash-events", data),
  deleteCashEvent: (id: number) => deleteJson(`/portfolio/cash-events/${id}`),
  accountSummary: (includeReturns = true, options?: RequestOptions) =>
    getJson<AccountSummary>("/portfolio/account/summary", { include_returns: includeReturns }, options),
  accountPerformance: () => getJson<AccountPerformance>("/portfolio/account/performance"),
  portfolioTransactions: () => getJson<unknown[]>("/portfolio/transactions"),
  addTransaction: (data: Record<string, unknown>) => postJson<unknown>("/portfolio/transactions", data),
  deleteTransaction: (id: number) => deleteJson(`/portfolio/transactions/${id}`),
  addPosition: (data: Record<string, unknown>) => postJson<unknown>("/portfolio", data),
  updatePosition: (id: number, data: Record<string, unknown>) => putJson<unknown>(`/portfolio/${id}`, data),
  deletePosition: (id: number) => deleteJson(`/portfolio/${id}`),
  compareFunds: (codes: string[], options?: RequestOptions) =>
    getJson<unknown>("/funds/compare", { codes: codes.join(",") }, options),
  industryOverview: (options?: RequestOptions) =>
    getJson<unknown[]>("/research/industry-overview", undefined, options),
  correlationMatrix: (options?: RequestOptions) =>
    getJson<unknown>("/correlation/matrix", undefined, options),
  correlationPairs: (options?: RequestOptions) =>
    getJson<unknown[]>("/correlation/pairs", undefined, options),
  correlationReturns: (fundA: string, fundB: string) =>
    getJson<unknown[]>("/correlation/returns", { fund_a: fundA, fund_b: fundB }),
  generateCorrelationAlerts: () => postJson<Alert[]>("/correlation/alerts"),
  generateDailyReport: () => postJson<Report>("/reports/daily"),
  generateFundReport: (code: string) => postJson<Report>(`/reports/fund/${code}`),
  latestFundReport: (code: string, options?: RequestOptions) =>
    getJson<Report | null>(`/reports/fund/${code}`, undefined, options),
  latestReport: () => getJson<Report>("/reports/latest"),
  reportHistory: (limit = 50) => getJson<Report[]>("/reports/history", { limit }),
  ollamaStatus: () => getJson<unknown>("/reports/ollama/status"),
  createDailyBatch: () => postJson<DailyBatchResult>("/tasks/batches/daily"),
  taskBatches: (limit = 20) => getJson<TaskBatchInfo[]>("/tasks/batches", { limit }),
  taskBatchDetail: (id: number) => getJson<BatchDetail>(`/tasks/batches/${id}`),
  retryTaskBatch: (id: number, data: { step?: string; asset_type?: string; asset_code?: string; include_global?: boolean }) =>
    postJson<BatchRetryResult>(`/tasks/batches/${id}/retry`, data),
  taskLogs: () => getJson<unknown[]>("/tasks/logs"),
  availableTasks: () =>
    getJson<Array<{ task_name: string; description: string; priority: string; scenario: string }>>("/tasks/available"),
  runTask: (task: string) => postJson<unknown>(`/tasks/run/${task}`),
  enqueueTask: (task: string) => postJson<unknown>(`/tasks/enqueue/${task}`),
};
