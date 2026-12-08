# 02. Plan

## Design and change scope

- **需求依据**：`../design.md`「设计方案 → octop-harness」与「验收标准」；本阶段已逐行核对 `src/octop_harness/agent.py:1556-1727` 及调用点 `agent.py:1379`。
- **唯一业务源码改动**：`src/octop_harness/agent.py`，把 `_build_middleware` 内部按配置分组抽成同一类内的私有 helper，主函数只做编排；不改签名、不改 docstring 声明的顺序、不改返回值、不增删中间件、不调整局部惰性导入位置。
- **分组方案（严格保持 docstring 声明顺序）**：
  1. `_build_base_middleware() -> list[Any]`：ModelRouter / ModelSettings / SessionHeader / SkillFilter(config=cfg) / McpToolError。
  2. `_build_optional_middleware() -> list[Any]`：cfg.tool_guard_enabled → ToolGuard；FilesystemGuard（始终 append，`fs_permissions` 由 `spec_supports_execution` + `self._peek_backend_mount()` 决定，含 `manual_documents_locked`）；cfg.mcp_server_configs → MCPToolMiddleware；cfg.model_retry_enabled → ModelRetry；cfg.pii_enabled → PII（`surfaces = set(cfg.pii_surfaces)`）；cfg.media_offload_enabled → MediaOffload。
  3. `_build_context_middleware() -> list[Any]`：CheckpointTs、memory runtime `build_middleware()`（None 时不 append）、`cfg.middleware` extend、Peer（`cfg.team_enabled and self._team_manager is not None`）、ConversationMode、ToolsFilter。
  4. `_build_decision_and_tail_middleware() -> list[Any]`：Decision（`decision_active`）、`self._build_tool_search_middleware()`（None 时不 append）、TaskToolLast（`cfg.task_tool_last`）、RefusalPassthrough、`self._context_usage_mw = ContextUsageMiddleware(...)` 并 append。
  5. 主函数：`chain = [*self._build_base_middleware(), *self._build_optional_middleware(), *self._build_context_middleware(), *self._build_decision_and_tail_middleware()]`；随后 `bootstrap = self._build_bootstrap_middleware()`，非空则 `chain.insert(0, bootstrap)`；`return chain`。
- **复用边界**：直接复用现有 `_build_tool_search_middleware`（`agent.py:1729`）与 `_build_bootstrap_middleware`（`agent.py:1749`），不新增同义 helper；不把 `_build_acp_tools` / `_build_tools` / `_build_graph` 等无关函数纳入拆分。
- **注释归属**：各段既有解释顺序/副作用原因的注释随代码块一起迁入对应 helper，主函数只保留顺序声明 docstring；不借机改写无关注释或格式。
- **风险等级**：Medium（核心装配链、顺序为行为契约），但为纯内部等价重构，无外部协议/数据变化、无新增依赖。

## Call chains and compatibility

- 调用链：`HarnessAgent.__init__` → `agent.py:1370` 组装 `middleware = [DeepAgentsMemoryMiddleware(...), *self._build_middleware()]` → 可选 `TodoListMiddleware` 前插 → `self._build_graph(...)` → `deepagents.create_deep_agent`。helper 只在 `_build_middleware` 内被调用，调用顺序即 append 顺序，不改变 `_build_graph` 收到的列表内容。
- 状态与副作用：
  - `self._context_usage_mw` 必须在 tail helper 中于 append 前赋值（供 `_wrap_graph` / context usage 读取），且只赋值一次；抽取不得提前或延后到 bootstrap 之后。
  - `self._peek_backend_mount()` 与 `_memory_runtime.build_middleware()`、`_team_manager`、`_workspace`、`_mcp_tool_name_set`、`_default_max_input_tokens()` 的读取时机保持在同一分组内，不跨组重排。
  - 局部 `from ... import`（ToolGuard / FilesystemGuard / PeerAgentMiddleware / ConversationModeMiddleware / decision_active / DecisionMiddleware）保留惰性语义，避免模块顶层引入可选依赖。
- 兼容性：函数签名 `() -> list[Any]`、返回列表元素与顺序、中间件类名、cfg 字段读取、`cfg.middleware` 的 extend、bootstrap 的 `insert(0)` 全部不变；无配置/序列化/协议/数据格式改动，两仓无同步发布顺序要求。
- 回滚：`git diff` 复核后按需回退 `src/octop_harness/agent.py` 单文件改动（不得丢弃用户其他在途工作）；验证命令回到 `make all` 与下列测试集合。

## UT design

- 本任务为等价重构，不新增生产行为，故**不新增失败型单测**；以现有顺序断言与相关测试作为 Red→Green→Refactor 的等价性证据（重构前后同一断言均通过，重构后继续保持通过）。
- 分组用例清单（命令：`.venv/bin/python -m pytest -q <path>` 或 `make test`）：
  - UT-01 `tests/test_agent.py`（重点 `test_client_tool_search_runs_after_user_middleware_before_tool_order`，`test_agent.py:294`：断言 `custom_index < search_index < task_index < refusal_index < context_index`；覆盖 cfg.middleware、tool search、TaskToolLast、Refusal、ContextUsage 相对顺序）。
  - UT-02 `tests/test_deepagents_stack.py`（deepagents 升级重排行为、中间件堆叠兼容性）。
  - UT-03 `tests/test_tool_order_middleware.py`（`TaskToolLastMiddleware` / `move_tools_to_end` 顺序工具）。
  - UT-04 相关中间件测试：`tests/test_bootstrap_middleware.py`、`tests/test_client_tool_search_middleware.py`、`tests/test_conversation_mode_middleware.py`、`tests/test_decision_middleware.py`、`tests/test_media_offload_middleware.py`、`tests/test_memory_middleware.py`、`tests/test_model_retry_middleware.py`、`tests/test_model_settings_middleware.py`、`tests/test_native_tool_search_middleware.py`、`tests/test_peer_middleware.py`、`tests/test_tool_guard_middleware.py`。
  - UT-05 质量门禁 `make all`（= format + lint + typecheck + test；`mypy --strict`、ruff 120 列、pytest 覆盖率）；增量覆盖率以拆分后 helper 中被现有测试覆盖的分支为准，缺失分支如实记录为未验证。
