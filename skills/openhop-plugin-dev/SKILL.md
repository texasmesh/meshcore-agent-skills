---
name: openhop-plugin-dev
description: >-
  Universal guide, templates, scaffolder, and verifier for setting up, scaffolding, converting
  existing projects into, developing, packaging, testing, and publishing official openHop Repeater
  plugins. Use when setting up an openHop plugin in a new or existing project, creating or
  modifying a plugin (telemetry monitors, bots, radio gateways, sensor stations), wiring
  OPENHOP_PLUGIN_DATA, building wheel packages, validating manifest schema 1 and CSP compliance,
  integrating Web UIs, or connecting to MeshCore Virtual Companions.
---

# Universal openHop Plugin Development Guide

Comprehensive, universal reference for setting up, architecting, developing, packaging, testing, and publishing official plugins for **openHop Repeater** and **MeshCore** (telemetry/hardware monitors, radio bots, bridges/gateways, node management).

---

## Quick Start: Setting Up an openHop Plugin

Use the bundled starter templates ([resources/templates/](./resources/templates/)), scaffolder ([scripts/scaffold_plugin.py](./scripts/scaffold_plugin.py)), and verifier ([scripts/verify_plugin.py](./scripts/verify_plugin.py)) to bootstrap any project cleanly.

### 1. Scaffold a Brand-New Plugin

```bash
python "<SKILL_DIR>/scripts/scaffold_plugin.py" \
  --slug my-plugin \
  --name "My Plugin" \
  --description "Concise plugin summary." \
  --repo "OWNER/openhop-my-plugin" \
  -o ./openhop-my-plugin
```

Add `--no-mesh` if the plugin does not talk to a MeshCore Virtual Companion (omits `meshcore>=2.2.0` from `pyproject.toml`), or `--zero-deps` to scaffold with `dependencies = []` (ideal for zero-dependency stdlib `asyncio` plugins that install instantly offline).

### 2. Wire an Existing Project In-Place

```bash
python "<SKILL_DIR>/scripts/scaffold_plugin.py" \
  --slug my-plugin \
  --name "My Plugin" \
  --repo "OWNER/openhop-my-plugin" \
  --in-place \
  -o .
```

`--in-place` creates only missing openHop files (`openhop-plugin.json`, `config.default.json`, `pyproject.toml`, `catalogue_entry.json`, `.github/workflows/release-plugin.yml`, `openhop_<slug>/`, `ui/`, `tests/test_packaging.py`) and skips existing files unless `--force` is passed.

### 3. Verify Manifest, CSP, Isolated Imports, and Wheel

```bash
python -m unittest discover -s tests -p "test_*.py" -v
python -m build --wheel
python "<SKILL_DIR>/scripts/verify_plugin.py" .
```

### Converting an Existing Python Project into an openHop Plugin

1. **Scaffold `--in-place`**: Run `scaffold_plugin.py --slug <slug> --in-place -o .` to generate the manifest, `pyproject.toml`, package skeleton (`openhop_<slug>/`), CSP-compliant `ui/`, CI workflow, and packaging tests.
2. **Move Application Code Inside `openhop_<slug>/`**: Relocate existing `core/`, `modules/`, or service code under `openhop_<slug>/` and convert all internal imports to package-relative (`from .module import ...`) or full package-qualified (`from openhop_<slug>.module import ...`) imports so the installed wheel never depends on the repository root.
3. **Wire `OPENHOP_PLUGIN_DATA`**: Use `resolve_data_dir()` in `openhop_<slug>/config.py` so `config.json` and `runtime.json` read/write inside `OPENHOP_PLUGIN_DATA` in production (defaulting to `./data` locally), and keep `config.default.json` + `openhop-plugin.json["config"]["defaults"]` strictly identical.
4. **Publish `runtime.json` & Hook `main()`**: Expose your daemon loop via `openhop_<slug>.main:main`, publish dynamic status atomically to `runtime.json` via `RuntimeWriter`, and handle `CommandMailbox` actions (`poll_now`, etc.) without writing `_runtime` into `config.json`.
5. **Verify & Release**: Run `unittest`, `python -m build --wheel`, and `verify_plugin.py .` until every check passes, then push to `main` or tag `vX.Y.Z` to publish the `.whl` via `.github/workflows/release-plugin.yml`.

