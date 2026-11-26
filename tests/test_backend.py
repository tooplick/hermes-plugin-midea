"""Unit tests for the pure parts of ``midea/backend.py`` — no network, no Hermes.

    python tests/test_backend.py
"""

from __future__ import annotations

import importlib.util
import json
import sys
from pathlib import Path

PLUGIN_DIR = Path(__file__).resolve().parent.parent


_BACKEND = None


def load_backend():
    global _BACKEND
    if _BACKEND is not None:
        return _BACKEND
    name = "hermes_plugin_midea_backend_under_test"
    spec = importlib.util.spec_from_file_location(
        name, PLUGIN_DIR / "__init__.py", submodule_search_locations=[str(PLUGIN_DIR)]
    )
    module = importlib.util.module_from_spec(spec)
    module.__path__ = [str(PLUGIN_DIR)]
    sys.modules[name] = module
    spec.loader.exec_module(module)
    _BACKEND = module.midea.backend
    return _BACKEND


class Ctx:
    plugin_id = "midea"

    def __init__(self, settings: dict):
        self.settings = settings

    def get_config(self, key, default=None):
        return self.settings.get(key, default)

    def register_tool(self, *args, **kwargs):
        return None

    def register_command(self, *args, **kwargs):
        return None

    class state:  # noqa: N801
        store: dict = {}

        @classmethod
        def get(cls, key, default=None):
            return cls.store.get(key, default)

        @classmethod
        def set(cls, key, value):
            cls.store[key] = value


def test_allowlist_empty_denies_everything():
    backend = load_backend()
    backend.configure(Ctx({}))
    assert backend._allowlist() == []
    assert backend._is_allowed("123456") is False, "empty allowlist must deny"


def test_allowlist_matches_with_or_without_leading_zero():
    backend = load_backend()
    backend.configure(Ctx({"allow_devices": ["0123456", 7654321]}))
    assert backend._is_allowed("123456") is True
    assert backend._is_allowed(123456) is True
    assert backend._is_allowed("7654321") is True
    assert backend._is_allowed("999") is False


def test_allowlist_accepts_comma_string():
    backend = load_backend()
    backend.configure(Ctx({"allow_devices": "111, 222 ,333"}))
    assert backend._allowlist() == ["111", "222", "333"]


def test_temperature_is_clamped_to_configured_range():
    backend = load_backend()
    backend.configure(Ctx({"temp_min": 16, "temp_max": 30}))
    assert backend._clamp_temperature(40) == 30.0
    assert backend._clamp_temperature(5) == 16.0
    assert backend._clamp_temperature(26) == 26.0
    # non-numeric values pass through untouched
    assert backend._clamp_temperature("on") == "on"
    assert backend._clamp_temperature(True) is True


def test_prepare_control_clamps_only_temperature_keys():
    backend = load_backend()
    backend.configure(Ctx({"temp_min": 16, "temp_max": 30}))
    prepared = backend._prepare_control(
        {"power": "on", "mode": "cool", "temperature": 99, "wind_speed": 3}
    )
    assert prepared == {
        "power": "on",
        "mode": "cool",
        "temperature": 30,
        "small_temperature": 0.0,
        "wind_speed": 3,
    }


def test_half_degree_splits_into_temperature_plus_small_temperature():
    backend = load_backend()
    backend.configure(Ctx({"temp_min": 16, "temp_max": 30}))
    assert backend._prepare_control({"temperature": 26.5}) == {
        "temperature": 26,
        "small_temperature": 0.5,
    }
    # float noise below 0.25 is dropped, matching upstream climate.py
    assert backend._prepare_control({"temperature": 26.2}) == {
        "temperature": 26,
        "small_temperature": 0.0,
    }
    # an explicit half step is snapped to a legal 0 / 0.5 slot
    assert backend._prepare_control({"small_temperature": 0.7})["small_temperature"] == 0.5
    # ... and a whole-degree setpoint never overwrites a caller-supplied half step
    assert backend._prepare_control({"temperature": 26, "small_temperature": 0.5}) == {
        "temperature": 26,
        "small_temperature": 0.5,
    }


