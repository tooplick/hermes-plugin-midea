"""Smoke test: load the plugin the way Hermes' validator does (by file path,
under a synthetic package name) and assert the tools register and fail closed.

    python tests/smoke.py
"""

from __future__ import annotations

import asyncio
import importlib.util
import json
import sys
from pathlib import Path

PLUGIN_DIR = Path(__file__).resolve().parent.parent


def load_plugin():
    name = "hermes_plugin_midea_under_test"
    spec = importlib.util.spec_from_file_location(
        name,
        PLUGIN_DIR / "__init__.py",
        submodule_search_locations=[str(PLUGIN_DIR)],
    )
    module = importlib.util.module_from_spec(spec)
    module.__path__ = [str(PLUGIN_DIR)]
    sys.modules[name] = module
    spec.loader.exec_module(module)
    return module


class Ctx:
    plugin_id = "midea"

    def __init__(self):
        self.tools: dict[str, dict] = {}
        self.commands: dict[str, object] = {}
        self.hooks: dict[str, object] = {}
        self.skills: dict[str, object] = {}

    def get_config(self, key, default=None):
        return default

    def register_tool(self, name, toolset, schema, handler, **kwargs):
        self.tools[name] = {"toolset": toolset, "schema": schema, "handler": handler}

    def register_command(self, name, handler, **kwargs):
        self.commands[name] = handler

    def register_hook(self, name, callback, **kwargs):
        self.hooks[name] = callback

    def register_skill(self, name, path, **kwargs):
        self.skills[name] = path

    class state:  # noqa: N801 - mirrors the real facade's shape
        @staticmethod
        def get(key, default=None):
            return default

        @staticmethod
        def set(key, value):
            return None


def main() -> int:
    module = load_plugin()
    assert hasattr(module, "register"), "plugin exposes no register()"
    ctx = Ctx()
    module.register(ctx)

    # This test must not depend on whatever credentials happen to sit in the
    # operator's .env: force the "not configured" branch so the assertions are
    # about fail-closed behaviour, not about network state.
    backend = module.midea.backend
    backend._client = None
    original = backend._credentials
    backend._credentials = lambda: (None, None)

    expected = {"midea_list_devices", "midea_get_status", "midea_control"}
    missing = expected - set(ctx.tools)
    assert not missing, f"tools not registered: {sorted(missing)}"
    assert "midea" in ctx.commands, "slash command not registered"
    assert "on_session_end" in ctx.hooks, "session cleanup hook not registered"
    assert "midea-devices" in ctx.skills, "the midea-devices skill was not registered"
    for name, entry in ctx.tools.items():
        assert entry["toolset"] == "midea", f"{name} wrong toolset"
        assert entry["schema"]["description"], f"{name} has no description"

    calls = {
        "midea_list_devices": ({}, "error"),
        "midea_get_status": ({"device": "nonexistent"}, "error"),
        "midea_control": ({"device": "nonexistent", "control": {"power": "on"}}, "error"),
    }
    results = {}
    for name, (args, must_have) in calls.items():
        payload = json.loads(asyncio.run(ctx.tools[name]["handler"](args)))
        assert isinstance(payload, dict), f"{name} returned {type(payload).__name__}"
        assert must_have in payload, f"{name} did not fail closed: {payload}"
        results[name] = payload

    # The control path must never reach the cloud for an unknown/denied device.
    assert results["midea_control"]["error"].startswith("unknown device")

    print(json.dumps({"tools": sorted(ctx.tools), "commands": sorted(ctx.commands),
                      "fail_closed": results}, ensure_ascii=False, indent=2))
    backend._credentials = original
    print("OK")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