### Bundled References, Templates & Scripts

- [references/webui-and-packaging.md](./references/webui-and-packaging.md): Atomic writes, Docker gateway discovery, JWT auth, telemetry polling, CSP & Contacts API UI, Command Mailbox IPC, `pyproject.toml`, manual upload timeout vs. Catalogue install, CI/CD, and isolated import tests.
- [references/meshcore-and-alerting.md](./references/meshcore-and-alerting.md): MeshCore `create_tcp`, additive channel provisioning, 135-byte UTF-8 clamping, inbound frame sanitization, priority TX queue, 4-stage outage alerting state machine, encrypted direct alerts, and clean socket shutdown.
- [references/companion-frame-and-ui.md](./references/companion-frame-and-ui.md): Contact-only filtering (`adv_type === 1`), searchable ARIA combobox, multi-recipient `direct_recipients` + migration, `/ws/companion_frame` zero-hop self-advert (`b"\x07"`), `direct_tx` stats verification, and TCP frame client hygiene.
- [scripts/scaffold_plugin.py](./scripts/scaffold_plugin.py): Creates new plugins or adds plugin scaffolding `--in-place`.
- [scripts/verify_plugin.py](./scripts/verify_plugin.py): Validates `openhop-plugin.json` Schema 1, `config.default.json` parity, `pyproject.toml` `[project.scripts]` and `[tool.setuptools.data-files]`, UI CSP rules, isolated `site-packages` imports, and `.whl` contents.
- [resources/templates/](./resources/templates/): Ready-to-render templates for manifests, configs, `pyproject.toml`, `catalogue_entry.json`, `release-plugin.yml`, core Python modules, CSP-compliant `ui/`, and `tests/test_packaging.py`.

---

## 1. Plugin Architecture & System Lifecycle

In openHop Repeater, plugins run as isolated daemon services managed by `openhop-plugin-manager` (either as a host system service on bare-metal installs, or internally inside the openHop Repeater Docker container).

> [!NOTE]
> On Docker deployments, neither host `openhop-plugin-manager` CLI nor `sudo systemctl restart openhop-plugin-manager` exists (`command not found` / `Unit ... not found`). After upgrading a wheel, restart **only the plugin** via the openHop Web UI **Plugins** page (Stop → Start / Restart, or `POST /api/plugins/settings` with `restart: true`)—there is no need to restart the entire Docker container.

```text
/var/lib/openhop_repeater/plugins/<plugin_id>/
├── data/                   # Exported to the plugin process as OPENHOP_PLUGIN_DATA
│   ├── config.json         # Persisted operator configuration (settings ONLY)
│   ├── runtime.json        # Atomic real-time telemetry, bot status, and health metrics
│   └── state.json          # Optional internal persistence (session history, caches, seen IDs)
└── releases/
    └── <version>/          # Currently active release directory
        ├── venv/           # Isolated virtual environment
        ├── share/openhop/plugins/<plugin_id>/
        │   ├── openhop-plugin.json   # Plugin manifest
        │   ├── config.default.json   # Default settings template
        │   └── ui/                   # Web dashboard assets (HTML/JS/CSS)
        └── ...
```

### Critical Architectural Boundaries

