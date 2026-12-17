# openHop Web UI, Data Contracts, Wheel Packaging & Testing Reference

Detailed recipes linked from [SKILL.md](../SKILL.md).

---

## 1. Atomic Writes & Docker Gateway Discovery

### Atomic Writes Pattern (`runtime_writer.py`)
Always write to a PID-tagged temporary file in the same directory and rename (`os.replace` / `Path.replace`) to guarantee atomic updates without reader race conditions:

```python
import json
import os
from pathlib import Path
from typing import Any

def write_atomic_json(filepath: Path, payload: dict[str, Any]) -> None:
    filepath.parent.mkdir(parents=True, exist_ok=True)
    temp_path = filepath.parent / f".{filepath.stem}.{os.getpid()}.tmp"
    temp_path.write_text(json.dumps(payload, indent=2), encoding="utf-8")
    temp_path.replace(filepath)
```

### Layered Hardware Auto-Discovery & Hot-Upgrade Re-Probing
When monitoring host hardware (e.g., APC UPS via `apcupsd` NIS or USB HID), implement a **layered driver discovery** order and periodic hot-upgrade check:
1. **Primary Host Daemon (`nis` / TCP):** Probe all Docker-aware `get_host_candidates(primary_host)` addresses for the host daemon (`apcupsd` on port `3551`).
2. **Optional Turnkey Supervisor (bare-metal / root):** Attempt to configure and start/install the daemon only if permissions allow; never crash when running unprivileged or inside Docker.
3. **Read-Only Linux Sysfs / Kernel Fallback (`usb_hid` + `/sys/class/power_supply`):**
   - Scan `/sys/bus/usb/devices` (`idVendor`, `idProduct`, `product`, `manufacturer`, `serial`) and `/dev/usb/hiddev*` to detect hardware presence and render an actionable setup banner in the Web UI.
   - Read kernel `hid-generic` `/sys/class/power_supply/*` nodes (`type == "UPS"`), converting Linux units accurately (`voltage_now` microvolts -> `/ 1e6`, `time_to_empty_now` seconds -> `/ 60.0`).
4. **Periodic Primary Daemon Re-Probe (Hot-Upgrade):** While running on the fallback sysfs/USB driver, re-probe `get_host_candidates()` every ~`10s` inside `poll_once()` so starting `apcupsd` on the host automatically hot-upgrades the plugin to full live daemon telemetry without restarting the plugin.
### Docker Bridge Gateway Discovery (`config.py`)
When openHop runs inside Docker, `127.0.0.1` inside the container refers only to the container itself. Host OS daemons (e.g., `apcupsd` on port 3551, `gpsd`, `mosquitto`) must bind to `0.0.0.0`, and the plugin should probe the Linux default route gateway in `/proc/net/route`, `172.17.0.1`, and `host.docker.internal`:

```python
import socket
import struct
from pathlib import Path

def get_host_candidates(primary_host: str = "127.0.0.1") -> list[str]:
    hosts = [primary_host]
    if primary_host in ("127.0.0.1", "localhost"):
        try:
            route_path = Path("/proc/net/route")
            if route_path.is_file():
                for line in route_path.read_text(encoding="utf-8").splitlines()[1:]:
                    fields = line.strip().split()
                    if len(fields) >= 3 and fields[1] == "00000000":
                        gw_ip = socket.inet_ntoa(struct.pack("<L", int(fields[2], 16)))
                        if gw_ip not in hosts and gw_ip != "0.0.0.0":
                            hosts.append(gw_ip)
        except Exception:
            pass
        for cand in ("172.17.0.1", "host.docker.internal"):
            if cand not in hosts:
                hosts.append(cand)
    return hosts
```

---

## 2. Web UI & Frontend Integration Standards

### openHop JWT Authentication (`app.js`)
openHop passes a signed JWT token for API calls. Extract and propagate it across query params, `localStorage`, `sessionStorage`, and parent window (iframe embedding):

```javascript
const PLUGIN_ID = "openhop.<plugin-slug>";

function getJwtToken() {
  try {
    const urlParams = new URLSearchParams(window.location.search);
    const queryToken = urlParams.get("token");
    if (queryToken) {
      window.localStorage.setItem("pymc_jwt_token", queryToken);
      return queryToken;
    }
    return window.localStorage.getItem("pymc_jwt_token") ||
           window.localStorage.getItem("token") ||
           window.sessionStorage.getItem("pymc_jwt_token") ||
           (window.parent?.localStorage?.getItem("pymc_jwt_token")) || "";
  } catch (_) {}
  return "";
}

async function apiFetch(url, options = {}) {
  const headers = new Headers(options.headers || {});
  headers.set("Accept", "application/json");
  const token = getJwtToken();
  if (token) {
    headers.set("Authorization", `Bearer ${token}`);
  }
  const response = await fetch(url, { ...options, headers, cache: "no-store" });
  if (response.status === 401) {
    showNotification("Authentication required or openHop session expired.", "error");
  }
  return response;
}
```