def test_reversed_range_still_clamps():
    backend = load_backend()
    backend.configure(Ctx({"temp_min": 30, "temp_max": 16}))
    assert backend._clamp_temperature(0) == 16.0
    assert backend._clamp_temperature(40) == 30.0


def test_resolve_by_code_and_name():
    backend = load_backend()
    backend.configure(Ctx({}))
    backend._devices = {
        "111": {"code": "111", "name": "客厅空调"},
        "222": {"code": "222", "name": "主卧空调"},
    }
    assert backend._resolve("111")["name"] == "客厅空调"
    assert backend._resolve("客厅空调")["code"] == "111"
    # ambiguous substring match resolves to nothing rather than the wrong device
    assert backend._resolve("空调") is None
    assert backend._resolve("nope") is None


def test_device_type_label():
    backend = load_backend()
    assert backend._device_type_label(0xAC) == "T0xAC"
    assert backend._device_type_label("0xAC") == "T0xAC"
    assert backend._device_type_label(None) == ""


def test_schema_recipe_for_air_conditioner():
    backend = load_backend()
    guide = backend.schema.recipe("T0xAC")
    assert guide["type"] == "T0xAC"
    climate = guide["climate"]
    assert climate["power_key"] == "power"
    assert climate["target_temperature"] == ["temperature", "small_temperature"]
    assert climate["fan_modes"]["auto"]["wind_speed"] == 102
    assert climate["preset_modes"]["eco"]["eco"] == "on"
    # every mode the schema offers maps onto raw protocol keys
    assert climate["hvac_modes"]["cool"]["mode"] == "cool"
    assert guide["writable"]["SWITCH"]["aux_heat"] == "on/off"


def test_schema_recipe_matches_any_device_type_spelling():
    backend = load_backend()
    reference = backend.schema.recipe("T0xAC")
    for spelling in ("AC", "0xAC", "t0xac", 0xAC):
        assert backend.schema.recipe(spelling) == reference
    # hex parsing: "13" must not be read as decimal 13 (0x0D)
    assert backend.schema.recipe("T0x13")["climate"]["power_key"] == "fan_power"


def test_schema_recipe_is_compact_and_degrades_gracefully():
    backend = load_backend()
    payload = json.dumps(backend.schema.recipe("T0xAC"), ensure_ascii=False)
    assert len(payload) < 2000, "recipe must stay small enough to return inline"
    assert backend.schema.recipe("T0xZZ") == {}
    assert backend.schema.describe("T0xZZ") == ""
    assert "CLIMATE" in backend.schema.describe("T0xAC")


def test_offline_error_code_is_explained():
    """A 1307 from the cloud must surface as a readable, actionable error."""
    import asyncio

    backend = load_backend()
    backend.configure(Ctx({"allow_devices": ["111"]}))
    backend._devices = {"111": {"code": "111", "name": "客厅空调", "device_type": "T0xAC"}}

    class FakeClient:
        _last_error = {"code": "1307", "msg": "The appliance is offline"}

    async def fake_get_status(client, entry, query):
        return None

    async def fake_get_client():
        return FakeClient()

    original_status, original_client = backend._get_status, backend._get_client
    original_send = backend._send_control
    backend._get_status, backend._get_client = fake_get_status, fake_get_client
    try:
        result = asyncio.run(backend.get_status("111"))
        assert result["cloud_error"]["code"] == "1307"
        assert "offline" in result["error"] and "1307" in result["error"]

        # a control attempt on an offline device must not be sent at all
        sent = []

        async def fake_send(client, entry, prepared, baseline):
            sent.append(prepared)
            return True

        backend._send_control = fake_send
        outcome = asyncio.run(backend.send_control("111", {"power": "on"}))
        assert outcome["ok"] is False and "not sent" in outcome["error"]
        assert sent == [], "an offline device must never receive a command"
    finally:
        backend._get_status, backend._get_client = original_status, original_client
        backend._send_control = original_send


