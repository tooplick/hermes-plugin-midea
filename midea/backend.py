"""Cloud-side backend for the Midea plugin.

Transport only — no Home Assistant, no Lua. The vendored engine in
``midea/core/cloud.py`` speaks the Midea cloud API (``美的美居`` / ``MSmartHome``)
including its signing and AES layers; this module adds:

* credential lookup through Hermes' secret path,
* a long-lived ``aiohttp`` session plus a cached access token,
* a deny-by-default device allowlist,
* a temperature clamp before any control command leaves the machine.
"""

from __future__ import annotations

import asyncio
import logging
import time
from typing import Any

from agent.secret_scope import get_secret

from .core.cloud import MSmartHomeCloud, get_midea_cloud
from . import schema

logger = logging.getLogger(__name__)

DEFAULT_SERVER = "美的美居"
DEFAULT_TEMP_MIN = 16.0
DEFAULT_TEMP_MAX = 30.0
# The Midea cloud expires an access token after roughly one day. Assume a little
# less so a cached token is never presented after it has plausibly died — that
# costs a wasted round-trip and a noisy 40002 before the re-login kicks in.
# Override with ``plugins.entries.midea.settings.session_ttl_hours``.
SESSION_TTL_SECONDS = 20 * 3600

# Keys whose value is an absolute temperature in Celsius and therefore clamped.
_TEMP_KEYS = ("temperature", "target_temperature")
# The half-degree slot beside ``temperature``: 0 or 0.5, never a setpoint.
_FRACTION_KEY = "small_temperature"

_ctx = None
_login_lock = asyncio.Lock()
_session = None            # aiohttp.ClientSession
_session_loop = None       # the loop that session belongs to
_client = None             # MideaCloud instance (logged in)
_devices: dict[str, dict] = {}
_homes: dict[str, str] = {}


def configure(ctx) -> None:
    """Receive the PluginContext from ``register()``."""
    global _ctx
    _ctx = ctx


# ------------------------------------------------------------------ helpers


def _cfg(key: str, default: Any = None) -> Any:
    if _ctx is None:
        return default
    try:
        value = _ctx.get_config(key, default=default)
    except Exception:  # noqa: BLE001 - config reads must never break a tool call
        return default
    return default if value is None else value


def _server_name() -> str:
    name = str(_cfg("server", DEFAULT_SERVER) or DEFAULT_SERVER)
    return name if name in {"美的美居", "MSmartHome"} else DEFAULT_SERVER


def _credentials() -> tuple[str, str] | tuple[None, None]:
    account = (get_secret("MIDEA_ACCOUNT") or "").strip()
    password = (get_secret("MIDEA_PASSWORD") or "").strip()
    if not account or not password:
        return None, None
    return account, password


def _normalize_code(value: Any) -> str:
    """Appliance codes are digits; a leading zero is not significant."""
    text = str(value).strip()
    return text.lstrip("0") or text


def _allowlist() -> list[str]:
    raw = _cfg("allow_devices", [])
    if isinstance(raw, str):
        raw = raw.split(",")
    if not isinstance(raw, list):
        return []
    return [_normalize_code(item) for item in raw if str(item).strip()]


def _is_allowed(code: Any) -> bool:
    allow = _allowlist()
    if not allow:
        return False
    return _normalize_code(code) in allow


def _clamp_temperature(value: Any) -> Any:
    if not isinstance(value, (int, float)) or isinstance(value, bool):
        return value
    low = float(_cfg("temp_min", DEFAULT_TEMP_MIN) or DEFAULT_TEMP_MIN)
    high = float(_cfg("temp_max", DEFAULT_TEMP_MAX) or DEFAULT_TEMP_MAX)
    if low > high:
        low, high = high, low
    return max(low, min(high, float(value)))


