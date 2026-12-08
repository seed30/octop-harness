# 03. Implement

## Project rules

- 已读取并遵循：`.wally/stages/03-implement/README.md`、`.wally/stages/03-implement/standard.md`（占位模板，无额外要求）、`.wally/stages/03-implement/skills/incremental-review/SKILL.md`、`.wally/core/{entry.md,workflow.md}`、`AGENTS.md`、`.wally/project.md`。
- 约束应用：Red→Green→Refactor 以等价重构方式记录；增量覆盖率按 `.wally/project.md` 默认阈值评估；Docs 按实际 diff 判定；增量 CR 按 SKILL.md 清单执行；惰性导入保留在函数内（`AGENTS.md` §7）；仅改动 `agent.py`（外科式编辑，`AGENTS.md` §1）。
- 与 Core 无冲突；`standard.md` 的 `<!-- wally:standards:instructions:start/end -->` 区间为空，无项目级附加要求。
- Pre-Check：`python3 .wally/scripts/sop_context.py --checkpoint implement` → `SOP checkpoint ready ...`，EXIT=0。

## Actual changes and Plan deviations

- 唯一业务源码改动：`src/octop_harness/agent.py`，`git diff --stat` = `1 file changed, 29 insertions(+), 7 deletions(-)`。
- 主函数 `_build_middleware`（`agent.py:1556`）改为按固定次序展开 4 个 helper 的列表解包，末尾保留 `bootstrap = self._build_bootstrap_middleware()` 与 `chain.insert(0, bootstrap)`；docstring 顺序声明一字未改。
- 新增 4 个私有 helper：`_build_base_middleware`（`agent.py:1590`）、`_build_optional_middleware`（`1600`）、`_build_context_middleware`（`1677`）、`_build_decision_and_tail_middleware`（`1710`）；均返回 `list[Any]`，内部 append 次序与原函数逐块一致。
- 局部惰性导入（ToolGuard / FilesystemGuard / PeerAgentMiddleware / ConversationModeMiddleware / decision_active / DecisionMiddleware）随代码块迁入对应 helper；所有解释顺序与副作用的注释随行迁移。
- 复用现有 `_build_tool_search_middleware` 与 `_build_bootstrap_middleware`，未新增同义 helper；`self._context_usage_mw` 赋值仍在 tail helper 内、append 之前。
- 与 `02-plan.md` 无偏差；主函数由 172 行降至约 18 行，最长 helper 约 77 行。

## Red → Green → Refactor

- 本任务为等价内部重构（无新生产行为），按 `02-plan.md` 的 UT 设计不新增失败型单测；以「重构前基线断言 → 重构后同一断言」作为等价性 Red/Green 证据，不虚构 Red 失败。
- 重构前基线（拆分前 `HEAD`）：`uv run python -m pytest -q tests/test_agent.py tests/test_deepagents_stack.py tests/test_tool_order_middleware.py` → `82 passed in 6.70s`，EXIT=0。
- 重构后（同一断言 + UT-04 相关中间件测试）：`uv run python -m pytest -q tests/test_agent.py tests/test_deepagents_stack.py tests/test_tool_order_middleware.py tests/test_bootstrap_middleware.py tests/test_client_tool_search_middleware.py tests/test_conversation_mode_middleware.py tests/test_decision_middleware.py tests/test_media_offload_middleware.py tests/test_memory_middleware.py tests/test_model_retry_middleware.py tests/test_model_settings_middleware.py tests/test_native_tool_search_middleware.py tests/test_peer_middleware.py tests/test_tool_guard_middleware.py` → `293 passed in 11.27s`，EXIT=0。
- 全量回归 + 覆盖率：`uv run pytest -q --cov=octop_harness --cov-report=term-missing` → `2107 passed, 36 skipped in 107.88s`，EXIT=0。
- 顺序等价对比（自测脚本，`uv run python - <<'PY'`，以 `git show HEAD:src/octop_harness/agent.py` 加载基线模块并与当前模块分别构造 agent、patch `deepagents.create_deep_agent` 捕获 `captured["middleware"]`，比较类型名序列与 `_context_usage_mw` 是否存在）：
  - `[default] equal=True count=19 ctx_tail=True/True`
  - `[optional_all] equal=True count=21 ctx_tail=True/True`（tool_guard / model_retry / pii / media_offload / mcp_server_configs / deferred_tools）
  - `[team_decision_tools] equal=True count=21 ctx_tail=True/True`（task_tool_last / deferred_tools / cfg.middleware）
  - `[bootstrap] equal=True count=20 ctx_tail=True/True`
  - `ALL_EQUAL= True`，EXIT=0。