def test_cloud_error_unknown_code_passes_message_through():
    import asyncio

    backend = load_backend()
    backend.configure(Ctx({"allow_devices": ["111"]}))
    backend._devices = {"111": {"code": "111", "name": "客厅空调", "device_type": "T0xAC"}}

    class FakeClient:
        _last_error = {"code": "9999", "msg": "something odd"}

    async def fake_get_status(client, entry, query):
        return None

    async def fake_get_client():
        return FakeClient()

    original_status, original_client = backend._get_status, backend._get_client
    backend._get_status, backend._get_client = fake_get_status, fake_get_client
    try:
        result = asyncio.run(backend.get_status("111"))
        assert "9999" in result["error"] and "something odd" in result["error"]
    finally:
        backend._get_status, backend._get_client = original_status, original_client


def test_session_ttl_defaults_below_token_lifetime():
    """The cloud expires tokens after ~24h; never trust a cache longer than that."""
    backend = load_backend()
    backend.configure(Ctx({}))
    assert backend._session_ttl() == 20 * 3600
    # a typo in config must not pin a dead token for a week
    backend.configure(Ctx({"session_ttl_hours": 999}))
    assert backend._session_ttl() == 24 * 3600
    backend.configure(Ctx({"session_ttl_hours": 0}))
    assert backend._session_ttl() == 1800
    backend.configure(Ctx({"session_ttl_hours": "6"}))
    assert backend._session_ttl() == 6 * 3600


def test_stale_cached_token_is_not_restored():
    """A record older than the TTL must be ignored, not handed to the engine."""
    import time

    backend = load_backend()

    class StoreCtx(Ctx):
        def __init__(self, settings, record):
            super().__init__(settings)
            self.__dict__["state"] = type("state", (), {
                "store": {"session": record},
                "get": classmethod(lambda cls, key, default=None: cls.store.get(key, default)),
                "set": classmethod(lambda cls, key, value: cls.store.__setitem__(key, value)),
            })

    used = {}

    class FakeClient:
        _access_token = None

        def import_session_payload(self, payload):
            used["payload"] = payload
            self._access_token = payload.get("access_token")

    fresh = {"account": "a", "saved_at": int(time.time()), "payload": {"access_token": "t"}}
    backend.configure(StoreCtx({}, fresh))
    client = FakeClient()
    assert backend._restore_session(client, "a") is True
    assert used["payload"]["access_token"] == "t"

    # same record, now 21 hours old -> rejected before touching the client
    stale = dict(fresh, saved_at=int(time.time()) - 21 * 3600)
    backend.configure(StoreCtx({}, stale))
    used.clear()
    assert backend._restore_session(FakeClient(), "a") is False
    assert used == {}, "a stale token must never be imported"

    # a token cached under a different account is equally useless
    backend.configure(StoreCtx({}, fresh))
    assert backend._restore_session(FakeClient(), "someone-else") is False


def test_engine_relogin_refreshes_the_cache():
    """A token the engine refreshes internally must be persisted immediately."""
    backend = load_backend()
    saved = {}

    class StoreCtx(Ctx):
        def __init__(self):
            super().__init__({})
            self.__dict__["state"] = type("state", (), {
                "store": saved,
                "get": classmethod(lambda cls, key, default=None: cls.store.get(key, default)),
                "set": classmethod(lambda cls, key, value: cls.store.__setitem__(key, value)),
            })

    backend.configure(StoreCtx())

    class FakeClient:
        def export_session_payload(self):
            return {"account": "a", "access_token": "fresh-token"}

    backend._note_relogin(FakeClient())
    assert saved["session"]["payload"]["access_token"] == "fresh-token"
    assert saved["session"]["saved_at"]


def main() -> int:
    tests = [value for name, value in sorted(globals().items()) if name.startswith("test_")]
    for test in tests:
        test()
        print(f"ok  {test.__name__}")
    print(f"\n{len(tests)} tests passed")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