def _split_temperature(value: Any) -> tuple[int, float]:
    """Midea splits a setpoint into a whole degree plus a 0/0.5 half step.

    ``climate.py`` upstream does the same and rounds the remainder to 0.5 only
    when it is at least 0.25, "so float noise cannot break the Lua
    small_temperature test".
    """
    number = float(_clamp_temperature(value))
    whole = int(number)
    fraction = 0.5 if (number - whole) >= 0.25 else 0.0
    return whole, fraction


def _prepare_control(control: dict) -> dict:
    """Normalise a control dict into the shape the cloud expects.

    ``temperature`` is clamped to the configured range and, when it carries a
    half degree, split into ``temperature`` (int) + ``small_temperature``
    (0/0.5). An explicit ``small_temperature`` is snapped to 0/0.5 because any
    other value is not a legal protocol slot.
    """
    prepared = dict(control)
    if "temperature" in prepared:
        whole, fraction = _split_temperature(prepared["temperature"])
        prepared["temperature"] = whole
        prepared.setdefault(_FRACTION_KEY, fraction)
    for key in _TEMP_KEYS:
        if key in prepared:
            prepared[key] = _clamp_temperature(prepared[key])
    if _FRACTION_KEY in prepared:
        prepared[_FRACTION_KEY] = 0.5 if float(prepared[_FRACTION_KEY] or 0) >= 0.25 else 0.0
    return prepared


def _truthy(value: Any) -> bool:
    if isinstance(value, bool):
        return value
    return str(value).strip().lower() in {"1", "true", "on", "yes", "enable"}


def _resolve(device: str) -> dict | None:
    """Map an appliance code or a device name to its listing entry.

    A substring match is accepted only when exactly one device matches, so an
    ambiguous fragment never silently drives the wrong appliance.
    """
    want = str(device).strip()
    if not want:
        return None
    if want in _devices:
        return _devices[want]
    normalized = _normalize_code(want)
    for code, entry in _devices.items():
        if _normalize_code(code) == normalized:
            return entry
    lowered = want.casefold()
    for entry in _devices.values():
        if str(entry.get("name") or "").casefold() == lowered:
            return entry
    matches = [e for e in _devices.values() if lowered in str(e.get("name") or "").casefold()]
    return matches[0] if len(matches) == 1 else None


def _serialize(entry_or_code: Any) -> dict:
    if isinstance(entry_or_code, dict):
        return entry_or_code
    entry = _devices.get(str(entry_or_code))
    return entry or {"code": str(entry_or_code)}


# ------------------------------------------------------------ session layer


async def _get_session():
    """Return one long-lived ClientSession, bound to the running event loop.

    A session created on a previous loop cannot be reused once that loop is
    closed, so we tag it with its loop and rebuild when the loop changes.
    """
    global _session, _session_loop
    loop = asyncio.get_running_loop()
    if _session is not None and (_session.closed or _session_loop is not loop):
        try:
            await _session.close()
        except Exception:  # noqa: BLE001 - the old loop may already be gone
            pass
        _session = None
    if _session is None:
        from aiohttp import ClientSession

        _session = ClientSession()
        _session_loop = loop
    return _session


async def _get_client():
    """Return a logged-in MideaCloud client, logging in on first use."""
    global _client
    account, password = _credentials()
    if not account:
        # Check credentials before touching the network layer so a bare call
        # never leaves an idle ClientSession behind.
        raise CredentialError(
            "MIDEA_ACCOUNT / MIDEA_PASSWORD are not set. Add them to the Hermes "
            ".env (or `hermes secrets set MIDEA_ACCOUNT ...`)."
        )

    session = await _get_session()
    # The cloud client carries the session it was built with; if the session was
    # rebuilt on a new loop, the old client is dead weight and must be replaced.
    if _client is not None and getattr(_client, "_session", None) is not session:
        _client = None
    if _client is not None and getattr(_client, "_access_token", None):
        return _client

    client = get_midea_cloud(_server_name(), session, account, password)
    if client is None:
        raise CredentialError(f"unsupported Midea server {_server_name()!r}")

    # Any token the engine refreshes on its own (40002 -> internal re-login) must
    # reach the cache, otherwise the next process starts from a dead token again.
    client.set_login_success_callback(lambda _c: _note_relogin(client))

    if _restore_session(client, account):
        _client = client
        return client

    if not await client.login():
        raise CredentialError(
            "Midea login failed — check MIDEA_ACCOUNT / MIDEA_PASSWORD, or the "
            "account was rate-limited (the engine waits 60s before retrying)."
        )
    _save_session(client)
    _client = client
    return client


