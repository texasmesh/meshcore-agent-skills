Load the `openhop-plugin-dev` skill before writing any files.

Scaffold and implement a new openHop Repeater plugin:
- Slug: `<my-plugin>`
- Display Name: `<My Plugin>`
- Repo: `<OWNER/openhop-my-plugin>`
- Companion required: `<yes (Virtual Companion TCP 5050) | no>`
- Goal: `<describe what telemetry, alerting, or bot workflow the plugin provides>`

Requirements:
1. Keep `openhop-plugin.json["config"]["defaults"]` and `config.default.json` identical (manifest Schema 1).
2. Store config and `runtime.json` inside `OPENHOP_PLUGIN_DATA` (with `./data` local fallback).
3. Build a CSP-compliant UI (`ui/index.html`, `ui/app.js`, `ui/styles.css`) using only `createElement`/`textContent`/`replaceChildren` (zero `innerHTML` or inline scripts/handlers).
4. Add `tests/test_packaging.py` and run `unittest`, `python -m build --wheel`, and `verify_plugin.py` to confirm everything passes.
