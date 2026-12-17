# Starter MeshCore MCP Server

A zero-dependency Python 3 stdio MCP server ([meshcore_mcp_server.py](./meshcore_mcp_server.py)) exposing three read-only MeshCore protocol utilities over JSON-RPC 2.0 (newline-delimited stdio):

- `meshcore_decode_packet`: Decode raw MeshCore wire packet hex (`header`, `transport_codes`, packed `path_len`, hops, `packet_hash`, and payload details).
- `meshcore_derive_hash_channel`: Derive the 16-byte secret (hex + base64) and 1-byte channel hash for `Public` or `#hashtag` channels.
- `meshcore_check_message_length`: Measure UTF-8 byte length against MeshCore's 135-byte safe channel cap and 160-byte `MAX_TEXT_LEN`, and return word-boundary chunks when over limit.

## Wiring Into Your Agent

### Antigravity (`~/.gemini/config/mcp_config.json`)

Copy the snippet from [mcp_config.example.json](./mcp_config.example.json) into `~/.gemini/config/mcp_config.json` and replace `/path/to/meshcore-agent-skills` with the absolute path to your local clone.

> [!NOTE]
> This template is intentionally kept under `templates/mcp/` rather than at the repository root so installing `meshcore-agent-skills` as an Antigravity plugin does not auto-launch a local stdio process without your explicit path configuration.

### Claude Code / Cursor / Codex

Add the same `command` and `args` entry under `mcpServers` in `.mcp.json` (Claude Code), `.cursor/mcp.json` (Cursor), or `[mcp_servers.meshcore]` in `~/.codex/config.toml` (Codex).
