# FundPilot

FundPilot 是一个本地单用户投资驾驶舱。它用 AKShare/Eastmoney 采集基金、股票、ETF 与市场数据，用 PostgreSQL 保存行情、指标、评分、持仓、预警和报告，用 FastAPI 提供结构化接口，用 Vue 3 构建日常使用的前端工作台，并用 Ollama、DeepSeek 或规则兜底生成谨慎的 AI 简报。

## 核心能力

- 今日驾驶舱：聚合数据健康、待办事项、关键风险、未读预警、市场背景和最新日报。
- 自选基金管理：添加、移除、同步单只或全部自选基金，并展示分析状态。
- 基金分析：净值、回撤、日涨跌幅、收益率、波动率、夏普比率、胜率和评分；基金解释由 AI 单独生成，避免拖慢快速分析。
- 统一持仓管理：股票、基金和 ETF 共用交易账本，支持买入、卖出、申购、赎回、红利再投、拆分、期初持仓，自动汇总成本并记录已实现盈亏。
- 券商 CSV 导入：支持中信证券成交明细与资金流水（UTF-8/GBK），自动识别列映射，导入前逐行预览（可导入/重复/疑似重复/错误），重复导入自动跳过并有批次追溯；已入账批次可**整批回滚**（删除该批流水、确定性重建持仓），回滚后同一文件可重新导入。
- 现金与账户收益：出入金、分红、利息、费用、期初现金事件；现金余额与账户资产按需推导，展示净投入、累计盈亏、收益率与账户资产曲线，并核对"累计盈亏 = 已实现 + 未实现 + 其他收益"恒等式；另提供 **TWR（时间加权）与 XIRR（资金加权）** 口径剔除出入金时点影响。
- 基准对比：账户 TWR 曲线对比沪深300（可用 `BENCHMARK_INDEX_CODE` 换基准），输出超额收益、年化、最大回撤、Beta/Alpha 与相关性。
- 股票/ETF 行情：可从持仓页同步 A 股股票或 ETF 日线，和基金净值一起计算组合市值与回撤。
- 每日更新批次：一键"更新今日数据"，按依赖推进（行情 → 质量 → 指标 → 评分 → 预警 → 报告），独立 worker 带租约与心跳，中断可恢复，暂未发布与真正失败分开显示。
- 风险提醒：大跌、回撤、评分下降、持仓集中和高相关重复配置。
- AI 简报：基于结构化数据生成每日复盘，失败时使用规则兜底。
- 任务中心：前台或后台触发同步、指标、评分、预警、市场数据和日报任务。

## 技术架构

```mermaid
flowchart LR
    Vue["Vue 3 + TypeScript + Element Plus + ECharts"] --> API["FastAPI /api/v1"]
    API --> Services["业务服务 app/services"]
    Services --> DB[("PostgreSQL")]
    Services --> DataSources["AKShare / Eastmoney"]
    Services --> AI["Ollama / DeepSeek"]
    Jobs["APScheduler 可选定时任务"] --> Services
    Scripts["scripts 手动任务"] --> Services
```

- 前端：`frontend/`，Vue 3 + TypeScript + Vite + Element Plus + ECharts。
- 后端 API：`app/api/v1`，负责给 Vue 提供稳定接口。
- 业务服务：`app/services`，集中处理同步、指标、评分、组合、预警、相关性和报告逻辑。
- 数据源：`app/data_source`，封装 AKShare 和 Eastmoney。
- 数据库：SQLAlchemy ORM + Alembic 迁移。
- 任务：当前支持手动任务和 APScheduler；后续路线见 [功能路线图](docs/feature_roadmap.md)。

## 项目结构

```text
FundPilot/
├── app/                 # FastAPI 后端、业务服务、数据库模型
├── frontend/            # Vue 3 前端工作台
├── alembic/             # 数据库迁移
├── docs/                # 架构、数据库、评分、AI 安全和路线说明
├── scripts/             # 手动任务入口
├── tests/               # 后端服务和 API 契约测试
├── docker-compose.yml
├── Dockerfile
└── pyproject.toml
```

## 本地启动