- 断言边界：正/负/边界由现有测试覆盖（可选配置开关开/关、None 返回值、bootstrap 有/无），无需为纯结构拆分新增 mock 或 Unicode 用例。

## IT design (six-step workflow)

- 执行配置：`execution.json` → `it.command = make test`，`it.guide = ""`，`readiness = ready`；`success_criteria` = `make test` 通过且 CI quality job（make lint / make typecheck / make test）在 Python 3.12 绿色。
- 环境：仓库本地 `.venv`（`uv sync --group dev`），无外部服务/网络（测试全部 mock 第三方 SDK，符合 `AGENTS.md` §9）；数据隔离用 `tmp_path`，无凭据与持久数据准备。
- 声明式/脚本化用例落盘（05 IT 阶段必须把下列文字场景转为可执行用例文件并校验、执行）：
  - 用例文件：本任务 `cases/middleware_chain_it.json`（case ID / 命令 / 断言清单）+ `cases/test_middleware_chain_order.py`（可执行 pytest 脚本，patch `deepagents.create_deep_agent` 捕获 `captured["middleware"]`，断言类型名序列）。
  - IT-01 默认配置全链顺序：构造 `HarnessAgentConfig` 默认项，断言基础链 5 项相对顺序与尾部 `RefusalPassthroughMiddleware < ContextUsageMiddleware`；`self._context_usage_mw` 为尾链末项。
  - IT-02 全可选链开启：开启 tool_guard / model_retry / pii / media_offload / mcp_server_configs / task_tool_last / deferred_tools / team / decision，断言 `ToolGuardMiddleware < FilesystemGuardMiddleware < ... < MediaOffloadMiddleware < CheckpointTsMiddleware < ConversationModeMiddleware < ToolsFilterMiddleware < DecisionMiddleware < ToolSearchMiddleware < TaskToolLastMiddleware < RefusalPassthroughMiddleware < ContextUsageMiddleware`。
  - IT-03 bootstrap front-loaded：`bootstrap_enabled` 且未完成时，断言 `BootstrapMiddleware` 位于 index 0，且其余链顺序不被破坏。
  - 执行命令：`.venv/bin/python -m pytest -q .wally/plans/2026-12-08_simplify-longest-functions/cases/test_middleware_chain_order.py` 与 `make test`；校验用例文件格式后执行，逐例记录 PASS/FAIL 与实际输出。
  - 沉淀：按 `cases/README.md` 在 `05-it.md` 记录 `retained:`（任务私有 `cases/`，不提升进 `tests/regression/`，避免扩大源码改动范围）；若用例被判定需长期复用则记录 `promoted:` 到 `tests/regression/test_*.py`。
- 缺陷 A/B：非缺陷/性能任务，不适用；等价性以「重构前基线顺序 + 重构后同断言」体现。

## Risks and completion conclusion

- 主要风险：抽取 helper 时隐式改变 append 顺序或把局部导入提升到模块顶层；缓解方式为分组边界严格对应 docstring、helper 返回 `list[Any]` 由主函数按固定次序展开、导入随代码块迁移，并以 IT-01/02/03 与 UT-01 顺序断言兜底。
- 次要风险：`self._context_usage_mw` 赋值时机、bootstrap `insert(0)` 时机被误移；以 IT-01/03 断言兜底。
- 未覆盖边界：真实 LLM / 真实 MCP 服务 / 真实后端挂载的组合运行（项目测试规范以 mock 为准，不作为本次验收范围）；增量分支覆盖率若无报告则如实记为未验证。
- 完成结论：方案基于实际源码、现有测试与 `../design.md` 契约；测试先于实现设计（复用现有断言 + 落盘 IT 用例），可在 03 Implement 执行。

## Knowledge evidence

- 实际读取：`../design.md`、`AGENTS.md`、`src/octop_harness/agent.py`（`1-130` imports、`1360-1395` 装配、`1520-1760` `_build_middleware` 及相邻 helper）、`tests/test_agent.py:280-320`、`.wally/docs/INDEX.md`、`.wally/docs/unittest/unittest.md`、`.wally/docs/integration_test/integration_test.md`、`.wally/project.md`、`execution.json`、`cases/README.md`、`.wally/core/{entry.md,workflow.md}`、`.wally/stages/02-plan/{README.md,standard.md}`、`.wally/stages/03-implement/README.md`、`.wally/stages/05-it/{README.md,standard.md}`、`.wally/config.json`（经 `execution.json` 承接）。
- 受影响知识页：`.wally/docs/overview/system-architecture.md` 与 `unittest/unittest.md` 描述的是分层与测试约定，本次仅内部结构拆分，判定无需更新；`03 Implement` 按实际 diff 复核并在 `03-implement.md` 记录 no-update 理由。
