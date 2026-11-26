# NOTICE

`midea/core/` vendors the engine from **sususweet/midea_auto_cloud**
(<https://github.com/sususweet/midea_auto_cloud>), commit `e0c0b13` (v0.4.22,
2026-11-23), licensed Apache-2.0. Files copied verbatim:

- `cloud.py`, `security.py`, `util.py`, `logger.py`, `message.py`,
  `packet_builder.py`, `crc8.py`, `lua_runtime.py`, `discover.py`, `device.py`

Only `midea/core/__init__.py` is new (the upstream directory has none).

Not vendored, by design:

- `custom_components/midea_auto_cloud/*.py` — Home Assistant platform shell
  (climate/fan/sensor/... entities, config flow, coordinator).
- `custom_components/midea_auto_cloud/core/session_store.py` — imports
  `homeassistant.core`; session persistence is reimplemented in
  `midea/backend.py` on top of `ctx.state`.
- `custom_components/midea_auto_cloud/device_mapping/` — imports Home Assistant
  constants; useful only as a reference for attribute names.

Upstream changes to the protocol (signing, endpoints) must be re-synced by
copying `core/` again.