def _session_store() -> dict:
    if _ctx is None:
        return {}
    try:
        data = _ctx.state.get("session", default={}) or {}
    except Exception:  # noqa: BLE001
        return {}
    return data if isinstance(data, dict) else {}


def _session_ttl() -> int:
    """How long a cached token stays usable.

    The cloud expires tokens after ~24h; default to 20h and let the operator
    shorten it. Values are clamped so a typo cannot pin a dead token for a week.
    """
    try:
        hours = float(_cfg("session_ttl_hours", 20))
    except (TypeError, ValueError):
        hours = 20.0
    hours = max(0.5, min(hours, 24.0))
    return int(hours * 3600)


def _restore_session(client, account: str) -> bool:
    """Load a cached token into ``client``. True when a token was installed."""
    record = _session_store()
    if not record:
        return False
    if record.get("account") != account:
        return False
    if time.time() - float(record.get("saved_at") or 0) > _session_ttl():
        logger.debug("Midea cached token is older than the TTL; logging in again")
        return False
    try:
        client.import_session_payload(record.get("payload") or {})
    except Exception as exc:  # noqa: BLE001 - a bad cache is not fatal, login follows
        logger.debug("Midea session cache ignored: %s", exc)
        return False
    return bool(getattr(client, "_access_token", None))


def _save_session(client) -> None:
    if _ctx is None:
        return
    try:
        payload = client.export_session_payload()
        _ctx.state.set(
            "session",
            {"account": payload.get("account"), "payload": payload, "saved_at": int(time.time())},
        )
    except Exception as exc:  # noqa: BLE001
        logger.debug("Midea session cache not saved: %s", exc)


def _note_relogin(client) -> None:
    """Persist a token the engine refreshed by itself.

    Upstream re-logins inside ``_api_request`` on a 40002 and returns the retried
    response; without this hook the fresh token would live only in memory and the
    next process would start over from an expired one.
    """
    _save_session(client)
    logger.debug("Midea cached the token from an automatic re-login")


class CredentialError(RuntimeError):
    """Login could not be established."""


async def close_session(*_args, **_kwargs) -> None:
    """Release the HTTP session (wired to ``on_session_end``)."""
    global _session
    if _session is not None and not _session.closed:
        try:
            await _session.close()
        except Exception as exc:  # pragma: no cover
            logger.debug("Midea session close failed: %s", exc)
    _session = None


# -------------------------------------------------------------- public API


async def list_devices(force: bool = False) -> dict:
    global _devices, _homes
    try:
        client = await _get_client()
    except CredentialError as exc:
        return {"error": str(exc), "configured": False}

    if _devices and not force:
        return _devices_payload(client)

    homes = await client.list_home() or {}
    _homes = {str(key): str(value) for key, value in homes.items()}
    found: dict[str, dict] = {}
    for home_id in _homes:
        appliances = await client.list_appliances(home_id) or {}
        for code, info in appliances.items():
            entry = dict(info or {})
            entry["code"] = str(code)
            entry["home"] = _homes.get(str(home_id), "")
            entry["device_type"] = _device_type_label(entry.get("type"))
            entry["controllable"] = _is_allowed(str(code))
            entry["capabilities"] = schema.describe(entry["device_type"])
            found[str(code)] = entry
    _devices = found
    return _devices_payload(client)


def _device_type_label(value: Any) -> str:
    """Render a device type as the upstream ``T0xAC`` form.

    The cloud reports it as a hex string (``"AC"``); the listing already
    converts it to int, but both shapes are accepted here.
    """
    if isinstance(value, str):
        text = value.strip()
        if text.upper().startswith("T0X"):
            return f"T0x{text[3:].upper()}"
        try:
            return f"T0x{int(text, 16):02X}"
        except ValueError:
            return text
    try:
        return f"T0x{int(value):02X}"
    except (TypeError, ValueError):
        return ""


