# MeshCore MQTT Topics, Payload Schemas & Broker Reference

Verified against `meshcore-packet-capture` and `meshcore-mqtt-broker`.

---

## 1. Observer JSON Payload Schemas

### `/packets`

```json
{
  "origin": "MyObserverNode",
  "origin_id": "64_CHAR_UPPERCASE_PUBKEY",
  "timestamp": "2026-01-01T00:00:00Z",
  "type": "PACKET",
  "direction": "rx",
  "time": "00:00:00",
  "date": "01/01/2026",
  "len": "42",
  "packet_type": "5",
  "route": "F",
  "payload_len": "39",
  "raw": "UPPERCASE_RAW_HEX",
  "SNR": "8.5",
  "RSSI": "-92",
  "hash": "16_CHAR_UPPERCASE_HASH",
  "path": "A1,B2"
}
```
- `route`: `"F"` (`FLOOD`), `"D"` (`DIRECT`), `"T"` (`TRANSPORT_FLOOD` / `TRANSPORT_DIRECT`), `"U"` (unknown).
- `path`: included when `route == "D"` (comma-joined hop hex strings).

### `/raw` (Opt-In Only)

```json
{
  "origin": "MyObserverNode",
  "origin_id": "64_CHAR_UPPERCASE_PUBKEY",
  "timestamp": "2026-01-01T00:00:00Z",
  "type": "RAW",
  "data": "UPPERCASE_RAW_HEX"
}
```

### `/status`

```json
{
  "status": "online",
  "timestamp": "2026-01-01T00:00:00Z",
  "origin": "MyObserverNode",
  "origin_id": "64_CHAR_UPPERCASE_PUBKEY",
  "model": "Heltec V3",
  "firmware_version": "v1.18.0",
  "radio": "910.525,62.5,7,5",
  "client_version": "meshcore-packet-capture/...",
  "stats": {}
}
```

---

## 2. `meshcore-mqtt-broker` Architecture & Security

- **Runtime**: Node.js `>= 24.22.1`, TypeScript, Aedes broker (`id: "broker"`), `ws` WebSocket server (`maxPayload: 1MB`).
- **Ports**:
  - `MQTT_WS_PORT=8883`: HTTP `/health` & `/healthz` + WebSocket MQTT on any WS path (`/` and `/mqtt`).
  - `MQTT_TCP_PORT=1883`: Optional plain TCP MQTT (`ENABLE_TCP_MQTT=false` by default).
- **Packet & Abuse Guardrails**:
  - Streaming `MqttStreamValidator` rejects frames `> MQTT_MAX_PACKET_BYTES + 4096` (`65536 + 4096`) before buffering.
  - `RateLimiter`: blocks IP for 5 minutes after 10 failed/unauth attempts in 60s (proxy headers ignored unless `TRUSTED_PROXIES` matches).
  - `AbuseDetector`: token bucket, SHA-256 duplicate rate, `raw` size `<= 255B`, 24h IATA change limit, 4h mute (`ABUSE_MUTE_DURATION_MS=14400000`).
- **Allowed Publisher Subtopics**:
  - `packets`, `status`, `neighbors`, `raw`, `serial/responses` (3-part base64url JWT).
  - Publishes to `/internal` or unknown subtopics are silently dropped (`$drop`).
  - `/status` strips `retain: true` and drops messages older than the latest timestamp seen per `origin_id`.
- **Client Topics (`ENABLE_CLIENT_TOPICS=true`)**:
  - `meshcore/client/{lowercase_64_hex_pubkey}/{packets,rf,regions,names,uplink}`, 8 KiB max, non-retained, token-bucket `150` burst / `5/s`.
- **Subscriber Roles (`SUBSCRIBER_N=user:pass:role:maxConnections`)**:
  - `1` `admin`: full access (`meshcore/#`, `/internal`, `/serial/*`, `$SYS/#`, delete retained)
  - `2` `full_access`: `meshcore/#`
  - `3` `limited`: `meshcore/{IATA}/#` (strips `SNR`/`RSSI`/`score` from `/packets` and `stats`/`model`/`firmware_version` from `/status`)
  - `4` `peer`: publish-only peer forwarding (`AUTHORIZED_PEERS` / `PEER_n`)

---

## 3. Ed25519 JWT Structure

- **Header**: `{"alg":"Ed25519","typ":"JWT"}` (base64url without `=` padding)
- **Payload**:
  ```json
  {
    "publicKey": "64_HEX_UPPERCASE_PUBKEY",
    "iat": 1767225600,
    "exp": 1767312000,
    "aud": "mqtt-us-v1.letsmesh.net"
  }
  ```
- **Signature**: 3rd dot-separated segment is **128 lowercase hex characters** (`Ed25519(header_b64 + "." + payload_b64)`), **not** base64url.
- **Broker validation env vars**: `AUTH_EXPECTED_AUDIENCE`, `AUTH_MAX_TOKEN_AGE_SECONDS` (`0` allows `exp`-less tokens; `> 0` requires `exp`, `exp - iat <= max`, `now - iat <= max`, max `300s` future skew), `PUBLISHER_MAX_CONNECTIONS_PER_KEY=4`.
