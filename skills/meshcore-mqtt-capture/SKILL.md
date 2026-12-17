---
name: meshcore-mqtt-capture
description: >-
  Authoritative guide for MeshCore MQTT observers (meshcore-packet-capture) and brokers
  (meshcore-mqtt-broker). Use when configuring observer TOML/env settings, debugging
  Ed25519 JWT authentication, validating MQTT topics and JSON schemas, choosing
  MeshCore broker presets, or diagnosing LWT/session/IATA pitfalls.
---

# MeshCore MQTT Packet Capture & Broker Guide

Reference for `meshcore-packet-capture` observers and `meshcore-mqtt-broker` deployments.

## 1. Observer Configuration & Transport (`meshcore-packet-capture`)

- **CLI**: `python -m meshcore_packet_capture [--output FILE] [--verbose] [--debug] [--no-mqtt] [--config PATH ...]`
- **Config Precedence** (highest to lowest):
  1. Real environment variables (`PACKETCAPTURE_*`)
  2. TOML files (`/etc/meshcore-packet-capture/config.toml` + `config.d/*.toml`, or `--config` paths; `[[broker]]` tables merge by `name`)
  3. `.env.local`
  4. `.env`
- **Companion Subscriptions**: `RX_LOG_DATA`, `RAW_DATA`, `STATUS_RESPONSE`, `DISCONNECTED` (Serial, BLE, or TCP with `auto_reconnect=True` + keepalive). `PACKETCAPTURE_DRAIN_MESSAGES=true` (default) drains queued messages via `start_auto_message_fetching()`.
- **QoS & Transport**: `safe_publish()` forces `qos=1` down to `qos=0` to avoid retry storms on flaky links. WebSocket connections use `ws_set_options(path="/")` and default keepalive `120s` (`60s` for TCP).

## 2. Topics & IATA Rules

- **Template placeholders**: `{IATA}`, `{IATA_lower}`, `{PUBLIC_KEY}` (64 uppercase hex chars), `{TOKEN}`.
- **Default observer topics** (when valid IATA is configured):
  - `meshcore/{IATA}/{PUBLIC_KEY}/status`
  - `meshcore/{IATA}/{PUBLIC_KEY}/packets`
  - `meshcore/{IATA}/{PUBLIC_KEY}/decoded`
  - `meshcore/{IATA}/{PUBLIC_KEY}/debug`
  - `raw` is opt-in only in `meshcore-packet-capture` (skipped unless explicitly configured).
- **IATA validation on `meshcore-mqtt-broker`**: Uses `airport-utils` (or `test`). Values like `LOC` or `XXX` cause disconnect, and LetsMesh brokers skip connecting when IATA is unset or `LOC`.
- **Presets**: Includes LetsMesh (US/EU), Waev (`token_ttl=3600`, `retain=false`), MeshMapper, Meshomatic, MeshRank, and regional community brokers. Never add `meshtastic.org` presets to MeshCore observer configs.

## 3. Ed25519 JWT Authentication

- **MQTT Username**: `v1_{UPPER_64_HEX_PUBKEY}`
- **JWT Header**: `{"alg":"Ed25519","typ":"JWT"}`
- **Signature Format**: **128 lowercase hex characters** (64 raw Ed25519 signature bytes — **not** base64url).
- **Claims (`AuthTokenPayload`)**:
  - `publicKey`: 64 uppercase hex chars (must match `self_info['public_key']` when using on-device `mc.commands.sign()`)
  - `iat`: Unix epoch seconds
  - `exp` (optional on `meshcore-mqtt-broker` when `AUTH_MAX_TOKEN_AGE_SECONDS=0`, required by `meshcore-packet-capture` / Waev; omit `exp` on long-running daemons when supported by the target broker so sessions do not drop on expiry)
  - Optional: `aud`, `owner` (64-hex uppercase), `email` (lowercase), `client`
- **Signing Order & Key Pitfall**:
  1. On-device `mc.commands.sign()` (`CMD_SIGN_START`/`DATA`/`FINISH`) — always override `publicKey` with `self_info['public_key']` because device `LocalIdentity` may differ from config.
  2. Expanded 64-byte `orlp` Ed25519 key (`scalar || prefix`) via PyNaCl (`export_private_key()` returns `EventType.DISABLED` unless firmware is built with `ENABLE_PRIVATE_KEY_EXPORT=1`).

## 4. Verified Cross-Repo Pitfalls

1. **LWT Timestamp Race**: Serializing offline LWT at `CONNECT` time (`T_connect`) causes `meshcore-mqtt-broker` to drop the LWT after an online heartbeat (`T_online > T_connect`) because it drops out-of-order `/status` payloads older than `lastStatusTimestamps[origin_id]`.
2. **JWT Renewal Displacement**: Calling `username_pw_set()` + `reconnect()` without `disconnect()` displaces the existing socket without a clean `DISCONNECT`; `meshcore-mqtt-broker` suppresses `existingClient.will` on takeover, whereas generic brokers may emit spurious offline LWTs.
3. **`origin_id` Enforcement**: `meshcore-mqtt-broker` requires `origin_id` in JSON payloads on observer subtopics to match `{PUBLIC_KEY}` in the topic path.
4. **Packed `path_len` & `TRANSPORT_FLOOD`**: Always decode `hash_size = (path_len >> 6) + 1`, `hop_count = path_len & 0x3F`, and skip 4-byte `transport_codes` on `route_type in (0, 3)` before reading `path_len`.

## 5. References & JWT Validator

- Packet/status/raw JSON schemas, subscriber roles, and broker env vars: [topics-jwt-and-schemas.md](./references/topics-jwt-and-schemas.md)
- Offline JWT header/claims/hex-signature validator: [verify_jwt_claims.py](./scripts/verify_jwt_claims.py)

```bash
python scripts/verify_jwt_claims.py --username v1_<PUBKEY> "<jwt>"
```
