"""Hermes plugin: Midea (美的) cloud device control.

Registers three tools (``midea_list_devices``, ``midea_get_status``,
``midea_control``) on top of the vendored Midea cloud engine in
``midea/core/``.

Credentials come from the standard Hermes secret path (``.env`` /
``hermes secrets``), never from config.yaml:

    MIDEA_ACCOUNT=your-midea-account
    MIDEA_PASSWORD=your-password

Device access is deny-by-default after the first listing: only appliance codes
present in ``plugins.entries.midea.settings.allow_devices`` may be read or
controlled. An empty allowlist means "read-only, nothing controllable", which
is deliberate — these calls move physical hardware.
"""

from __future__ import annotations

import asyncio
import json
import logging
import time
from pathlib import Path
from typing import Any

from .midea import backend

logger = logging.getLogger(__name__)

TOOLSET = "midea"

SCHEMA_LIST = {
    "name": "midea_list_devices",
    "description": (
        "List Midea (美的) smart-home devices on the account along with their appliance "
        "codes, names, device types and online state. Also lists homes. Use the appliance "
        "code it returns for midea_get_status / midea_control."
    ),
    "parameters": {"type": "object", "properties": {}, "required": []},
}

SCHEMA_STATUS = {
    "name": "midea_get_status",
    "description": (
        "Read the live attribute set of one Midea device from the cloud, and return the "
        "control keys that device accepts. The response carries 'status' (current raw "
        "attributes) and 'control_schema' (power key, mode/fan/swing/preset value -> raw "
        "field mappings for this exact device type, when known). Read this before calling "
        "midea_control — do not guess attribute names or values."
    ),
    "parameters": {
        "type": "object",
        "properties": {
            "device": {"type": "string", "description": "Appliance code or device name."},
            "query": {
                "type": "object",
                "description": "Optional extra query dict, e.g. {\"query_type\": \"run_status\"}. Default {} reads the full snapshot.",
            },
        },
        "required": ["device"],
    },
}

SCHEMA_CONTROL = {
    "name": "midea_control",
    "description": (
        "Send one control command to one Midea device. 'control' holds the device's own "
        "raw Lua attributes, not friendly names — call midea_get_status first and use the "
        "'control_schema' it returns (it maps friendly values onto the exact raw keys for "
        "that device type). Typical air conditioner keys: power ('on'/'off'), mode "
        "('cool'/'heat'/'auto'/'dry'/'fan'), temperature (whole °C, 17-30; pair with "
        "small_temperature 0.5 for a half degree), wind_speed (20/40/60/80/100, 102 = "
        "auto), wind_swing_lr / wind_swing_ud ('on'/'off'), eco, comfort_power_save, "
        "strong_wind, ptc. Temperature is clamped to a safe range and the device must be "
        "in the allowlist."
    ),
    "parameters": {
        "type": "object",
        "properties": {
            "device": {"type": "string", "description": "Appliance code or device name."},
            "control": {
                "type": "object",
                "description": (
                    "Attribute -> value, e.g. "
                    '{"power": "on", "mode": "cool", "temperature": 26}. '
                    "Only listed keys are sent; the rest of the device state is read "
                    "first and echoed back as the baseline, because the device's Lua "
                    "parser applies status before control."
                ),
            },
            "query": {
                "type": "object",
                "description": (
                    "Optional status query used to fetch that baseline, e.g. "
                    '{"query_type": "run_status"}. Omit for a plain full read.'
                ),
            },
        },
        "required": ["device", "control"],
    },
}


def _json(payload: Any) -> str:
    return json.dumps(payload, ensure_ascii=False, indent=2)


# ---------------------------------------------------------------- handlers


async def _list_devices(args: dict, **_kwargs: Any) -> str:
    return _json(await backend.list_devices())


async def _get_status(args: dict, **_kwargs: Any) -> str:
    device = str(args.get("device") or "").strip()
    if not device:
        return _json({"error": "device is required"})
    query = args.get("query") or {}
    if not isinstance(query, dict):
        return _json({"error": "query must be an object"})
    return _json(await backend.get_status(device, query))


async def _control(args: dict, **_kwargs: Any) -> str:
    device = str(args.get("device") or "").strip()
    control = args.get("control")
    query = args.get("query")
    if not device:
        return _json({"error": "device is required"})
    if not isinstance(control, dict) or not control:
        return _json({"error": "control must be a non-empty object"})
    if query is not None and not isinstance(query, dict):
        return _json({"error": "query must be an object"})
    return _json(await backend.send_control(device, control, query))


def register(ctx) -> None:
    backend.configure(ctx)
    for name, schema, handler in (
        ("midea_list_devices", SCHEMA_LIST, _list_devices),
        ("midea_get_status", SCHEMA_STATUS, _get_status),
        ("midea_control", SCHEMA_CONTROL, _control),
    ):
        ctx.register_tool(
            name=name,
            toolset=TOOLSET,
            schema=schema,
            handler=handler,
            is_async=True,
            emoji="\U0001f9ca",
            description=schema["description"],
        )

    ctx.register_command(
        "midea",
        lambda raw: backend.slash_command(raw),
        description="Midea devices: /midea list | status <id|name> | on <id|name> | off <id|name>",
        args_hint="<list|status|on|off> [device]",
    )

    async def _on_session_end(**_kwargs: Any) -> None:
        await backend.close_session()

    ctx.register_hook("on_session_end", _on_session_end)

    # Ship the "which fields do I send?" knowledge as a plugin skill: it lands in
    # <available_skills> while this plugin is enabled and loads on demand, so the
    # per-type protocol tables cost nothing until a control call needs them.
    skill_dir = Path(__file__).resolve().parent / "skills" / "midea-devices"
    skill_md = skill_dir / "SKILL.md"
    if skill_md.exists():
        ctx.register_skill(
            "midea-devices",
            skill_md,
            description=(
                "Control Midea (美的) appliances: read live status, then send the "
                "device's own protocol fields. Load before any midea_control call — "
                "46 appliance types use different keys."
            ),
        )