### Dual-Endpoint Telemetry Polling Fallback (Envelope Unwrapping)
`GET /api/plugins/runtime?id=<id>` returns `{ "id": "<id>", "exists": true, "runtime": { ... } }` — always unwrap `.runtime` first; fallback to `/api/plugins/settings` if the runtime endpoint has not populated yet:

```javascript
async function fetchPluginTelemetry() {
  try {
    const res = await apiFetch(`/api/plugins/runtime?id=${encodeURIComponent(PLUGIN_ID)}`);
    if (res.ok) {
      const data = await res.json();
      const rt = data?.runtime && typeof data.runtime === "object" ? data.runtime : data;
      if (data?.exists !== false && rt && typeof rt === "object" && Object.keys(rt).length > 0) {
        return rt;
      }
    }
  } catch (_) {}

  try {
    const res = await apiFetch(`/api/plugins/settings?id=${encodeURIComponent(PLUGIN_ID)}`);
    if (res.ok) {
      const data = await res.json();
      return data?.config?._runtime || data?.saved?._runtime || data?.config || null;
    }
  } catch (_) {}
  return null;
}
```

### UI Security & CSP Compliance
- **No Inline Handlers:** Prohibit `onclick`, `onchange`, etc., in HTML. Bind events programmatically with `addEventListener`.
- **No `innerHTML` / `outerHTML`:** Build all dynamic nodes using `document.createElement`, `textContent`, and `classList` to prevent XSS.
- **Zero Value Formatting:** Never use `if (val > 0)` for numbers or percentages, as `0` (e.g. 0 hops, 0% battery load, 0 SNR) evaluates to falsy. Use `if (val !== null && val !== undefined)`.