- 质量门禁：`uv run ruff check src tests` → `All checks passed!`；`uv run ruff format --check src tests` → `377 files already formatted`；`uv run mypy src` → `Success: no issues found in 206 source files`。

## UT and incremental coverage

- 代码分类：核心装配逻辑（内部 helper），无新增外部 API、无数据库/网络/并发/重试边界。
- 增量覆盖（`uv run pytest -q --cov=octop_harness --cov-report=term-missing`，`src/octop_harness/agent.py` 行 `981/173/296/42` → 语句覆盖 79%）：新增/修改区 `1556-1749` 内**无缺失语句行**，仅分支 `1738->1741`（`if cfg.task_tool_last:` 的 False 分支）被报告为未覆盖；增量语句覆盖 100%，增量分支覆盖除该可选开关分支外全覆盖，高于 `.wally/project.md` 核心逻辑 90%/80% 阈值。
- 未覆盖边界如实记录：`task_tool_last=False` 分支由 05 IT 的用例补测；其它缺失行均为本次未改动的既有代码。
- 回归结果：上述 293 项相关测试 + 全量 2107 通过、36 跳过（跳过项为既有环境/平台条件跳过，非本次改动引入）。

## Defect regression (when applicable)

- 非缺陷/性能任务，无缺陷断言与 A/B 基线要求；等价性证据见「Red → Green → Refactor」的基线/重构后顺序对比。

## Docs

- 权威文档核对：`.wally/docs/INDEX.md`、`.wally/docs/overview/system-architecture.md`、`.wally/docs/unittest/unittest.md`、`.wally/docs/integration_test/integration_test.md`、`AGENTS.md`、`CHANGELOG.md`。
- 本次仅内部结构拆分，未改变分层、公开 API、配置、命令、测试约定或用户可见行为，判定上述页面与 CHANGELOG 均无需更新（`AGENTS.md` §12：用户可见公开行为变化才记 CHANGELOG）。
- 源码↔文档映射：`agent.py` 装配逻辑 ↔ `.wally/docs/overview/system-architecture.md`（运行时装配分层），语义未变，故 no-update；已记录理由。

## Incremental CR

- 按 `.wally/stages/03-implement/skills/incremental-review/SKILL.md` 对 `git diff` 逐项复核（安全 P0/P1、正确性与边界、可测性与增量覆盖、兼容性与文档）。
- P0/P1 发现：无。
- 复核要点：①局部惰性导入未提升到顶层（AGENTS.md §7）；②`cfg` 读取、`_peek_backend_mount()` / `_memory_runtime.build_middleware()` / `_team_manager` / `_workspace` 调用时机未跨组重排；③`self._context_usage_mw` 赋值仍在 `RefusalPassthroughMiddleware` 之后、`bootstrap.insert(0)` 之前；④顺序契约由 4 组配置下的基线/重构后序列对比与 `tests/test_agent.py:294` 断言双重验证；⑤无重复逻辑、无无关编辑、无硬编码凭据/内部域名、无 SQL/转义场景。
- P2/P3：无功能性发现；未覆盖分支 `1738->1741` 已在「UT and incremental coverage」披露，留待 05 IT 用例补测。

## Completion conclusion

- 通过：Red→Green→Refactor 等价性证据、增量覆盖率（高于阈值且如实披露 1 个未覆盖分支）、Docs no-update 判定与理由、增量 CR（无 P0/P1）、全部相关测试与 `ruff`/`mypy` 门禁。
- 不适用：缺陷回归、新增失败型单测（纯等价重构）。
- 验证命令与退出码均已在上文列出，无失败项；可进入 04 Build。

## Knowledge evidence

- 实际读取：`01-clarify.md`、`02-plan.md`、`../design.md`、`AGENTS.md`、`src/octop_harness/agent.py`（改动前后、`1-130`、`1360-1395`）、`tests/test_agent.py`、`tests/conftest.py`、`pyproject.toml`、`Makefile`、`.wally/core/`、`.wally/stages/03-implement/`、`.wally/docs/INDEX.md` 及其索引页、`execution.json`。
- 源码核对：所有 helper 均为 `HarnessAgent` 私有方法，无外部引用；`git diff` 仅涉及 `agent.py`。
- 知识库影响：无更新（理由见 Docs）；05 IT 与 06 Commit 阶段按实际 diff 复核。
