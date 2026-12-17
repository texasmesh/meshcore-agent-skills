# MeshCore Engineering Rules

Apply these invariants whenever reading, writing, or reviewing MeshCore code, bots, MQTT observers, openHop plugins, or firmware.

## Core Invariants

- **135-byte UTF-8 outbound text cap**: Clamp or word-split outbound radio/channel text to `<= 135` UTF-8 bytes (`MAX_TEXT_LEN = 160` includes `"SenderName: "`; `MAX_GROUP_DATA_LENGTH = 165` bytes for binary channel datagrams).
- **Preserve `#` and strict channel scoping**: `#` is part of the channel name (`#test` ≠ `test`). Never fall back to slot `0` (`Public`) when a configured channel is missing, never overwrite/delete slot `0`, and provision `#hashtag` channels additively (`SHA256("#name")[:16]`).
- **Decode packed `path_len` bits**: `hash_size = (path_len >> 6) + 1` (`1`, `2`, or `3` bytes/hop; mode `3` is invalid), `hop_count = path_len & 63`, and `path_byte_len = hop_count * hash_size <= 64`.
- **Transport codes are not sender pubkeys**: When `route_type` is `0x00` (`TRANSPORT_FLOOD`) or `0x03` (`TRANSPORT_DIRECT`), 4 bytes of little-endian `transport_codes[2]` precede `path_len`. Never infer a channel sender from hop paths.
- **Monotonic cooldowns**: Initialize rate-limiter `last_sent` timestamps to `None` (never `0.0`) so low-uptime environments do not drop the first send.
- **Embedded C++ discipline**: In firmware, avoid dynamic heap allocation after `setup()` / `begin()` and do not retroactively reformat untouched files.

## Skill Routing

| Task | Skill |
|---|---|
| Wire packet format, crypto, `#hashtag` keys, Companion binary frames | `skills/meshcore-protocol/SKILL.md` |
| `meshcore` Python SDK, `meshcore-cli` (`meshcli`), Serial/TCP/BLE bots | `skills/meshcore-python-cli/SKILL.md` |
| `meshcore-packet-capture`, observer topics, JSON schemas, Ed25519 JWTs | `skills/meshcore-mqtt/SKILL.md` |
| Building, maintaining, peering, or triaging MeshCore MQTT brokers (`meshcore-mqtt-broker`) | `skills/meshcore-mqtt-broker-dev/SKILL.md` |
| MeshCore C++ firmware, PlatformIO environments, boards, flashing, tests | `skills/meshcore-firmware-dev/SKILL.md` |
| openHop Repeater plugins, `OPENHOP_PLUGIN_DATA`, manifest Schema 1, CSP UI | `skills/openhop-plugin-dev/SKILL.md` |
