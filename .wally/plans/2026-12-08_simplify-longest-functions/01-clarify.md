# 01. Clarify

## Design handoff status

- Status: SKIPPED (design.md)
- Source: `../design.md` (`.wally/plans/design.md`)
- Decision time: 2026-12-08 17:21:50+08:00
- Reason: Detected `.wally/plans/design.md`; upstream multi-repo clarification is distilled in `../design.md`. Task enters `02 Plan` directly. Delete `.wally/plans/design.md` before `git commit` in `06 Commit`.

## Goals and success criteria

- 目标：精简 `src/octop_harness/agent.py:1556` 的 `HarnessAgent._build_middleware`（约 172 行），按配置分组抽取**私有 helper**，主函数只保留声明式装配顺序。
- 严格不改变中间件链的执行顺序、中间件类名、函数签名、返回结构（`list[Any]`）与现有副作用（`self._context_usage_mw` 赋值、bootstrap `insert(0)`）。
- 复用已有 `_build_tool_search_middleware` 与 `_build_bootstrap_middleware`，不重复造 helper；不改公开 API、配置、文档产物，不引入新运行依赖。
- 验收：拆分后单函数行数明显下降；`tests/test_agent.py`（含 `test_client_tool_search_runs_after_user_middleware_before_tool_order` 顺序断言）、`tests/test_deepagents_stack.py`、`tests/test_tool_order_middleware.py` 及相关中间件测试全通过；`make all`（format/lint/typecheck/test）通过。

## Scope, constraints, and dependencies

- 单仓范围：仅 `octop-harness`（分支 `refactor/simplify-longest-functions`），只改 `agent.py` 及必要的任务内 IT 用例文件，不改其他源码、配置或文档产物。
- 明确不做：`design.md` 中列出的其他超长函数（`core.py create_atom`、`application/runtime.py _extract_impl` 等）、octop-memory 侧 `reconcile_manual_documents`、公开 API / 配置 / 中间件类名 / 装配顺序调整。
- 顺序契约来源：`_build_middleware` 的 docstring 声明顺序（bootstrap front-loaded → router → model_settings → session_header → skill_filter → mcp_tool_error → tool_guard → filesystem_guard → mcp_tools → retry → pii → media_offload → checkpoint_ts → memory → user middleware → team → conversation_mode → tools_filter → decision → tool search → task tool ordering → refusal passthrough → context_usage），以及 `tests/test_agent.py:294` 的顺序断言；deepagents 升级会重排，故抽取 helper 不得隐式调整 append 顺序。
- 局部惰性导入（`ToolGuardMiddleware` / `FilesystemGuardMiddleware` / `PeerAgentMiddleware` / `ConversationModeMiddleware` / `decision_active` / `DecisionMiddleware`）必须留在对应 helper 内，符合 `AGENTS.md` §7 严格惰性导入约束。
- 调用链：`HarnessAgent.__init__` → `_build_graph` 前置的 `_build_middleware`（`agent.py:1379`，与 `DeepAgentsMemoryMiddleware`、可选 `TodoListMiddleware` 组合）→ `deepagents.create_deep_agent`。两仓无跨仓接口改动，无同步发布顺序要求。

## Questions and decisions

- 分支已由上游绑定为 `refactor/simplify-longest-functions`，无需再询问。
- 需求澄清关键点已由 `../design.md` 承接（设计方案、验收标准、风险与约束），本阶段按 SOP 跳过并在 `02 Plan` 中核对落地；无待用户补充的业务输入。
- 核对结果：`design.md` 的分组方案与当前源码一致——基础链 5 项、可选链 6 项、记忆与用户/团队链 6 类、决策与尾部链 5 项，末尾 bootstrap 插首位；现有 helper `_build_tool_search_middleware` / `_build_bootstrap_middleware` 已存在，可直接复用。

## Defect / performance inputs (when applicable)

- 本任务为等价重构，非缺陷/性能任务；无失败复现与 A/B 基线要求。等价性以「顺序断言 + 相关测试 + 全量质量门禁」为判据。

## Completion conclusion

- 目标可验证，关键业务问题（范围、顺序契约、复用边界、验收命令）均已在 `../design.md` 与源码中确认；未验证边界为「未实际执行测试」，将在 03/04/05 阶段补齐证据。

## Knowledge evidence

- 实际读取：`../design.md`、`AGENTS.md`、`src/octop_harness/agent.py`（imports、`__init__` 装配段、`_build_middleware` 全文及相邻 helper）、`tests/test_agent.py:294`、`00-overview.md`、`execution.json`、`.wally/core/entry.md`、`.wally/core/workflow.md`、`.wally/stages/02-plan/{README.md,standard.md}`、`.wally/docs/INDEX.md`、`.wally/project.md`。
- 源码核对：`_build_middleware` 起于 `agent.py:1556`、止于 `1727`，调用点 `agent.py:1379`；docstring 顺序与 design.md 分组一致。
- 知识库影响：仅内部结构拆分，不改变架构/API/测试约定，`.wally/docs/` 现有页面无需更新；`03 Implement` 阶段按实际 diff 复核。
