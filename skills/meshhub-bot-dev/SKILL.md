---
name: meshhub-bot-dev
description: >-
  Workspace architecture, MeshCore radio invariants, sibling-repo parity, CI release rules,
  and Docker/openHop deployment guardrails for MeshHub (MeshCore-Bot and meshhub-bot-openhop).
  Use when developing or reviewing features across MeshHub's standalone daemon and openHop plugin.
---

# MeshHub (`MeshCore-Bot` & `meshhub-bot-openhop`) Development Guide

Guidelines for maintaining feature parity and MeshCore radio discipline across both MeshHub distributions:
- **Standalone Daemon (`MeshCore-Bot`)**: `meshhub` CLI + `meshhub` systemd service (never legacy `MeshCore-bot`, `meshbot`, or Node.js names).
- **openHop Plugin (`meshhub-bot-openhop` / `openhop.meshhub-bot`)**: Wheel-packaged plugin running inside openHop Repeater via Virtual Companion TCP.

---

## 1. Sibling Repo Parity

When adding or fixing shared bot features (`weather_bot`, `autoresponce`, `net_bot`, `!help`, channel sync, radio message formatting) in either `MeshCore-Bot` or `meshhub-bot-openhop`, check or ask whether the sibling repository should receive the matching update.

---

## 2. Shared MeshCore Radio & Channel Invariants

- **135-byte UTF-8 message cap**: Clamp or word-split every outbound radio message so it never exceeds **135 UTF-8 bytes**.
- **Preserve `#` and enforce strict channel scoping**: `#` is part of the channel name (`#test` ≠ `test`, `#wx` ≠ `wx`). Restrict every module—and channel-specific `!help`—strictly to its configured monitored channels, and **never** fall back to `Public` (slot `0`) when a configured channel is missing.
- **Startup hash-channel sync**: At startup, verify all channels required by enabled modules exist on the node / Virtual Companion. Hash channels (`#name`) derive their 16-byte key automatically from `SHA-256("#name")[:16]` without a manual secret; never overwrite or delete slot `0` (`Public`).
- **Sender parsing & mentions**:
  - Format mentions with brackets: `@[SenderName]`.
  - Support emojis anywhere in sender names (including the first character); all characters except `:`, `[`, `]` are valid.
  - Never infer a channel message's original sender from packet hop paths (paths list relaying repeaters, not the sender), and never fuzzy-match distinct names/pubkeys.
- **Net roster behavior (`#net`)**: Count only users who send `!checkin` in the roster, and send a reply when a user attempts a duplicate `!checkin`.

---

## 3. Standalone Daemon (`MeshCore-Bot`) Rules

- **Exclude `template` module**: `modules/template` is a developer guide only; exclude it from active module listings, CLI management menus, and runtime scheduling.
- **Timezone-aware scheduling**: Target Linux hosts commonly run in **UTC**. Always evaluate cron/scheduled tasks (`net_bot`, `meshwars_bot`, daily weather) against the configured local timezone rather than raw host local time.
- **MQTT & Packet Capture**:
  - Preserve MeshCore region-scoped packet hash parsing alongside unscoped hashes.
  - Omit the `exp` claim when generating Ed25519 observer JWTs so long-running sessions do not drop on token expiry.
  - Never add `meshtastic.org` to MQTT presets; preserve regional/community presets (such as `ntxmesh`, LetsMesh, MeshMapper, Waev, and Meshomatic) plus custom broker support.
- **Cross-platform, Installer & Git Hygiene**:
  - Keep `install.sh` and `uninstall.sh` working end-to-end on Debian/Ubuntu/Raspberry Pi/ARM hosts (including system development headers needed to build `pynacl`) and maintain Windows PowerShell CLI compatibility.
  - Keep `meshhub update` config auto-merging safe against local `config/config.json` customizations.
  - Keep unit tests in `tests/` and exclude runtime state files (`config/contacts.json`, `config/*.pid`, `config/net_state.json`, `config/weather_subscriptions.json`) from commits.

---

## 4. openHop Plugin (`meshhub-bot-openhop`) Rules

- **Full openHop integration only**: Do not re-introduce standalone components that duplicate openHop Repeater built-ins (e.g., MQTT packet capture, standalone serial daemons, systemd unit installers) or leave reference-plugin boilerplate behind.
- **Follow `openhop-plugin-dev`**: Maintain manifest Schema 1 parity (`openhop-plugin.json["config"]["defaults"]` == `config.default.json`), package-relative imports, `OPENHOP_PLUGIN_DATA`, CSP-safe UI, and wheel verification (`verify_plugin.py`).
- **Autoresponder triggers, `#bots` & rate limits**:
  - Match triggers **case-insensitively** as **exact full-message matches** (default trigger list excludes `ack`).
  - Keep fun commands (`!never`, ordered call-and-response with 2-minute timeout) and the `!` catch-all help menu on `#bots`, with a separate **5-second** per-user rate limit for call-and-response while keeping `!marco` and `!never` at the **30-second** rate limit.
- **Monotonic clock hygiene**: Initialize rate-limiter `last_sent` timestamps to `None` (never `0.0`) so fresh CI runners (`time.monotonic() < cooldown`) do not falsely block the first send.
- **Versioning & Release CI**:
  - Do not bump the plugin version without explicit approval; when bumping, synchronize `openhop-plugin.json`, `pyproject.toml`, `openhop_meshhub_bot/__init__.py`, and `catalogue_entry.json`.
  - Use Node 24 action majors (`actions/checkout@v7`, `actions/setup-python@v7`, `actions/upload-artifact@v7`, `softprops/action-gh-release@v3`), Python `3.13`, SPDX `license = "MIT"` in `pyproject.toml`, and publish a dedicated versioned release per tag (`vX.Y.Z`).
- **Dockerized openHop deployment**:
  - When openHop Repeater runs in **Docker**, host `openhop-plugin-manager` / `systemctl` commands do not exist.
  - After uploading a wheel, restart **only the plugin** via the openHop Web UI **Plugins** page (Stop → Start / Restart), not the whole container.
  - If `pip install` rejects an uploaded wheel with `is not a supported wheel on this platform`, check for browser duplicate-download suffixes like `__1_.whl` or `(1).whl` that violate PEP 427 naming.
