# MeshCore Engineering Rules

Apply these invariants whenever reading, writing, or reviewing MeshCore code, bots, MQTT observers, openHop plugins, or firmware.

## Core MeshCore Radio & Protocol Invariants

- **135-byte UTF-8 outbound text cap**: Clamp or word-split every outbound radio/channel message to at most **135 UTF-8 bytes** (`MAX_TEXT_LEN = 160` includes `"SenderName: "` overhead; `MAX_GROUP_DATA_LENGTH = 165` bytes for binary channel datagrams).
- **Preserve `#` and enforce strict channel scoping**: `#` is part of the channel name (`#test` ≠ `test`). Never fall back to slot `0` (`Public`) when a configured channel is missing, and never overwrite or delete slot `0`. Provision `#hashtag` channels additively (`SHA256("#name")[:16]`).
- **Decode packed `path_len` bits properly**: In MeshCore packets (`v1.14+`), `hash_size = (path_len >> 6) + 1` (`1`, `2`, or `3` bytes/hop; mode `3` is invalid), `hop_count = path_len & 63`, and `path_byte_len = hop_count * hash_size <= 64`. Never treat `path_len` as a raw byte count without checking bits 6–7.
- **Transport codes are not sender pubkeys**: When `route_type` is `0x00` (`TRANSPORT_FLOOD`) or `0x03` (`TRANSPORT_DIRECT`), 4 bytes of little-endian `transport_codes[2]` follow the 1-byte header before `path_len`. Never infer a channel message's original sender from hop paths.
- **Monotonic clocks for rate limiters**: Initialize `last_sent` timestamps to `None` (not `0.0`) so freshly started containers or CI runners (`time.monotonic() < cooldown`) do not silently block the first send.
- **Embedded C++ discipline**: In MeshCore firmware, avoid dynamic heap allocation after `setup()` / `begin()`, respect `.clang-format` (2-space indent, 110-char limit, `Attach` braces), and do not retroactively reformat untouched files.

## Skill Routing

Load the matching skill before designing or editing in any of these areas:

| Area / Task | Skill |
|---|---|
| Wire packet format, headers, crypto, MACs, `#hashtag` keys, Companion binary frames | `skills/meshcore-protocol/SKILL.md` |
| `meshcore` Python library, `meshcore-cli` (`meshcli`), Serial/TCP/BLE bots | `skills/meshcore-python-cli/SKILL.md` |
| `meshcore-packet-capture`, `meshcore-mqtt-broker`, Ed25519 JWTs, MQTT topics & presets | `skills/meshcore-mqtt-capture/SKILL.md` |
| MeshCore C++ firmware, PlatformIO environments, boards, flashing, native unit tests | `skills/meshcore-firmware-dev/SKILL.md` |
| openHop Repeater plugins, `OPENHOP_PLUGIN_DATA`, manifest Schema 1, CSP-safe Web UIs | `skills/openhop-plugin-dev/SKILL.md` |
| MeshHub (`MeshCore-Bot` & `meshhub-bot-openhop`) dual-repo parity & deployment rules | `skills/meshhub-bot-dev/SKILL.md` |
