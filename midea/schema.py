"""Per-type control recipes derived from the vendored ``device_mapping/`` tables.

The upstream repo keeps 46 appliance definitions, each with its own protocol field
names. Dumping that into the tool description would cost thousands of tokens on
every turn, so it lives in ``device_schema.json`` (generated offline by
``scripts/build_device_schema.py``) and is looked up at call time instead.

``recipe()`` returns the minimum an agent needs to build a control payload for
one device type: which key turns the unit on/off, how the friendly modes map onto
raw values, and which key carries the setpoint.
"""

from __future__ import annotations

import json
import logging
from functools import lru_cache
from pathlib import Path
from typing import Any

logger = logging.getLogger(__name__)

_SCHEMA_PATH = Path(__file__).with_name("device_schema.json")

# Only these write surfaces make sense to surface as a "how do I control this".
_WRITABLE = ("CLIMATE", "FAN", "SWITCH", "SELECT", "NUMBER", "HUMIDIFIER", "WATER_HEATER", "LOCK", "COVER")


@lru_cache(maxsize=1)
def _schema() -> dict[str, Any]:
    try:
        return json.loads(_SCHEMA_PATH.read_text(encoding="utf-8"))
    except Exception as exc:  # pragma: no cover - the file ships with the plugin
        logger.warning("Midea device schema unavailable: %s", exc)
        return {}


def _key(device_type: Any) -> str:
    """Normalise ``"AC"`` / ``"0xAC"`` / ``"T0xac"`` / ``172`` to ``"T0xAC"``.

    Strings are always parsed as hex (``"T0x13"`` is device 0x13, not 13), while
    ints are taken literally — that is how the cloud hands them to us.
    """
    if device_type is None:
        return ""
    if isinstance(device_type, int) and not isinstance(device_type, bool):
        return f"T0x{device_type:02X}"
    text = str(device_type).strip()
    if not text:
        return ""
    if text.upper().startswith("T0X"):
        text = text[3:]
    elif text.lower().startswith("0X"):
        text = text[2:]
    try:
        return f"T0x{int(text, 16):02X}"
    except ValueError:
        return f"T0x{text.upper()}"


def _entry(device_type: Any) -> dict[str, Any]:
    schema = _schema()
    key = _key(device_type)
    if not key:
        return {}
    if key in schema:
        return schema[key]
    # tolerate a schema generated with a different hex padding
    lowered = {str(k).upper(): v for k, v in schema.items()}
    return lowered.get(key.upper(), {})


def _profile(entry: dict[str, Any]) -> dict[str, Any]:
    """Normalise one schema entry.

    Generated entries are flat — ``{"entities": {...}, "centralized": [...]}`` —
    but a nested ``{"default": {...}}`` shape is tolerated so the file can be
    reshaped later without breaking lookups.
    """
    if not isinstance(entry, dict):
        return {}
    if isinstance(entry.get("entities"), dict):
        return entry
    default = entry.get("default")
    if isinstance(default, dict):
        return default
    for value in entry.values():
        if isinstance(value, dict) and isinstance(value.get("entities"), dict):
            return value
    return {}


def recipe(device_type: str) -> dict[str, Any]:
    """Return a compact control guide for ``device_type`` (``"T0xAC"``).

    Unknown types yield ``{}`` — the caller then relies on live status alone.
    """
    key = _key(device_type)
    entry = _entry(device_type)
    if not entry:
        return {}
    profile = _profile(entry)
    entities = profile.get("entities") or {}
    if not isinstance(entities, dict):
        return {}

    guide: dict[str, Any] = {"type": key}

    climate = entities.get("CLIMATE")
    if isinstance(climate, dict) and climate:
        cfg = next((v for v in climate.values() if isinstance(v, dict)), {})
        therm = {
            "power_key": cfg.get("power"),
            "hvac_modes": cfg.get("hvac_modes") or {},
            "target_temperature": cfg.get("target_temperature"),
            "current_temperature": cfg.get("current_temperature"),
            "min_temp": cfg.get("min_temp"),
            "max_temp": cfg.get("max_temp"),
        }
        for extra in ("fan_modes", "swing_modes", "preset_modes"):
            if cfg.get(extra):
                therm[extra] = cfg[extra]
        guide["climate"] = therm

    # Non-climate write surfaces: attribute name -> legal values (when known).
    writable: dict[str, dict[str, Any]] = {}
    for platform, block in entities.items():
        if platform == "CLIMATE" or platform not in _WRITABLE:
            continue
        if not isinstance(block, dict):
            continue
        fields: dict[str, Any] = {}
        for name, spec in block.items():
            if not name or not isinstance(spec, dict):
                continue
            values = spec.get("options") or spec.get("preset_modes") or spec.get("payload_on")
            if isinstance(values, dict):
                fields[name] = sorted(values)
            elif values is not None:
                fields[name] = values
            else:
                fields[name] = "on/off" if "SWITCH" == platform else "?"
        if fields:
            writable[platform] = fields
    if writable:
        guide["writable"] = writable

    return guide


def describe(device_type: str) -> str:
    """One-line human summary, used in list output."""
    entry = _entry(device_type)
    if not entry:
        return ""
    entities = (_profile(entry).get("entities") or {})
    if not isinstance(entities, dict):
        return ""
    parts = [p for p in ("CLIMATE", "FAN", "HUMIDIFIER", "WATER_HEATER", "LIGHT", "COVER",
                         "VACUUM", "LOCK", "SWITCH", "SELECT", "NUMBER", "SENSOR") if p in entities]
    return "/".join(parts)
