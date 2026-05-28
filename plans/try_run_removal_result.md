# TRY_RUN 移除与遗留审查结果

## 1. 处理目标

本次处理目标有三项：

1. 删除运行态 `TRY_RUN / try_run` 机制；
2. 保留防异常抓取能力，但不使用多线程或并发抓取；
3. 审查现状代码，确认是否仍存在测试阶段或早期方案遗留产物。

## 2. 已完成的代码调整

### 2.1 删除 TRY_RUN 机制

已从以下运行态链路中移除 `try_run`：

- 后端抓取参数 `CrawlSettings`
- 数据管线 `run_pipeline`
- FastAPI 请求/响应 schema
- API 运行入口 `/api/platform/run`
- 前端运行请求 `app/src/App.jsx`
- CLI 入口 `backend/scripts/run_pipeline.py`
- 报告摘要与平台说明文案

同时移除了 `auto -> remote` 的别名行为，运行态现在只保留 `remote` 数据源。

### 2.2 固定为单线程安全抓取

抓取策略已改为固定安全模式，不再依赖 `try_run` 开关：

- **单线程顺序请求**
- **随机休眠**（`sleep_min` / `sleep_max`）
- **有限页数上限**（当前最多 30 页搜索结果）
- **有限重试**（429 / 5xx / 超时 / 连接异常时有限重试）
- **额外冷却**（重试前增加延迟）
- **评论采样仍为有限上限**

审查结果显示，当前运行态代码中**未发现任何多线程/并发抓取实现**：

- 未发现 `threading`
- 未发现 `concurrent.futures`
- 未发现线程池 / 进程池 / 并发采集入口

### 2.3 清理数据库兼容遗留

已直接迁移 MySQL 表 `analysis_runs`，删除旧列：

- `try_run`
- `local_report_path`

对应的 ORM 模型、仓储层和导出脚本也已同步更新。

## 3. 代码审查结果

### 3.1 已清理的运行态遗留

以下遗留已处理完毕：

- `try_run` 运行参数与报告字段
- `auto` 源别名
- 本地默认报告 / 内置样本残留字段
- 前端对 `try_run` 的传参与提示文案
- 运行手册与 README 中将 `try_run` 视为当前机制的描述

### 3.2 当前仍保留但不影响运行的历史内容

1. `plans/todo_plan.md`
   - 仍包含大量 `try-run` 规划描述；
   - 这是**历史规划文档**，不参与运行，不影响当前功能。

2. `backend/tests/test_pipeline.py`
   - 仍保留 `delete-history-a`、`filter-check`、`build_mock_posts` 等测试专用命名；
   - 这些内容位于**测试目录**，属于正常测试代码，不属于运行时遗留。

### 3.3 本轮审查结论

当前运行态代码中，**未发现仍在生效的测试阶段抓取机制残留**。  
仍可见的 `try-run` 文本只存在于：

- 历史规划文档 `plans/todo_plan.md`
- 测试断言中用于确认“运行结果里已经没有 try_run 字段”

## 4. 验证结果

本轮调整后已完成：

- 后端单元测试通过：`python -m unittest backend.tests.test_pipeline`
- 前端构建通过：`npm run build`

## 5. 建议

如果后续还要继续做“遗留清理”，建议优先处理：

1. 是否保留 `plans/todo_plan.md` 中的旧 try-run 规划描述；
2. 是否需要把 `EXPERIMENT_REPORT.md` 改写为完全基于“固定安全抓取模式”的最新表述；
3. 是否要对 MySQL 中更早的测试批次命名做一次统一整理。
