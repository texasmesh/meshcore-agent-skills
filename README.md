# meshcore-agent-skills

A cross-agent collection of **skills, engineering rules, subagents, prompt templates, protocol utilities, and a starter MCP server** for developing MeshCore firmware, Python/CLI bots, MQTT observers, and openHop Repeater plugins.

Built using the open [`SKILL.md`](https://agentskills.io) standard so it works across **Antigravity**, **Claude Code**, **OpenAI Codex**, **Gemini CLI**, and **Cursor** — while also shipping as a ready-to-install native **Antigravity plugin** (`plugin.json`, `rules/AGENTS.md`, `agents/`, `skills/`).

---

## Quick Install

### Option 1: Install Script (Antigravity, Claude Code, Codex, Gemini CLI, Cursor, or Project `.agents/`)

Clone the repository and run the installer (`python3`, PowerShell, or POSIX shell):

```bash
git clone https://github.com/texasmesh/meshcore-agent-skills.git
cd meshcore-agent-skills

# Install as an Antigravity plugin (~/.gemini/config/plugins/meshcore-agent-skills)
python scripts/install.py --target antigravity-plugin

# Or install into Claude Code (~/.claude/skills + ~/.claude/agents)
python scripts/install.py --target claude

# Or install into Codex / Gemini CLI / Cursor / project .agents/
python scripts/install.py --target codex
python scripts/install.py --target gemini-cli
python scripts/install.py --target cursor
python scripts/install.py --target project --dest /path/to/your-repo
```

Windows PowerShell and POSIX shell wrappers are included:

```powershell
.\scripts\install.ps1 -Target antigravity-plugin
```

```sh
./scripts/install.sh --target antigravity-plugin
```

Use `--mode link` to symlink/junction instead of copying, `--skill <name>` to select individual skills, `--dry-run` to preview, `--force` to update an existing install, or `--uninstall` to remove it.

### Option 2: `skills` CLI

```bash
npx skills add texasmesh/meshcore-agent-skills
```

---

## What's Included

### Skills (`skills/`)

| Skill | Purpose | Bundled Scripts & References |
|---|---|---|
| [`meshcore-protocol`](./skills/meshcore-protocol/SKILL.md) | Over-the-air packet layout, packed `path_len`, transport codes, Ed25519/AES/HMAC crypto, `#hashtag` keys, and Companion binary frames | [`packet-and-crypto-spec.md`](./skills/meshcore-protocol/references/packet-and-crypto-spec.md), [`companion-binary-protocol.md`](./skills/meshcore-protocol/references/companion-binary-protocol.md), [`decode_packet.py`](./skills/meshcore-protocol/scripts/decode_packet.py) |
| [`meshcore-python-cli`](./skills/meshcore-python-cli/SKILL.md) | Async `meshcore` Python library, `meshcore-cli` (`meshcli`), Serial/TCP/BLE setup, additive channels, 135B clamping, and repeater admin | [`meshcore-py-api.md`](./skills/meshcore-python-cli/references/meshcore-py-api.md), [`minimal_bot.py`](./skills/meshcore-python-cli/examples/minimal_bot.py) |
| [`meshcore-mqtt-capture`](./skills/meshcore-mqtt-capture/SKILL.md) | `meshcore-packet-capture` & `meshcore-mqtt-broker` configuration, MQTT topics, Ed25519 JWT auth, subscriber roles, and LWT/IATA pitfalls | [`topics-jwt-and-schemas.md`](./skills/meshcore-mqtt-capture/references/topics-jwt-and-schemas.md), [`verify_jwt_claims.py`](./skills/meshcore-mqtt-capture/scripts/verify_jwt_claims.py) |
| [`meshcore-firmware-dev`](./skills/meshcore-firmware-dev/SKILL.md) | MeshCore C++ PlatformIO workflows, 6 firmware roles, `build.sh`, native GoogleTest suites, `.clang-format`, and flashing guides | [`boards-and-flashing.md`](./skills/meshcore-firmware-dev/references/boards-and-flashing.md) |
| [`openhop-plugin-dev`](./skills/openhop-plugin-dev/SKILL.md) | Scaffolding, packaging, manifest Schema 1 parity, `OPENHOP_PLUGIN_DATA`, CSP-safe Web UIs, and verification for openHop Repeater plugins | [`scaffold_plugin.py`](./skills/openhop-plugin-dev/scripts/scaffold_plugin.py), [`verify_plugin.py`](./skills/openhop-plugin-dev/scripts/verify_plugin.py), templates & references |
| [`meshhub-bot-dev`](./skills/meshhub-bot-dev/SKILL.md) | Dual-repo parity (`MeshCore-Bot` daemon & `meshhub-bot-openhop` plugin), UTC-safe scheduling, and Dockerized openHop updates | — |

### Rules & Drop-In Templates

- [`rules/AGENTS.md`](./rules/AGENTS.md) — Concise always-on MeshCore protocol invariants and skill router loaded automatically when installed as an Antigravity plugin.
- [`templates/rules/AGENTS.meshcore-tool.md`](./templates/rules/AGENTS.meshcore-tool.md) — Drop-in `AGENTS.md` for MeshCore Python/JS/Go tools and bots.
- [`templates/rules/AGENTS.meshcore-firmware.md`](./templates/rules/AGENTS.meshcore-firmware.md) — Drop-in `AGENTS.md` for MeshCore C++ / PlatformIO firmware repositories.

### Subagents (`agents/`)

- [`meshcore-protocol-reviewer.md`](./agents/meshcore-protocol-reviewer.md) — Read-only reviewer auditing 135B caps, channel scoping, packed `path_len`, transport codes, and MQTT JWTs.
- [`meshcore-firmware-builder.md`](./agents/meshcore-firmware-builder.md) — PlatformIO target builder and native GoogleTest runner (`pio test -e native -e native_kiss_modem -vv`).
- [`openhop-plugin-auditor.md`](./agents/openhop-plugin-auditor.md) — Audits openHop plugins for Schema 1 parity, `OPENHOP_PLUGIN_DATA`, CSP compliance, and wheel isolation.

### Prompt Templates (`prompts/`)

Copy-paste task starters in [`prompts/`](./prompts/README.md):
- [`new-meshcore-bot.md`](./prompts/new-meshcore-bot.md)
- [`new-openhop-plugin.md`](./prompts/new-openhop-plugin.md)
- [`debug-meshcore-packet.md`](./prompts/debug-meshcore-packet.md)
- [`add-firmware-variant.md`](./prompts/add-firmware-variant.md)

### Starter MCP Server (`templates/mcp/`)

A zero-dependency Python 3 stdio MCP server ([`templates/mcp/meshcore_mcp_server.py`](./templates/mcp/meshcore_mcp_server.py)) exposing `meshcore_decode_packet`, `meshcore_derive_hash_channel`, and `meshcore_check_message_length`. See [`templates/mcp/README.md`](./templates/mcp/README.md) and [`templates/mcp/mcp_config.example.json`](./templates/mcp/mcp_config.example.json) to connect it to your agent.

---

## Helper CLI Examples

```bash
# Decode a raw MeshCore packet hex string
python skills/meshcore-protocol/scripts/decode_packet.py decode <raw_hex>

# Derive a #hashtag channel's 16-byte secret and 1-byte hash
python skills/meshcore-protocol/scripts/decode_packet.py channel "#bots"

# Compute a region transport scope code (HMAC-SHA256)
python skills/meshcore-protocol/scripts/decode_packet.py scope "#texas" 5 <payload_hex>

# Validate an Ed25519 MQTT observer JWT offline
python skills/meshcore-mqtt-capture/scripts/verify_jwt_claims.py --username v1_<UPPER_PUBKEY> "<jwt>"
```

---

## Validating & Contributing

Run the repository validator and unit test suite before opening a PR:

```bash
python scripts/validate_collection.py
python -m unittest discover -s tests -v
```

CI automatically runs both checks on every push to `main` and every pull request via [`.github/workflows/validate.yml`](./.github/workflows/validate.yml).

## License

[MIT](./LICENSE)
