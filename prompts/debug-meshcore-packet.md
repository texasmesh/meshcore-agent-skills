Load the `meshcore-protocol` (and `meshcore-mqtt-capture` if MQTT/JWT is involved) skill before analyzing.

Help me decode and diagnose the following MeshCore artifact:
- Raw packet hex (if any): `<paste hex>`
- Channel name or region scope (if any): `<e.g. #bots or #texas>`
- MQTT topic / JWT / error log (if any): `<paste redacted payload or error>`

Tasks:
1. Decode header (`route_type`, `payload_type`, `payload_ver`), optional 4-byte LE `transport_codes`, packed `path_len` (`hash_size` and `hop_count`), hop hashes, and 8-byte packet deduplication hash using `scripts/decode_packet.py`.
2. Verify any `#hashtag` channel secret (`SHA256("#name")[:16]`) or region scope code (`HMAC-SHA256`).
3. If an MQTT JWT or `/packets` / `/status` payload is provided, check header (`Ed25519`/`JWT`), `v1_{UPPER_PUBKEY}` username, 128-char lowercase hex signature, `exp`/LWT timestamp pitfalls, and IATA validity.