### Encrypted Direct Message Recipient Selector, Setup Banners & Contacts API
When a plugin sends encrypted direct alerts or reports to operator nodes:
- **Searchable Contact-Only ARIA Combobox:** Query `/api/companion/contacts` (fallback `/api/contacts`) via `apiFetch()` and filter strictly to `adv_type === 1` chat contacts (`isChatContact` in [companion-frame-and-ui.md](./companion-frame-and-ui.md#strict-contact-filter-ischatcontact)).
- **Dirty-State & Multi-Recipient Management:** Maintain `savedRecipients`, `stagedRecipients`, `recipientsHydrated`, and `isDirty` so periodic runtime polling never overwrites un-saved edits. Pair the combobox with a manual hex public key input (`>= 12` hex chars / 6 bytes) + optional label, and persist `direct_recipients` deduplicated by 6-byte prefix alongside mirrored `direct_recipient_pubkey` / `direct_recipient_name`.
- **Config Save Discipline:** When saving via `POST /api/plugins/settings` (`{ id: PLUGIN_ID, config: cfg, restart: true }`), auto-commit any pending manual input first, always `delete cfg._runtime` and `delete cfg.pending_commands` before posting, and enforce migrated setting invariants (e.g., `telemetry_beacon_interval_seconds = 0`).
- **Immediate "Send Test DM" Verification:** Dispatch test DMs directly via `POST /api/companion/send_text` (`{ pub_key, text }`) across all staged recipients (or via Command Mailbox) with per-recipient success/partial-failure feedback.
- **Copyable Setup Command Banners:** When host hardware is detected while its host daemon is unreachable, show a notice banner containing the exact copyable install/config command (`navigator.clipboard.writeText(...)` with a 2-second `"Copied!"` confirmation).

---

## 3. Bidirectional IPC: Command Mailbox Pattern

Because the Web UI communicates with openHop via REST, dispatch asynchronous administrative actions (e.g., "Poll Now", "Run Test", "Start Net", "Broadcast Advert") via an idempotent command mailbox:

1. **Web UI** appends a bounded command (`existing.slice(-9)`) to `config.json` with a unique ID (`restart: false`) and polls `runtime.json` (`pollCommandResult(cmdId, 10000)` every `500ms`) for matching `cmd_results`:
   ```json
   {
     "pending_commands": [
       { "id": "cmd_1700000000_abc", "type": "poll_now", "timestamp": 1700000000 }
     ]
   }
   ```
2. **Daemon** polls `pending_commands` every `0.5s` (decoupled from the `3.0s` runtime publish cadence), **scrubs `pending_commands` from `config.json` atomically before executing** (preventing crash/restart replay loops), deduplicates against bounded processed IDs (`maxlen=100`–`200`), executes the action, records bounded `cmd_results` (last `20`), and **flushes `runtime.json` immediately**:
   ```json
   {
     "cmd_results": [
       { "id": "cmd_1700000000_abc", "type": "poll_now", "ok": true, "message": "OK", "timestamp": 1700000002 }
     ]
   }
   ```
3. **Safe `_runtime` Mirroring (Optional Legacy Fallback):** Prefer publishing telemetry exclusively to `runtime.json`. If mirroring `_runtime` into `config.json` for older openHop hosts, read `config.json` first, abort the mirror write on read/parse failure, and preserve `pending_commands` and all user configuration keys.

---

## 4. Wheel Packaging Specification (`pyproject.toml`)

Configure `setuptools` to bundle Python code and data files into a single `.whl` package without duplicating manifests:

```toml
[build-system]
requires = ["setuptools>=68.0", "wheel"]
build-backend = "setuptools.build_meta"

[project]
name = "openhop-<plugin-slug>"
version = "1.0.0"
description = "Concise description of the openHop plugin."
readme = "README.md"
requires-python = ">=3.10"
dependencies = [
    "meshcore>=2.2.0",
    "requests>=2.31.0",
]

[project.scripts]
<cli-entrypoint> = "<package_slug>.main:main"

[tool.setuptools.packages.find]
where = ["."]
include = ["<package_slug>*"]

[tool.setuptools.data-files]
"share/openhop/plugins/openhop.<plugin-slug>" = [
    "openhop-plugin.json",
    "config.default.json",
]
"share/openhop/plugins/openhop.<plugin-slug>/ui" = [
    "ui/index.html",
    "ui/app.js",
    "ui/styles.css",
]
```

### Manual Wheel Upload Timeout vs. Catalogue Install
- openHop's manual **Install plugin wheel** upload (`POST /plugins/install`) uses Axios's default **10-second browser timeout** without SSE progress streaming, even though backend `venv` creation continues asynchronously (~15–20s on Raspberry Pi).
- By contrast, **Catalogue installs** (`POST /plugins/catalogue_install`) use a **180-second timeout** and open the live SSE progress stream.
- **Best Practices:**
  1. Keep `dependencies` minimal and **pure-Python** (avoid packages requiring native C-extension compilation during `pip install` on Raspberry Pi).
  2. Document in your plugin `README.md` that a 10-second `Network error` during manual wheel upload is a browser timeout — refreshing the Plugins page after ~15–20 seconds reveals the installed plugin.
  3. Maintain an up-to-date `catalogue_entry.json` (with wheel URL and SHA-256) so operators can use the 180s streaming Catalogue installer.
  4. **PEP 427 browser-rename pitfall:** Downloading the same `.whl` twice in a browser appends `(1)` or `__1_` (e.g., `...py3-none-any__1_.whl`), causing `pip install` to reject it with `is not a supported wheel on this platform`. Rename back to the exact wheel filename before uploading, and after upgrading on Docker restart **only the plugin** in the openHop Web UI **Plugins** page.

### Zero-Dependency Wheel Pattern (`dependencies = []`)
For maximum install speed (< 10s manual upload timeout) and offline Raspberry Pi installs, you can keep `dependencies = []` in `pyproject.toml` by:
- Using Python stdlib `asyncio` TCP streams (`asyncio.open_connection`) with embedded MeshCore protocol constants (see [companion-frame-and-ui.md](./companion-frame-and-ui.md#4-zero-dependency-python-tcp-client-layouts--command-mailbox-hygiene)).
- Moving optional native/hardware packages (`pyusb`, `hidapi`) into `[project.optional-dependencies]` so default `pip install <wheel>` needs zero network fetches or C-compiler builds.

### Strict Manifest Regex & Wheel Verification
Upstream `openhop_core` enforces strict manifest format contracts:
- `schema`: integer `1`
- `id`: `^[a-z0-9][a-z0-9._-]{0,127}$` (no `..`, `/`, `\`)
- `version`: SemVer (`^[0-9]+\.[0-9]+\.[0-9]+([+-][a-zA-Z0-9.-]+)?$`)
- `runtime.entrypoint`: bare console script name (`^[a-zA-Z0-9][a-zA-Z0-9._+-]*$`, no `:`)
- `ui.entry`: relative path under `ui/` (never starting with `/`)

Verify the built `.whl` file before releasing (or run `../scripts/verify_plugin.py .`):
```bash
python -m build --wheel
python -c "
import glob, zipfile
whl = sorted(glob.glob('dist/*.whl'))[-1]
with zipfile.ZipFile(whl) as z:
    names = [n.replace('\\\\', '/') for n in z.namelist()]
    manifests = [n for n in names if n.endswith('openhop-plugin.json')]
    assert len(manifests) == 1, f'Duplicate manifests found: {manifests}'
    assert any(n.endswith('share/openhop/plugins/<plugin_id>/openhop-plugin.json') for n in manifests)
    assert any(n.endswith('entry_points.txt') for n in names), 'Missing entry_points.txt'
    assert any(n.endswith('ui/index.html') for n in names), 'Missing UI entrypoint'
print('Wheel structure verified successfully!')
"
```

### REST API Wheel Install & Enable (`curl`)
```bash
curl -X POST -H "Authorization: Bearer $TOKEN" \
  -F "wheel=@dist/<package_slug>-<version>-py3-none-any.whl" \
  http://127.0.0.1:8000/api/plugins/install

curl -X POST -H "Authorization: Bearer $TOKEN" \
  -H "Content-Type: application/json" \
  -d '{"id":"openhop.<plugin-slug>"}' \
  http://127.0.0.1:8000/api/plugins/enable
```

---

## 5. CI/CD & Automated Testing Best Practices

### GitHub Actions Workflows (`release-plugin.yml`)
- **Node 24 Action Majors & Python 3.13:** Use current Node 24-native action majors (`actions/checkout@v7`, `actions/setup-python@v7` with `python-version: "3.13"`, `actions/upload-artifact@v7`, `softprops/action-gh-release@v3`) and SPDX `license = "MIT"` in `pyproject.toml`. Do not set `ACTIONS_RUNNER_FORCE_ACTIONS_NODE_VERSION: "node24"` in `env:`.
- **Dedicated Per-Version Releases:** Read `version` from `openhop-plugin.json`, check `gh release view "v${VERSION}"`, and publish a dedicated versioned release (`v${VERSION}`) instead of overwriting a single rolling `latest` release.
- **Test Runners:** Both stdlib `unittest` (`python -m unittest discover -s tests`) and `pytest` + `pytest-asyncio` (`asyncio_mode = "auto"` in `pyproject.toml`) work cleanly; keep zero-dependency runtime packages testable without extra runtime deps.

### Backward-Compatible Event Listener Signatures
When extending internal event callbacks with an optional parameter (e.g., adding `message` to `listener(event_name, data, message)`), invoke with a `TypeError` fallback to `listener(event_name, data)` so existing tests and third-party hooks remain compatible.

### Monotonic Clock Initialization in Rate Limiters
Initialize `last_sent` timestamps in rate limiters to `None` (never `0.0`), because fresh CI VMs can have `time.monotonic() < cooldown` and falsely block the first send.

### Async Event Loop Yielding in Tests
When unit testing asynchronous handlers that submit messages with `wait=False` to background TX queues or worker loops, yield control before asserting counts:

```python
# Dispatch test message to handler
await handler.on_message({"sender": "Alice", "text": "PING", "channel": "#test", "hops": 1})

# Yield event loop so background queue worker can dispatch
await asyncio.sleep(0.05)

# Assertions evaluate deterministically across fast CI runners and local OSes
self.assertEqual(len(sent_messages), 1)
```

### Isolated `site-packages` Import Regression Test
Every openHop plugin test suite should include an isolated import test that copies `<package_slug>` into a temporary directory, clears `PYTHONPATH` so repository-root modules cannot leak into `sys.path`, and verifies the entry point imports cleanly:

```python
def test_packaged_imports_without_repo_root(self):
    """Ensure the installed wheel package does not rely on root-level folders on sys.path."""
    import os, shutil, subprocess, sys, tempfile
    from pathlib import Path

    repo_root = Path(__file__).resolve().parent.parent
    pkg_dir = repo_root / "<package_slug>"

    with tempfile.TemporaryDirectory() as tmp:
        shutil.copytree(pkg_dir, Path(tmp) / "<package_slug>")
        env = {k: v for k, v in os.environ.items() if k != "PYTHONPATH"}
        env["PYTHONPATH"] = ""
        res = subprocess.run(
            [sys.executable, "-c", "import <package_slug>.main; print('IMPORT_OK')"],
            cwd=tmp,
            env=env,
            capture_output=True,
            text=True,
        )
        self.assertEqual(res.returncode, 0, f"Isolated import failed:\n{res.stderr}")
        self.assertIn("IMPORT_OK", res.stdout)
```
