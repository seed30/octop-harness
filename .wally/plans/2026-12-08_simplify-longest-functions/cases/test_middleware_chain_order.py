"""Executable IT cases for the middleware chain declaration order.

Converted from ``02-plan.md`` § IT design (see ``middleware_chain_it.json``).
Runs standalone with ``pytest``; third-party boundaries are mocked, no network.
"""

from __future__ import annotations

import contextlib
from pathlib import Path
from typing import Any
from unittest.mock import MagicMock, patch

import pytest

from octop_harness.agent import HarnessAgent
from octop_harness.config import HarnessAgentConfig, ModelConfig, ProviderConfig

BASE_CHAIN = [
    "ModelRouterMiddleware",
    "ModelSettingsMiddleware",
    "SessionHeaderMiddleware",
    "SkillFilterMiddleware",
    "McpToolErrorMiddleware",
]

OPTIONAL_TAIL_CHAIN = [
    "ToolGuardMiddleware",
    "FilesystemGuardMiddleware",
    "MCPToolMiddleware",
    "ModelRetryMiddleware",
    "PIIMiddleware",
    "MediaOffloadMiddleware",
    "CheckpointTsMiddleware",
    "ConversationModeMiddleware",
    "ToolsFilterMiddleware",
    "ToolSearchMiddleware",
    "TaskToolLastMiddleware",
    "RefusalPassthroughMiddleware",
    "ContextUsageMiddleware",
]


@pytest.fixture(autouse=True)
def _isolate_home(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    home = tmp_path / "isolated_home"
    home.mkdir()
    monkeypatch.setenv("HOME", str(home))
    monkeypatch.setattr(Path, "home", classmethod(lambda cls: home))
    monkeypatch.setattr("octop_harness.init._PROVIDERS_USER_DIR", home / ".octop-harness")


def _config(tmp_path: Path, **kwargs: Any) -> HarnessAgentConfig:
    return HarnessAgentConfig(
        name="it-chain",
        workspace_dir=tmp_path,
        backend={"type": "filesystem", "root_dir": str(tmp_path), "virtual_mode": False},
        providers=[
            ProviderConfig(
                id="p",
                base_url="https://x",
                api_key="k",
                models=[ModelConfig(id="text", input=["text"])],
            )
        ],
        default_model="p/text",
        memory_enabled=False,
        checkpointer=False,
        **kwargs,
    )


def _middleware(cfg: HarnessAgentConfig) -> list[Any]:
    captured: dict[str, Any] = {}

    def fake_create(**kwargs: Any) -> Any:
        captured["middleware"] = kwargs["middleware"]
        return MagicMock()

    with (
        patch("langchain_openai.ChatOpenAI", return_value=MagicMock(name="seed-model")),
        patch("deepagents.create_deep_agent", side_effect=fake_create),
    ):
        agent = HarnessAgent(cfg)
    with contextlib.suppress(Exception):
        agent.close()
    return list(captured["middleware"])


def _assert_relative_order(names: list[str], subset: list[str]) -> None:
    indices = [names.index(name) for name in subset]
    assert indices == sorted(indices), f"order violation: {list(zip(subset, indices))}"


def test_it_01_default_chain_order(tmp_path: Path) -> None:
    custom_mw = MagicMock(name="custom-mw")
    chain = _middleware(_config(tmp_path, middleware=[custom_mw], deferred_tools=frozenset({"web_fetch"})))
    names = [type(item).__name__ for item in chain]

    _assert_relative_order(names, BASE_CHAIN)
    _assert_relative_order(names, ["RefusalPassthroughMiddleware", "ContextUsageMiddleware"])
    assert names[-1] == "ContextUsageMiddleware"
    assert chain.index(custom_mw) > names.index("CheckpointTsMiddleware")
    assert chain.index(custom_mw) < names.index("ToolSearchMiddleware")


def test_it_02_optional_chain_full_order(tmp_path: Path) -> None:
    cfg = _config(
        tmp_path,
        tool_guard_enabled=True,
        model_retry_enabled=True,
        pii_enabled=True,
        media_offload_enabled=True,
        mcp_server_configs={"s": {}},
        deferred_tools=frozenset({"web_fetch"}),
        task_tool_last=True,
    )
    names = [type(item).__name__ for item in _middleware(cfg)]
    _assert_relative_order(names, BASE_CHAIN)
    _assert_relative_order(names, OPTIONAL_TAIL_CHAIN)
    assert names[-1] == "ContextUsageMiddleware"


def test_it_03_bootstrap_front_loaded(tmp_path: Path) -> None:
    # Separate workspaces: building the first agent may write the bootstrap marker.
    default_path = tmp_path / "default"
    default_path.mkdir()
    boot_path = tmp_path / "boot"
    boot_path.mkdir()
    default_names = [type(item).__name__ for item in _middleware(_config(default_path))]
    bootstrap_names = [type(item).__name__ for item in _middleware(_config(boot_path, bootstrap_enabled=True))]

    # ``TodoListMiddleware`` and ``DeepAgentsMemoryMiddleware`` are prepended outside
    # ``_build_middleware`` (agent.py:1370, 1384), so the front-loaded bootstrap
    # lands at index 2 of the final middleware list.
    assert bootstrap_names[:2] == default_names[:2]
    assert bootstrap_names[2] == "BootstrapMiddleware"
    assert bootstrap_names[:2] + bootstrap_names[3:] == default_names
    assert "BootstrapMiddleware" not in default_names


def test_it_04_task_tool_last_disabled_branch(tmp_path: Path) -> None:
    cfg = _config(
        tmp_path,
        tool_guard_enabled=True,
        model_retry_enabled=True,
        pii_enabled=True,
        media_offload_enabled=True,
        mcp_server_configs={"s": {}},
        deferred_tools=frozenset({"web_fetch"}),
        task_tool_last=False,
    )
    names = [type(item).__name__ for item in _middleware(cfg)]

    assert "TaskToolLastMiddleware" not in names
    _assert_relative_order(names, [n for n in OPTIONAL_TAIL_CHAIN if n != "TaskToolLastMiddleware"])
    assert names[-1] == "ContextUsageMiddleware"
