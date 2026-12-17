---
name: meshcore-mqtt
description: >-
  Self-contained guide for MeshCore MQTT observers (meshcore-packet-capture) and brokers
  (meshcore-mqtt-broker). Use when configuring observer TOML/env settings, debugging
  Ed25519 JWT authentication, validating MQTT topics and JSON schemas, choosing
  MeshCore broker presets, or diagnosing LWT/session/IATA pitfalls.
---

# MeshCore MQTT Observer & Broker Guide

Self-contained reference for `meshcore-packet-capture` observers and `meshcore-mqtt-broker` deployments.

## 1. Observer Config & Transports (`meshcore-packet-capture`)

- **CLI**: `python -m meshcore_packet_capture [--output FILE] [--verbose] [--debug] [--no-mqtt] [--config PATH ...]`
- **Config Precedence**: `PACKETCAPTURE_*` env vars > TOML (`/etc/meshcore-packet-capture/config.toml` + `config.d/*.toml`, or `--config`, merging `[[broker]]` by `name`) > `.env.local` > `.env`.
- **Subscriptions & QoS**: Subscribes to `RX_LOG_DATA`, `RAW_DATA`, `STATUS_RESPONSE`, `DISCONNECTED` (`PACKETCAPTURE_DRAIN_MESSAGES=true` drains messages via `start_auto_message_fetching()`). `safe_publish()` forces `qos=1` down to `qos=0` to prevent retry storms. WebSockets use `ws_set_options(path="/")` and `120s` keepalive (`60s` TCP).
- **Presets**: LetsMesh (US/EU), Waev (`token_ttl=3600`, `retain=false`), MeshMapper, Meshomatic, MeshRank, and regional community brokers. Never add `meshtastic.org` presets.

## 2. Topics, IATA Rules & JSON Schemas

- **Observer topics**: `meshcore/{IATA}/{PUBLIC_KEY}/{status,packets,decoded,debug}` (`raw` is opt-in only in `meshcore-packet-capture`; `{PUBLIC_KEY}` is 64 uppercase hex chars).
- **IATA validation**: `meshcore-mqtt-broker` validates `{IATA}` via `airport-utils` (or `test`). `LOC`/`XXX` cause disconnect; LetsMesh skips connecting if IATA is unset/`LOC`.
- **Client topics (`ENABLE_CLIENT_TOPICS=true`)**: `meshcore/client/{lowercase_64_hex_pubkey}/{packets,rf,regions,names,uplink}` (8 KiB max, non-retained, burst `150`, `5/s`).

### `/packets`, `/raw`, and `/status` Schemas

```json
// /packets
{
  "origin": "MyObserver", "origin_id": "UPPER_64_HEX_PUBKEY",
  "timestamp": "2026-01-01T00:00:00Z", "type": "PACKET", "direction": "rx",
  "time": "00:00:00", "date": "01/01/2026", "len": "42",
  "packet_type": "5", "route": "F", "payload_len": "39",
  "raw": "UPPER_RAW_HEX", "SNR": "8.5", "RSSI": "-92",
  "hash": "16_CHAR_UPPER_HASH", "path": "A1,B2"
}
// /raw: {"origin", "origin_id", "timestamp", "type": "RAW", "data": "UPPER_RAW_HEX"}
// /status: {"status": "online"|"offline", "timestamp", "origin", "origin_id", "model", "firmware_version", "radio": "freq,bw,sf,cr", "client_version", "stats": {...}}
```
(`route` is `"F"`, `"D"`, `"T"`, or `"U"`; `path` is included when `route == "D"`.)

## 3. `meshcore-mqtt-broker` Ports, Security & Roles

- **Ports**: `MQTT_WS_PORT=8883` (HTTP `/health` & `/healthz` + WebSocket MQTT on `/` and `/mqtt`); optional `MQTT_TCP_PORT=1883` (`ENABLE_TCP_MQTT=false` default).
- **Limits**: `MqttStreamValidator` rejects frames `> MQTT_MAX_PACKET_BYTES + 4096` (`65536 + 4096`); `RateLimiter` blocks IPs after 10 unauth attempts in 60s (`TRUSTED_PROXIES` required for proxy headers); `AbuseDetector` enforces token bucket, duplicate rate, `raw <= 255B`, and 4h mute (`ABUSE_MUTE_DURATION_MS=14400000`).
- **Allowed Publisher Subtopics**: `packets`, `status` (`retain` stripped; older-timestamp messages dropped per `origin_id`), `neighbors`, `raw`, `serial/responses` (3-part JWT). `/internal` and unknown subtopics are silently dropped (`$drop`).
- **Subscriber Roles (`SUBSCRIBER_N=user:pass:role:maxConnections`)**: `1` `admin` (all incl. `/internal`, `/serial/*`, `$SYS/#`), `2` `full_access` (`meshcore/#`), `3` `limited` (`meshcore/{IATA}/#`, strips `SNR`/`RSSI`/`score` & `stats`/`model`/`firmware_version`), `4` `peer` (publish-only).

## 4. Ed25519 JWT Authentication

- **MQTT Username**: `v1_{UPPER_64_HEX_PUBKEY}`
- **Header**: `{"alg":"Ed25519","typ":"JWT"}` (base64url, unpadded)
- **Claims**: `publicKey` (64-hex uppercase), `iat` (int epoch), optional `exp` (`AUTH_MAX_TOKEN_AGE_SECONDS=0` allows `exp`-less tokens on `meshcore-mqtt-broker` so long-running daemons do not drop on expiry; `>0` requires `exp`), optional `aud` (`AUTH_EXPECTED_AUDIENCE`), `owner` (64-hex uppercase), `email`, `client`.
- **Signature**: **128 lowercase hex chars** (64 raw Ed25519 bytes — **not** base64url).
- **Signing Order & Pitfall**: Prefer on-device `mc.commands.sign()` (always set `publicKey = self_info['public_key']` because device `LocalIdentity` may differ from config), else PyNaCl expanded 64B `orlp` key (`export_private_key()` returns `DISABLED` unless firmware sets `ENABLE_PRIVATE_KEY_EXPORT=1`).

## 5. Verified Cross-Repo Pitfalls & JWT Validator

1. **LWT Timestamp Race**: LWT serialized once at `CONNECT` (`T_connect`) is dropped by `meshcore-mqtt-broker` after an online `/status` heartbeat (`T_online > T_connect`).
2. **JWT Renewal Displacement**: Calling `username_pw_set()` + `reconnect()` without `disconnect()` displaces the old socket (`meshcore-mqtt-broker` suppresses `existingClient.will`, generic brokers may fire LWT).
3. **`origin_id` Enforcement**: JSON observer payloads must include `origin_id == {PUBLIC_KEY}`.
4. **Packed `path_len` & `TRANSPORT_FLOOD`**: Always skip 4-byte `transport_codes` on `route_type in (0, 3)` before `path_len`, and decode `hash_size = (path_len >> 6) + 1`.

Run the offline JWT validator ([verify_jwt.py](./scripts/verify_jwt.py)):

```bash
python scripts/verify_jwt.py --username v1_<UPPER_PUBKEY> "<jwt>"
```