1. **Unprivileged Execution, Zero-Dependency Pattern & Fast Installs:**
   - Plugins run as non-root `repeater` inside an isolated `venv` and **cannot** run `sudo apt-get` or edit host daemon configs.
   - Prefer pure-Python libraries (`meshcore`, `requests`, `croniter`, `pyserial`, `psutil`, `paho-mqtt`) to avoid slow C-extension compiles on Raspberry Pi. For fastest, offline-capable installs, use the **zero-dependency pattern** (`dependencies = []` in `pyproject.toml` using Python stdlib `asyncio` + embedded MeshCore frame constants, with optional hardware libs like `pyusb`/`hidapi` isolated under `[project.optional-dependencies]`).
   - openHop's manual wheel upload modal (`POST /plugins/install`) uses Axios's default **10-second browser timeout** without SSE streaming (even while backend `venv` creation completes in ~15–20s), whereas **Catalogue installs** (`POST /plugins/catalogue_install`) get a **180-second timeout + live SSE progress stream**. Keep dependencies lean (or zero) and maintain `catalogue_entry.json` (see [references/webui-and-packaging.md](./references/webui-and-packaging.md#manual-wheel-upload-timeout-vs-catalogue-install)).

2. **Virtual Companion Port Allocation & Docker Gateway Discovery:**
   - openHop allocates **Virtual Companion** TCP ports starting at **`5050`** for the first companion (`127.0.0.1:5050`) and increments sequentially (`5051`, `5052`, ...) as more companions are created. Always make `companion_port` user-configurable in `config.json` and the Web UI (defaulting to `5050`), implement **dual Companion port auto-discovery** (`5050` <-> `5000` fallback), and expose live `active_port`, `node_name`, and `public_key` in `runtime.json`.
   - Inside Docker, `127.0.0.1` refers only to the container. Host daemons (e.g., `apcupsd` on 3551, `gpsd`, `mosquitto`) must bind to `0.0.0.0`, and plugins should auto-discover the host gateway via `/proc/net/route`, `172.17.0.1`, and `host.docker.internal` (see `get_host_candidates` in [references/webui-and-packaging.md](./references/webui-and-packaging.md#docker-bridge-gateway-discovery-configpy)).

3. **Dedicated UI vs. Main Repeater Dashboard:**
   - Plugins with `ui.type: "application"` run standalone at `http://<repeater-ip>:8000/plugins/<plugin-id>/` and embed in openHop via iframe. They do **not** inject HTML widgets into the main repeater dashboard (`/`).

4. **Persistent `data/config.json` Across Upgrades (Config Migration & Escape Hatches):**
   - Wheel upgrades create a new `releases/<version>/` directory **but preserve `data/config.json`**.
   - Changing a default in `config.default.json` or Python code will **not** affect existing installs if the old key is already persisted in `data/config.json`.
   - Always implement explicit migration in `load_settings()` that transforms legacy values in memory **and writes the migrated `config.json` back to disk**, paired with an explicit opt-in escape hatch when disabling noisy legacy defaults (e.g., `explicit_hourly_beacon: true` when auto-migrating legacy `3600 -> 0`).

5. **Hardware Lock Exclusivity, Layered Auto-Discovery & Hot-Upgrade Re-Probing:**
   - System hardware daemons (`apcupsd`, `gpsd`) hold exclusive device locks (`/var/lock/`). Never run interactive CLIs (like `apctest`) or competing raw USB pollers while the daemon is active.
   - Implement **layered auto-discovery**: probe the primary host TCP daemon via Docker-aware candidates -> fall back to read-only Linux `/sys/bus/usb/devices` & `/sys/class/power_supply` (`voltage_now / 1e6`, `time_to_empty_now / 60.0`) -> periodically (~10s) re-probe the primary daemon to **hot-upgrade** to full live telemetry without restarting the plugin.
   - If hardware is detected via Linux sysfs while its host daemon is unreachable, render a clear UI banner with a copyable host setup command rather than crashing.

6. **Never Silently Fall Back to Mock or Simulated Telemetry:**
   - Hardware, sensor, and daemon-backed plugins must **never** silently fabricate placeholder/simulated readings (e.g., fake battery %, load, or runtime) when the physical device or host daemon is unreachable.
   - Always report an explicit disconnected state (`status: "disconnected"` / `"daemon_unreachable"`) with `null` metric values and an actionable setup banner in the Web UI.
   - Keep simulated/mock drivers strictly opt-in behind an explicit development/test flag (`mock_mode: true`, defaulting to `false`).

---

## 2. Repository Structure & Isolated `venv` Imports

```text
openhop-<plugin-slug>/
├── openhop-plugin.json          # Official openHop manifest (schema 1)
├── config.default.json          # Default configuration template (identical to manifest defaults)
├── pyproject.toml               # Build system, console_scripts & wheel data-files
├── README.md                    # Setup, configuration, and radio commands documentation
├── catalogue_entry.json         # Submission entry for openhop-plugin-catalogue
├── .github/workflows/release-plugin.yml
├── <package_slug>/
│   ├── __init__.py              # Defines __version__
│   ├── main.py                  # CLI entrypoint, signal handling, async lifecycle
│   ├── config.py                # Typed settings, validator, migration & deep-merge
│   ├── core/                    # Orchestration, rate limiters & atomic runtime_writer.py
│   ├── mesh/                    # MeshCore client (default port 5050), txqueue & 135B clamping
│   └── modules/                 # Feature-specific collectors / bots / bridges
├── ui/                          # CSP-compliant index.html, app.js, styles.css
└── tests/                       # Config, mesh, module, CSP & isolated import tests
```

### Package-Relative Imports Rule
In openHop's production `venv/lib/python3.x/site-packages/`, **only `<package_slug>`** exists.
- **Strict Rule:** Always use package-relative imports (`from .rate_limiter import ...`, `from ..core.runtime_writer import ...`) or full package-qualified imports (`from <package_slug>.core.rate_limiter import ...`).
- **Anti-Pattern:** Never write bare `from core.xyz import ...`, and **never** wrap imports in `try: from <pkg>.core... except ImportError: from core...` — any missing third-party dependency will hit the fallback and mask the real error as `ModuleNotFoundError: No module named 'core'`.

---

## 3. Official Plugin Manifest (`openhop-plugin.json`) & Data Contract

Upstream `PluginManifest` Schema 1 enforces strict top-level keys (unexpected keys fail validation):

```json
{
  "schema": 1,
  "id": "openhop.<plugin-slug>",
  "name": "Human-Readable Plugin Name",
  "version": "1.0.0",
  "description": "Concise summary of plugin capabilities, radio features, and telemetry.",
  "runtime": {
    "type": "python",
    "entrypoint": "<cli-entrypoint-name>"
  },
  "ui": {
    "type": "application",
    "entry": "ui/index.html"
  },
  "config": {
    "defaults": {
      "core": {
        "companion_host": "127.0.0.1",
        "companion_port": 5050,
        "poll_interval_seconds": 10,
        "log_level": "INFO"
      },
      "modules": {}
    }
  }
}
```

- `manifest["config"]["defaults"]` and `config.default.json` must be **strictly identical**.
- `schema` must be integer `1`; `id` must match `^[a-z0-9][a-z0-9._-]{0,127}$` (no `..`, `/`, `\`); `version` must be SemVer; `runtime.entrypoint` must be a bare console script name (`^[a-zA-Z0-9][a-zA-Z0-9._+-]*$`, no `:`) matching `[project.scripts]` in `pyproject.toml`; and `ui.entry` must be a relative path under `ui/`.
- **Runtime Envelope & Strict Separation (`runtime.json` vs. `config.json`):** Resolve both under `OPENHOP_PLUGIN_DATA` (fallback `./data`). `GET /api/plugins/runtime?id=<id>` returns `{ "id": "...", "exists": true, "runtime": { ... } }` — always unwrap `.runtime` in the Web UI. Write dynamic telemetry atomically to `runtime.json` (`write_atomic_json`). Prefer keeping `_runtime` out of `config.json`; if mirroring `_runtime` into `config.json` for older openHop Repeater compatibility, read `config.json` first, abort the mirror write on read/parse failure, preserve `pending_commands` and all user keys, and always strip `_runtime` and `pending_commands` in Web UI saves.

---

## 4. Domain Checklists (See `references/` for Full Code)

- **Web UI, Command Mailbox & Wheel Packaging** ([references/webui-and-packaging.md](./references/webui-and-packaging.md)):
  - Propagate `pymc_jwt_token` via `Authorization: Bearer` across query params, storage, and iframe parent.
  - Poll `/api/plugins/runtime` first (unwrapping `{ id, exists, runtime }`), falling back to `/api/plugins/settings`; obey strict CSP (no inline `on*=` handlers, no `innerHTML`/`outerHTML`, explicit `!== null && !== undefined` checks so `0` renders cleanly), protect staged user edits (`isDirty` / `hydrated`) from polling overwrites, and expose pure UI helpers via a frozen CSP-safe namespace (`window.__openHop<Plugin>Helpers = Object.freeze(...)`) for automated verification.
  - For DM recipient selection, query `/api/companion/contacts` (fallback `/api/contacts`), filter strictly to chat contacts (`adv_type === 1`, excluding repeaters `2`, room servers `3`, sensors `4`) in a searchable ARIA combobox, persist `direct_recipients` deduplicated by 6-byte prefix (auto-migrating legacy `direct_recipient_pubkey`), offer immediate Test DM via `POST /api/companion/send_text` (or Command Mailbox), and dispatch encrypted DMs sequentially per recipient.
  - Poll the daemon Command Mailbox at `0.5s` (flushing `runtime.json` immediately when handled) paired with UI `pollCommandResult` (`500ms` up to `10s`).
  - For interactive Virtual Companion frames (e.g., zero-hop self-advert, since `/api/send_advert` is repeater-only), send the canonical 1-byte `b"\x07"` frame over `/ws/companion_frame?companion_name=...&token=...`, close immediately, and verify `direct_tx` via `/api/companion/stats?type=packets` ([references/companion-frame-and-ui.md](./references/companion-frame-and-ui.md)).
  - Run isolated subprocess import tests with `PYTHONPATH` cleared and verify single-manifest `.whl` bundles + `entry_points.txt`.
- **MeshCore Radio & Event-Driven Alerting** ([references/meshcore-and-alerting.md](./references/meshcore-and-alerting.md)):
  - Connect to configurable `companion_host:companion_port` (default `5050` with `5000` fallback), parse `RESP_CODE_SELF_INFO` (`node_name`, `public_key`), sync clock via `CMD_SET_DEVICE_TIME`, drain stale queued frames before synchronous commands, note that `CMD_SEND_TXT_MSG` expects `RESP_CODE_SENT (6)` whereas `CMD_SEND_CHANNEL_TXT_MSG` and `CMD_SEND_SELF_ADVERT` expect `RESP_CODE_OK (0)`, and keep per-command TCP timeouts (`3s`–`6s`) shorter than UI mailbox poll windows (`10s`).
  - Provision channels additively without overwriting slots `1..N`, clamp outbound text to **135 UTF-8 bytes**, sanitize inbound sender prefixes, and use a priority TX queue.
  - Default hardware monitors to **silent during normal operation** (`telemetry_beacon_interval_seconds = 0`) using the 4-stage fault state machine (instant fault alert, periodic progress updates strictly during active outage, instant recovery with total duration, debounced `N >= 2` comm-loss alerts).
  - Send private infrastructure alerts strictly via encrypted DM (`send_msg` with 6-byte pubkey prefix) and safely mute if unconfigured rather than broadcasting publicly.

---

## 5. Universal Plugin Scaffolding Recipe

1. **Initialize Manifest (`openhop-plugin.json`)**: Choose ID (`openhop.<slug>`), version, and defaults; copy identically to `config.default.json`.
2. **Build Python Package Core**:
   - `config.py`: Deep-merge defaults, resolve `OPENHOP_PLUGIN_DATA`, auto-migrate legacy `data/config.json` values back to disk, and discover Docker bridge gateways.
   - `runtime_writer.py`: Atomic PID-tagged JSON writing to `runtime.json` + idempotent `CommandMailbox`.
   - `main.py`: Async `SIGINT`/`SIGTERM` shutdown, real hardware/daemon polling (no silent mock telemetry), and runtime publish loop using strictly package-relative imports.
3. **Implement MeshCore Client (if mesh-enabled)**: Configurable `host:port` (default `5050`), additive channels or encrypted DMs, 135-byte clamped priority queue, and event-driven alerting (`telemetry_beacon_interval_seconds = 0`).
4. **Build Semantic Web UI (`ui/`)**: CSP-compliant HTML/JS/CSS with JWT auth, runtime polling, `/api/companion/contacts` selector, and actionable host setup banners when a daemon is unreachable.
5. **Verify & Test (`tests/` + `verify_plugin.py`)**: Manifest Schema 1 & defaults parity, CSP checks, config migration, isolated `site-packages` import test (with `PYTHONPATH` cleared), async event-loop yielding tests, and single-manifest `.whl` check.
6. **Package & Publish**: Keep dependencies pure-Python, build wheel (`python -m build --wheel`), verify with `scripts/verify_plugin.py .`, and publish `catalogue_entry.json` with wheel URL and SHA-256 digest.

### Dockerized openHop Host Notes
- Inside Dockerized openHop Repeater deployments, host `openhop-plugin-manager` and `systemctl` commands do not exist.
- After uploading a new wheel, restart **only the target plugin** from the openHop Web UI **Plugins** page (Stop → Start / Restart) rather than restarting the container.
- If `pip install` rejects an uploaded wheel with `is not a supported wheel on this platform`, check for browser duplicate-download suffixes (such as `__1_.whl` or `(1).whl`) that violate PEP 427 wheel naming.
