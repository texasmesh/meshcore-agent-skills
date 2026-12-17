# meshcore-agent-skills

A clean, self-contained collection of **skills, engineering rules, subagents, and a standalone MCP server** for developing MeshCore firmware, Python/CLI bots, MQTT observers/brokers, and openHop Repeater plugins.

Every folder is **drag-and-drop ready**:
- Drop the **entire repo** as a native **Antigravity plugin** (`plugin.json`, `rules/`, `agents/`, `skills/`).
- Or drag-and-drop any individual **`skills/<name>/`** folder, **`rules/AGENTS.md`**, **`agents/*.md`**, or **`mcp/meshcore_mcp_server.py`** directly into Antigravity, Cline, Claude Code, Codex, Gemini CLI, or Cursor.

---

## Drag-and-Drop Locations

| What You're Dropping | Where to Copy / Drag It | Works With |
|---|---|---|
| Whole repo folder (`meshcore-agent-skills/`) | `~/.gemini/config/plugins/meshcore-agent-skills/` | Antigravity (full plugin: skills + rules + subagents) |
| Any `skills/<name>/` folder | `~/.gemini/config/skills/`, `~/.cline/skills/` (or `<repo>/.cline/skills/`), `~/.claude/skills/`, `~/.codex/skills/`, `~/.gemini/skills/`, `~/.cursor/skills/`, or `<repo>/.agents/skills/` | Antigravity, Cline, Claude Code, Codex, Gemini CLI, Cursor |
| `rules/AGENTS.md` | `<your-meshcore-repo>/AGENTS.md` or `<repo>/.clinerules` | Antigravity, Cline, Codex, and any `AGENTS.md`-aware agent |
| `agents/*.md` | `~/.claude/agents/` or plugin `agents/` | Antigravity, Claude Code |
| `mcp/meshcore_mcp_server.py` | Anywhere on disk + `mcp_config.json` / `.mcp.json` | Antigravity, Cline, Claude Code, Cursor, Codex |

Or install skills via the `skills` CLI:

```bash
npx skills add texasmesh/meshcore-agent-skills
```

---

## Contents

### Skills (`skills/`) — 5 Self-Contained Bundles

| Skill | What It Covers | Bundled Files |
|---|---|---|
| [`meshcore-protocol`](./skills/meshcore-protocol/SKILL.md) | Wire packet format, packed `path_len`, transport codes, Ed25519/AES/HMAC crypto, `#hashtag` keys, Companion framing | [`companion-binary-protocol.md`](./skills/meshcore-protocol/references/companion-binary-protocol.md), [`meshcore_tool.py`](./skills/meshcore-protocol/scripts/meshcore_tool.py) |
| [`meshcore-python-cli`](./skills/meshcore-python-cli/SKILL.md) | `meshcore` Python SDK, `meshcore-cli` (`meshcli`), Serial/TCP/BLE bots, additive channels, 135B clamping, UTC scheduling | [`minimal_bot.py`](./skills/meshcore-python-cli/examples/minimal_bot.py) |
| [`meshcore-mqtt`](./skills/meshcore-mqtt/SKILL.md) | `meshcore-packet-capture` observers, Ed25519 JWTs, `meshcore-mqtt-broker` architecture, peering, `$SYS` telemetry, abuse detection, Docker triage | [`verify_jwt.py`](./skills/meshcore-mqtt/scripts/verify_jwt.py), `references/` (6 specs) |
| [`meshcore-firmware-dev`](./skills/meshcore-firmware-dev/SKILL.md) | MeshCore C++ PlatformIO targets, 6 firmware roles, board families, flashing/OTA, GoogleTest, `.clang-format` | — |
| [`openhop-plugin-dev`](./skills/openhop-plugin-dev/SKILL.md) | openHop Repeater plugin scaffolder, verifier, manifest Schema 1, `OPENHOP_PLUGIN_DATA`, CSP-safe UIs, Docker notes | `scripts/`, `references/`, `resources/templates/` |

### Rules, Subagents & Standalone MCP

- [`rules/AGENTS.md`](./rules/AGENTS.md) — Concise always-on MeshCore invariants and skill routing table.
- [`agents/meshcore-reviewer.md`](./agents/meshcore-reviewer.md) — Read-only reviewer for MeshCore protocol, bots, MQTT JWTs/brokers, and openHop plugins.
- [`agents/meshcore-firmware-builder.md`](./agents/meshcore-firmware-builder.md) — PlatformIO build and native GoogleTest runner (`pio test -e native -e native_kiss_modem -vv`).
- [`mcp/meshcore_mcp_server.py`](./mcp/meshcore_mcp_server.py) — Zero-dependency standalone stdio MCP server (`meshcore_decode_packet`, `meshcore_derive_hash_channel`, `meshcore_check_message_length`) + [`mcp_config.example.json`](./mcp/mcp_config.example.json).

---

## Bundled Skill CLI Examples

```bash
python skills/meshcore-protocol/scripts/meshcore_tool.py decode <raw_hex>
python skills/meshcore-protocol/scripts/meshcore_tool.py channel "#bots"
python skills/meshcore-protocol/scripts/meshcore_tool.py scope "#texas" 5 <payload_hex>
python skills/meshcore-protocol/scripts/meshcore_tool.py check-len "Your outbound message"
python skills/meshcore-mqtt/scripts/verify_jwt.py --username v1_<UPPER_PUBKEY> "<jwt>"
```

Licensed under [MIT](./LICENSE).