```bash
uv sync
copy .env.example .env
docker compose up -d postgres
uv run alembic upgrade head
uv run uvicorn app.main:app --reload --port 8000
```

批次 worker（"更新今日数据"的执行进程，单独终端常驻；`--once` 只处理一个步骤项）：

```bash
uv run python -m app.worker
```

启动 Vue 前端：

```bash
cd frontend
npm install
npm run dev
```

访问地址：

- FastAPI: http://127.0.0.1:8000
- 存活/就绪探针: http://127.0.0.1:8000/livez、http://127.0.0.1:8000/readyz（就绪探针会核对数据库迁移版本）
- API docs: http://127.0.0.1:8000/docs
- Vue: http://127.0.0.1:5173

Docker 部署使用独立配置，见 [Docker 配置说明](docs/docker_config.md)。

## 常用配置

```env
APP_ENV=dev
DATABASE_URL=postgresql+psycopg2://postgres:postgres@localhost:5432/fund_watcher
BACKEND_PORT=8000
FRONTEND_PORT=5173
SYNC_NAV_CRON=18:00
ENABLE_SCHEDULER=false
AUTO_CREATE_TABLES=true
OLLAMA_MODEL=qwen3:14b
OLLAMA_TIMEOUT=180
AI_PROVIDER=ollama
DEEPSEEK_API_KEY=
DEEPSEEK_MODEL=deepseek-v4-flash
BENCHMARK_INDEX_CODE=sh000300
LOG_LEVEL=INFO
LOG_JSON=false
WORKER_METRICS_PORT=0
```

启用在线 DeepSeek 后，将 `AI_PROVIDER=deepseek`，并在本地 `.env` 配置 `DEEPSEEK_API_KEY`。密钥只应保存在后端环境变量中，不要提交到 Git 或浏览器代码。

`ENABLE_SCHEDULER=false` 默认不自动跑定时任务，避免本地启动后立刻拉取外部数据。`AUTO_CREATE_TABLES=true` 仅用于开发期快速启动，正式路径建议执行 Alembic 迁移。

`BENCHMARK_INDEX_CODE` 是账户基准对比使用的指数（默认 `sh000300` 沪深300，需先在市场页同步该指数行情）。`LOG_LEVEL` 控制日志级别，`LOG_JSON=true` 输出 JSON 行便于采集。`WORKER_METRICS_PORT` 默认 0（关闭）——worker 的进程内计数只在需要时暴露（compose 内网固定用 9101，不映射到宿主机）。

## 开发校验

后端（建议 Python **3.13**，与 Docker 镜像和 CI 一致；`uv venv --python 3.13`。3.14 目前有已知的 httptools 兼容问题，Playwright 配置里已用 `--http h11` 绕行）：

```bash
.venv\Scripts\python -m pytest
.venv\Scripts\python -m pytest --cov=app --cov-report=term-missing   # 与 CI 一致（报告，不设阈值）
.venv\Scripts\ruff.exe check .
```

前端：

```bash
cd frontend
npm.cmd run typecheck
npm.cmd run build
npm.cmd run test:e2e    # Playwright，自动起 SQLite 临时库的后端与前端
```

PostgreSQL 集成校验（需要可连接的 PostgreSQL；设置维护库地址后运行）：

```bash
set FUNDPILOT_TEST_POSTGRES_URL=postgresql+psycopg2://postgres:postgres@localhost:5432/postgres
.venv\Scripts\python scripts\verify_migrations.py   # 全新库/旧库升级/降级幂等，临时库自动清理
.venv\Scripts\python -m pytest -m postgres -q        # 迁移后库上的账本与任务结果链路
```

推送与 PR 由 `.github/workflows/ci.yml` 覆盖：后端测试与 ruff、前端构建、PostgreSQL 迁移矩阵与集成测试、浏览器端到端测试。

## 性能基线

临时库上可复现的性能探针（`FUNDPILOT_PERF=1` + 库名含 `perf` 双重守卫）：

