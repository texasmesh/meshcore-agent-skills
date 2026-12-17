# meshcore-agent-skills

A clean, self-contained collection of **skills, engineering rules, subagents, and a standalone MCP server** for developing MeshCore firmware, Python/CLI bots, MQTT observers, and openHop Repeater plugins.

Every folder is **drag-and-drop ready**:
- Drop the **entire repo** as a native **Antigravity plugin** (`plugin.json`, `rules/`, `agents/`, `skills/`).
- Or drag-and-drop any individual **`skills/<name>/`** folder, **`rules/AGENTS.md`**, **`agents/*.md`**, or **`mcp/meshcore_mcp_server.py`** directly into your agent or project.

---

## Drag-and-Drop Locations

| What You're Dropping | Where to Copy / Drag It | Works With |
|---|---|---|
| Whole repo folder (`meshcore-agent-skills/`) | `~/.gemini/config/plugins/meshcore-agent-skills/` | Antigravity (full plugin: skills + rules + subagents) |
| Any `skills/<name>/` folder | `~/.gemini/config/skills/`, `~/.claude/skills/`, `~/.codex/skills/`, `~/.gemini/skills/`, `~/.cursor/skills/`, or `<repo>/.agents/skills/` | Antigravity, Claude Code, Codex, Gemini CLI, Cursor |
| `rules/AGENTS.md` | `<your-meshcore-repo>/AGENTS.md` | Any agent reading project `AGENTS.md` |
| `agents/*.md` | `~/.claude/agents/` or plugin `agents/` | Antigravity, Claude Code |
| `mcp/meshcore_mcp_server.py` | Anywhere on disk + `mcp_config.json` / `.mcp.json` | Antigravity, Claude Code, Cursor, Codex |

### Optional 1-Command Sync

```bash
python scripts/install.py --target antigravity-plugin
# Other targets: antigravity-skills | claude | codex | gemini-cli | cursor | project | all
```

Or via `skills` CLI:

```bash
npx skills add texasmesh/meshcore-agent-skills
```

---

## Contents

### Skills (`skills/`) — 6 Self-Contained Bundles

| Skill | What It Covers | Bundled Files |
|---|---|---|
| [`meshcore-protocol`](./skills/meshcore-protocol/SKILL.md) | Wire packet format, packed `path_len`, transport codes, Ed25519/AES/HMAC crypto, `#hashtag` keys, Companion framing | [`companion-binary-protocol.md`](./skills/meshcore-protocol/references/companion-binary-protocol.md), [`meshcore_tool.py`](./skills/meshcore-protocol/scripts/meshcore_tool.py) |
| [`meshcore-python-cli`](./skills/meshcore-python-cli/SKILL.md) | `meshcore` Python SDK, `meshcore-cli` (`meshcli`), Serial/TCP/BLE bots, additive channels, 135B clamping, UTC scheduling | [`minimal_bot.py`](./skills/meshcore-python-cli/examples/minimal_bot.py) |
| [`meshcore-mqtt`](./skills/meshcore-mqtt/SKILL.md) | `meshcore-packet-capture` observers, topics, JSON schemas, Ed25519 JWT auth, presets, and LWT/IATA pitfalls | [`verify_jwt.py`](./skills/meshcore-mqtt/scripts/verify_jwt.py) |
| [`meshcore-mqtt-broker-dev`](./skills/meshcore-mqtt-broker-dev/SKILL.md) | Full MeshCore MQTT broker blueprint, `meshcore-mqtt-broker` maintenance, peering, `$SYS` telemetry, abuse detection, Docker/Portainer triage | `references/` (5 architectural specs) |
| [`meshcore-firmware-dev`](./skills/meshcore-firmware-dev/SKILL.md) | MeshCore C++ PlatformIO targets, 6 firmware roles, board families, flashing/OTA, GoogleTest, `.clang-format` | — |
| [`openhop-plugin-dev`](./skills/openhop-plugin-dev/SKILL.md) | openHop Repeater plugin scaffolder, verifier, manifest Schema 1, `OPENHOP_PLUGIN_DATA`, CSP-safe UIs, Docker notes | `scripts/`, `references/`, `resources/templates/` |

### Rules, Subagents & Standalone MCP

- [`rules/AGENTS.md`](./rules/AGENTS.md) — Concise always-on MeshCore invariants and skill routing table.
- [`agents/meshcore-reviewer.md`](./agents/meshcore-reviewer.md) — Read-only reviewer for MeshCore protocol, bots, MQTT JWTs, and openHop plugins.
- [`agents/meshcore-firmware-builder.md`](./agents/meshcore-firmware-builder.md) — PlatformIO build and native GoogleTest runner (`pio test -e native -e native_kiss_modem -vv`).
- [`mcp/meshcore_mcp_server.py`](./mcp/meshcore_mcp_server.py) — Zero-dependency standalone stdio MCP server (`meshcore_decode_packet`, `meshcore_derive_hash_channel`, `meshcore_check_message_length`) + [`mcp_config.example.json`](./mcp/mcp_config.example.json).

---

## Helper CLI Examples

```bash
python skills/meshcore-protocol/scripts/meshcore_tool.py decode <raw_hex>
python skills/meshcore-protocol/scripts/meshcore_tool.py channel "#bots"
python skills/meshcore-protocol/scripts/meshcore_tool.py scope "#texas" 5 <payload_hex>
python skills/meshcore-protocol/scripts/meshcore_tool.py check-len "Your outbound message"
python skills/meshcore-mqtt/scripts/verify_jwt.py --username v1_<UPPER_PUBKEY> "<jwt>"
```

## Validation & Tests

```bash
python scripts/validate.py
python -m unittest discover -s tests -v
```

CI runs both checks via [`.github/workflows/validate.yml`](./.github/workflows/validate.yml). Licensed under [MIT](./LICENSE).