def _devices_payload(client) -> dict:
    devices = list(_devices.values())
    return {
        "account": getattr(client, "nickname", ""),
        "server": _server_name(),
        "homes": _homes,
        "count": len(devices),
        "allowlist": _allowlist(),
        "allowlist_empty_warns": not _allowlist(),
        "devices": devices,
    }


async def _get_status(client, entry: dict, query: dict | None) -> dict | None:
    """Read live status with the argument set the cloud class wants."""
    code = int(str(entry.get("code")))
    if isinstance(client, MSmartHomeCloud):
        return await client.get_device_status(
            appliance_code=code,
            device_type=int(entry.get("type") or 0),
            sn=str(entry.get("sn") or ""),
            model_number=entry.get("model_number"),
            manufacturer_code=str(entry.get("manufacturer_code") or "0000"),
            query=query or {},
        )
    return await client.get_device_status(appliance_code=code, query=query or {})


async def get_status(device: str, query: dict | None = None) -> dict:
    entry = _resolve(device)
    if entry is None:
        return {"error": f"unknown device {device!r}; call midea_list_devices first"}
    code = str(entry.get("code"))
    if not _is_allowed(code):
        return {
            "error": f"device {code} is not in allow_devices; add it to "
                     f"plugins.entries.midea.settings.allow_devices to read it",
            "device": entry,
        }
    try:
        client = await _get_client()
    except CredentialError as exc:
        return {"error": str(exc)}

    status = await _get_status(client, entry, query)
    if status is None:
        payload = {
            "error": "the cloud returned no status",
            "device": entry,
        }
        cloud_error = getattr(client, "_last_error", None)
        if isinstance(cloud_error, dict) and cloud_error.get("code") not in (None, 0):
            code = str(cloud_error.get("code"))
            payload["cloud_error"] = cloud_error
            if code == "1307":
                payload["error"] = (
                    "device is offline according to the cloud (code 1307) — power it on "
                    "and make sure it is connected to Wi-Fi, then retry"
                )
            elif code in {"1302", "1306"}:
                payload["error"] = (
                    f"the cloud could not reach the device (code {code}) — usually offline "
                    "or briefly disconnected; retry in a moment"
                )
            else:
                payload["error"] = (
                    f"the cloud rejected the request (code {code}: {cloud_error.get('msg')})"
                )
        else:
            payload["error"] = (
                "the cloud returned no status and no error code (token lost, or empty "
                "response); retry once, then re-check credentials"
            )
        return payload
    payload = {"device": entry, "status": status}
    guide = schema.recipe(entry.get("device_type"))
    if guide:
        payload["control_schema"] = guide
    return payload


async def _send_control(client, entry: dict, prepared: dict, baseline: dict | None) -> bool:
    """Call ``send_device_control`` with the argument set the cloud class wants.

    ``MeijuCloud`` takes ``(appliance_code, control, status)``; ``MSmartHomeCloud``
    additionally needs the device identity because it addresses the appliance by
    ``applianceSn``/``modelNumber`` rather than by code alone.
    """
    code = int(str(entry.get("code")))
    if isinstance(client, MSmartHomeCloud):
        return await client.send_device_control(
            appliance_code=code,
            device_type=int(entry.get("type") or 0),
            sn=str(entry.get("sn") or ""),
            model_number=entry.get("model_number"),
            manufacturer_code=str(entry.get("manufacturer_code") or "0000"),
            control=prepared,
            status=baseline,
        )
    return await client.send_device_control(
        appliance_code=code, control=prepared, status=baseline
    )