```bash
# 造合成数据（30 只基金 + 10 只股票 + 25 个持仓）
FUNDPILOT_PERF=1 DATABASE_URL=postgresql+psycopg2://postgres:postgres@localhost:5432/fundpilot_perf   python scripts/seed_perf_data.py
# 只读探针：打印耗时与 SQL 条数，--check 会按查询预算判定
DATABASE_URL=postgresql+psycopg2://postgres:postgres@localhost:5432/fundpilot_perf   python scripts/perf_probe.py --check
```

查询预算（回归测试 `tests/test_query_budget.py` 同步固化了主要几项）：组合页单次加载 ≤ 80 条、`/dashboard/today` ≤ 60 条、数据健康 ≤ 10 条、评分排行 ≤ 30 条。

## 升级与发布

本地/服务器（uv 流程）：

1. 备份数据库：`.venv\Scripts\python scripts\backup_database.py`（输出到 `backups/`，含 SHA256）。
2. 安装依赖：`uv sync --frozen`；前端 `npm ci`。
3. 前端构建：`cd frontend && npm run build`（产物在 `frontend/dist/`）。
4. 执行迁移（与服务启动分开）：`alembic upgrade head`；`GET /readyz` 会核对数据库版本是否为 head。
5. 启动后端、worker（`python -m app.worker`）与前端；开发环境 `AUTO_CREATE_TABLES=true` 会自动补附加列，正式环境应关闭并由步骤 4 负责。
6. 存量手工/截图持仓如需变成显式期初账本事件：先 `python scripts/backfill_opening_holdings.py` 预览，确认后 `--apply --yes`。
7. 升级后补齐股票/ETF 的不复权收盘价（估值口径）：先 `python scripts/backfill_raw_prices.py` 预览（关注 raw≠close 行数与上游缺失），确认后 `--apply --yes`。

Docker Compose（postgres → migrate → backend/worker → frontend，端口默认只绑定 127.0.0.1）：

```bash
copy .env.docker.example .env.docker     # 填写密钥
docker compose --env-file .env.docker up -d --build
docker compose --env-file .env.docker logs worker --tail 20
docker compose --env-file .env.docker --profile backup up -d backup   # 可选：定时备份 sidecar
```

## 备份与恢复演练

```bash
python scripts/backup_database.py                                   # 备份（Docker 内的 pg_dump）
python scripts/backup_database.py --keep 14                         # 备份成功后只保留最近 14 份
python scripts/restore_database.py backups/fund_watcher_<时间戳>.dump   # 默认恢复到 <库名>_restore_test 并核对
```

恢复脚本默认**不会**覆盖当前库；会逐项核对关键表行数与持仓份额/成本合计，输出对平表并以退出码表示结果（`--keep-target` 可保留恢复库人工检查）。建议在每次升级前做一次演练并记录核对结果。

定时备份放在宿主机（后端镜像不含 `pg_dump`，脚本默认经 `docker exec` 调用 postgres 容器）：

```bash
# Linux cron：每天 03:15
15 3 * * * cd /opt/FundPilot && .venv/bin/python scripts/backup_database.py --keep 14 >> backups/backup.log 2>&1

# Windows 任务计划
schtasks /Create /SC DAILY /TN FundPilotBackup /ST 03:15 ^
  /TR "E:\codeX-worksapce\FundPilot\.venv\Scripts\python.exe E:\codeX-worksapce\FundPilot\scripts\backup_database.py --keep 14"
```

## 可观测性

- `GET /metrics`（Prometheus 文本格式，仅本机可达、不经 nginx 反代）：HTTP 请求数与耗时（按路由模板打标）、任务运行、批次步骤项结果、数据源请求成败，以及查库得到的批次状态 Gauge。
- 日志级别与格式由 `LOG_LEVEL` / `LOG_JSON` 控制；worker 可用 `python -m app.worker --healthcheck` 自检数据库连通性。
- compose 中 backend 健康检查走 `/readyz`（含数据库与迁移版本），worker 走 `--healthcheck`，frontend 走 nginx 探活。

## 产品边界

FundPilot 只做数据监控、规则评分、风险提示和解释性总结，不保证收益，不提供直接买入、卖出或重仓建议。免费数据源可能存在延迟、字段变化或不可用，生产使用前应增加多数据源兜底、日志监控和数据校验。
