# MeshCore Tool & Bot Engineering Rules

Drop-in `AGENTS.md` template for MeshCore Python, TypeScript, or Go applications (bots, CLI tools, MQTT observers, and openHop plugins).

## Radio & Channel Invariants

- **135-byte UTF-8 outbound text cap**: Clamp or word-split every outbound radio/channel message to at most **135 UTF-8 bytes**. Keep binary `PAYLOAD_TYPE_GRP_DATA` payloads `<= 165` bytes and Companion frames `<= 176` bytes.
- **Preserve `#` and enforce strict channel scoping**: `#` is part of the channel name (`#test` ≠ `test`). Never fall back to slot `0` (`Public`) when a configured channel is missing, and never overwrite or delete slot `0`. Provision `#hashtag` channels additively (`SHA256("#name")[:16]`).
- **Sender parsing & mentions**: Format mentions as `@[SenderName]`; support emojis anywhere in sender names; never infer a channel message's sender from hop paths; never fuzzy-match distinct names or pubkeys.
- **Packed `path_len` & transport codes**: Decode `hash_size = (path_len >> 6) + 1` (reject mode `3`), `hop_count = path_len & 63`, and `path_byte_len = hop_count * hash_size <= 64`. On `route_type` `0x00` (`TRANSPORT_FLOOD`) and `0x03` (`TRANSPORT_DIRECT`), skip 4 bytes of little-endian `transport_codes[2]` before reading `path_len`.

## Concurrency, Rate Limits & Auth

- **Serialize companion commands**: Guard `mc.commands.*` or TCP frame exchanges with an async lock so concurrent tasks do not interleave frames.
- **Monotonic cooldowns**: Initialize `last_sent` timestamps to `None` (never `0.0`) so low-uptime environments do not drop the first send.
- **MQTT Ed25519 JWTs**: Format signatures as 128 lowercase hex chars (not base64url), authenticate as `v1_{UPPER_64_HEX_PUBKEY}`, set `origin_id` to match `{PUBLIC_KEY}`, and use a valid IATA (never `LOC` or `XXX` on `meshcore-mqtt-broker`).