async def send_control(device: str, control: dict, query: dict | None = None) -> dict:
    """Send one control.

    The device's Lua parser applies ``status`` first and then ``control`` on top
    of it, so upstream always ships the current attribute set with every write.
    We do the same: read the live status, drop the keys we are about to set, and
    send the remainder as the baseline.
    """
    entry = _resolve(device)
    if entry is None:
        return {"error": f"unknown device {device!r}; call midea_list_devices first"}
    code = str(entry.get("code"))
    if not _is_allowed(code):
        return {
            "error": f"device {code} is not in allow_devices; refusing to control it",
            "device": entry,
        }
    prepared = _prepare_control(control)
    try:
        client = await _get_client()
    except CredentialError as exc:
        return {"error": str(exc)}

    baseline = None
    offline = False
    try:
        current = await _get_status(client, entry, query)
        if isinstance(current, dict):
            baseline = {
                key: value for key, value in current.items() if key not in prepared
            }
        else:
            cloud_error = getattr(client, "_last_error", None)
            offline = isinstance(cloud_error, dict) and str(cloud_error.get("code")) == "1307"
    except Exception as exc:  # noqa: BLE001 - a missing baseline is not fatal
        logger.debug("Midea control baseline unavailable: %s", exc)

    if offline:
        # A 1307 on the baseline read means the cloud cannot reach the appliance
        # at all; sending the command would fail the same way, so stop here.
        return {
            "error": "device is offline according to the cloud (code 1307); command not sent",
            "device": entry,
            "sent": prepared,
            "ok": False,
            "cloud_error": getattr(client, "_last_error", None),
        }

    ok = await _send_control(client, entry, prepared, baseline)
    result = {
        "device": entry,
        "sent": prepared,
        "clamped": prepared != dict(control),
        "baseline_attributes": len(baseline or {}),
        "ok": bool(ok),
        "note": None if ok else "the cloud did not acknowledge the command",
    }
    if not ok:
        cloud_error = getattr(client, "_last_error", None)
        if isinstance(cloud_error, dict) and cloud_error.get("code") not in (None, 0):
            result["cloud_error"] = cloud_error
    return result


async def discover_local() -> dict:
    """Best-effort LAN discovery (unencrypted broadcast, no lupa needed)."""
    try:
        from .core.discover import discover

        found = await asyncio.to_thread(discover)
    except Exception as exc:  # noqa: BLE001 - discovery is advisory only
        return {"error": f"LAN discovery unavailable: {exc}"}
    return {"count": len(found or []), "devices": found or []}


# ---------------------------------------------------------- slash command


async def slash_command(raw_args: str) -> str:
    parts = (raw_args or "").split()
    action = (parts[0] if parts else "list").lower()
    target = " ".join(parts[1:]).strip()

    if action in {"list", "ls", "devices"}:
        payload = await list_devices()
        if "error" in payload:
            return payload["error"]
        if not payload["devices"]:
            return "美的账号下没有找到设备。"
        lines = [f"{payload['count']} 台设备（{payload['server']}）："]
        for item in payload["devices"]:
            mark = "✅" if item.get("controllable") else "🔒"
            lines.append(
                f"{mark} {item.get('name')} · {item.get('device_type')} · "
                f"code={item.get('code')} · {'在线' if item.get('online') else '离线'}"
            )
        if payload.get("allowlist_empty_warns"):
            lines.append("提示：allow_devices 为空，全部设备只读。")
        return "\n".join(lines)

    if not target:
        return "用法：/midea list | status <设备> | on <设备> | off <设备>"

    if action in {"status", "state", "get"}:
        payload = await get_status(target)
        if "error" in payload:
            return payload["error"]
        return f"{payload['device'].get('name')}:\n```json\n" + \
               __import__("json").dumps(payload["status"], ensure_ascii=False, indent=2) + "\n```"

    if action in {"on", "off"}:
        payload = await send_control(target, {"power": action})
        if "error" in payload:
            return payload["error"]
        return f"{payload['device'].get('name')} → power={action} ({'已下发' if payload['ok'] else '未确认'})"

    return f"未知子命令 {action!r}。用法：/midea list | status <设备> | on <设备> | off <设备>"
