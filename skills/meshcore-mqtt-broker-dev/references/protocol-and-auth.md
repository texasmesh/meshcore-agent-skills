# Protocol, Authentication & Topic Specification

Exact wire-level specification for implementing a MeshCore-compatible MQTT broker from scratch in any language (TypeScript, Go, Rust, Python, etc.).

---

## 1. MeshCore Ed25519 JWT Wire Specification

Publishers (`meshcoretomqtt`, OffbandMesh, CoreDrive RX, and peered `meshcore-mqtt-broker` instances) authenticate over MQTT `CONNECT` using:

- **MQTT Username**: `v1_{64_UPPERCASE_HEX_PUBLIC_KEY}`
  - Case-insensitive on input; normalize `username.slice(3).trim().toUpperCase()` and validate against `/^[0-9A-F]{64}$/`.
- **MQTT Password**: MeshCore JWT token string `<headerB64Url>.<payloadB64Url>.<signatureHex>`.

### Critical MeshCore Difference from Standard RFC 7519 JWTs
In `@michaelhart/meshcore-decoder` (`createAuthToken` / `verifyAuthToken`), the 3rd segment is **NOT base64url**:
- **Header (`headerB64Url`)**: Base64url-encoded (no `=` padding) UTF-8 JSON of:
  ```json
  {"alg":"Ed25519","typ":"JWT"}
  ```
  Both `alg === "Ed25519"` and `typ === "JWT"` are required.
- **Payload (`payloadB64Url`)**: Base64url-encoded (no `=` padding) UTF-8 JSON containing:
  - `publicKey` (required, string): 64-hex Ed25519 public key; uppercase comparison must match the public key in `v1_{PUBKEY}`.
  - `iat` (required, number): Issued-at Unix epoch seconds (`Math.floor(Date.now() / 1000)`).
  - `aud` (optional, string): Audience claim. Must strictly equal `AUTH_EXPECTED_AUDIENCE` when configured non-empty.
  - `exp` (optional, number): Expiration Unix epoch seconds. **Always enforced if present** (`nowSec > exp` rejects).
  - Additional observer claims (e.g., `name`, `region`, `radio`, `owner`, `email`, `client`) are preserved and exposed to Role 1 (`admin`) subscribers on `/internal`.
- **Signature (`signatureHex`)**: **128-character hexadecimal string** (64-byte raw Ed25519 signature `(R || S)`) over the exact ASCII signing input:
  ```text
  signingInput = "<headerB64Url>.<payloadB64Url>"   // UTF-8 bytes
  ```

### Verification & `orlp/ed25519` Key Format (No WASM Required in New Languages)
- **Verification is 100% standard RFC 8032 Ed25519**:
  - Decode `signatureHex` (128 hex -> 64 bytes) and `publicKey` (64 hex -> 32 bytes).
  - Verify standard Ed25519 signature over UTF-8 bytes of `"${headerB64Url}.${payloadB64Url}"`.
  - Works natively with Go `crypto/ed25519.Verify`, Rust `ed25519_dalek::VerifyingKey::verify_strict`, Python `nacl.signing.VerifyKey.verify`, and Node `crypto.verify(null, ...)`.
- **Signing with MeshCore 64-byte `orlp/ed25519` private keys** (when minting outbound peer JWTs from `PEER_PRIVATE_KEY` or `peer-identity.json`):
  - If given a **32-byte seed** (64 hex chars), expand via RFC 8032 SHA-512 clamping:
    ```text
    h = SHA512(seed32)
    h[0]  &= 248   // clear lowest 3 bits
    h[31] &= 63    // clear bit 255
    h[31] |= 64    // set bit 254
    expandedPriv64 = h   // [0..31] = scalar a (little-endian), [32..63] = nonce prefix
    ```
  - If given a **64-byte MeshCore private key** (128 hex chars), it is **already** `[scalar_a (32B) || prefix (32B)]` in `orlp/ed25519` format (note: Go/libsodium "64-byte private keys" are `seed || pubkey`, which is *different*!).
  - Public key `A = [a]B`.
  - Signature `(R, S)`:
    1. `r = SHA512(prefix32 || signingInputBytes) mod L`
    2. `R = [r]B` (32 bytes)
    3. `S = (r + SHA512(R || A || signingInputBytes) * a) mod L` (32 bytes LE)
    4. Encode `R || S` as 128-character hex.

### Optional Broker-Side Max Token Age (`AUTH_MAX_TOKEN_AGE_SECONDS`)
When `AUTH_MAX_TOKEN_AGE_SECONDS > 0` (applies to non-peer publishers; **peer brokers in `AUTHORIZED_PEERS` are exempted**):
- Require `typeof iat === 'number' && Number.isFinite(iat) && iat > 0`.
- Require `typeof exp === 'number' && Number.isFinite(exp)` and `exp > iat`.
- Reject future clock skew beyond `JWT_MAX_FUTURE_SKEW_SECONDS = 300` (`iat > nowSec + 300`).
- Reject expired tokens (`nowSec > exp`), excessive TTL (`exp - iat > max`), and stale age (`nowSec - iat > max`).

---

## 2. Subscriber & Peer Accounts (Roles 1–4)

Configured sequentially as `SUBSCRIBER_1`, `SUBSCRIBER_2`, ... (loader **must stop at the first missing index**):
```text
username:password:role:maxConnections
```
- `role` defaults to `3` (`limited`) if omitted/invalid. Accept numeric (`1`-`4`) or named (`admin`, `full_access`/`full`, `limited`, `peer`).
- `maxConnections` defaults to `SUBSCRIBER_MAX_CONNECTIONS_DEFAULT` (default `2`) when omitted or `D`.
- Verify passwords with constant-time comparison (`crypto.timingSafeEqual`; handle differing byte lengths without leaking length timing).
- **Do NOT implement Role 5 (`client_publisher`)**: Shared-password mobile client roles were intentionally rejected and removed in favor of Ed25519 JWT authentication.

### Role Permissions Matrix

| Role | Name | ClientType | Subscribe Access | Publish Access | Payload Filtering |
| :---: | :--- | :--- | :--- | :--- | :--- |
| **1** | `admin` | `SUBSCRIBER` | All topics (`meshcore/#`, `/internal`, `/serial/*`, `$SYS/#`) | Empty retained (`retain: true`, 0 bytes) to delete retained msgs; `meshcore/{IATA}/{PUBKEY}/serial/commands`; `$SYS/broker/connection/#` | None |
| **2** | `full_access` | `SUBSCRIBER` | All public `meshcore/#` (including `meshcore/client/*`); blocked from `/internal`, `/serial/*`, `$SYS/#` | `$SYS/broker/connection/#` only (supports Mosquitto pull-bridge LWT/birth notifications) | None |
| **3** | `limited` *(default)* | `SUBSCRIBER` | Public `meshcore/{IATA}/#`; blocked from `/internal`, `/serial/*`, `$SYS/#`, and `meshcore/client/*` (unless `CLIENT_ALLOW_LIMITED_SUBSCRIBERS=true`) | None (subscribe-only) | Strips `SNR`, `RSSI`, `score` (`/packets`); strips `stats`, `model`, `firmware_version` (`/status`) |
| **4** | `peer` | `PEER` | None (publish-only) | Validated telemetry (`packets`, `status`, `neighbors`, `raw`, and `meshcore/client/*` if `PEER_FORWARD_CLIENT_TOPICS=true`) | N/A |

### Session Collision & Slot Accounting Invariants
- **Prevent `clientId` session hijack (`canReplaceExistingClient`)**: Reject a new connection sharing an active `clientId` unless it matches the **same** `clientType` and authenticated identity (`publicKey` for `PUBLISHER`/`PEER`, `username` for `SUBSCRIBER`).
- **Unique per-connection tokens**: Track active slots with `${client.id}#${++seq}` inside a `Set<string>` and guard release with `client._connReleased = true` so `clientDisconnect`, `connectionError`, `clientError`, and `stream.close` never double-decrement or underflow on duplicate-`clientId` reconnects.
- **Publisher session caps**: `PUBLISHER_MAX_CONNECTIONS_PER_KEY` (default `4`, `0` = unlimited) and `PUBLISHER_MAX_CONNECTIONS_PER_IP` (default `0` = disabled). Same-key same-`clientId` replacements replace the displaced slot without double-counting.

---

## 3. Observer Topics (`meshcore/{IATA}/{PUBLIC_KEY}/{subtopic}`)

- **Max topic length**: `256` bytes (`MAX_TOPIC_LENGTH`). Reject oversized topics before segment splitting or full-string logging (truncate logs to `128` chars).
- **Topic structure**: Must split to at least 4 segments (`subtopic = parts.slice(3).join('/')`) starting with `meshcore/`.
- **`{IATA}` validation**:
  - `"XXX"` (case-sensitive check before normalization / explicit placeholder check): **disconnect client** and block pubkey for 60s.
  - `"test"` (case-insensitive): normalized to lowercase `"test"`.
  - Otherwise must match `/^[A-Z]{3}$/` and exist in IATA airport database (`airport-utils`) or be explicitly listed in `ALLOWED_REGIONS`.
  - On any invalid/disallowed IATA from a direct `PUBLISHER`: suppress LWT, add pubkey to 60s `ObserverRegionBlocklist`, return error, and **close connection**.
- **`{PUBLIC_KEY}` validation**: 64 hex chars normalized to uppercase; must equal authenticated `client.publicKey`. Mismatch -> suppress LWT and **close connection**.
- **Allowed subtopics**: `packets`, `status`, `neighbors`, `raw`, `serial/responses`.
  - Direct client publishes to `internal`, `internal/*`, or unrecognized subtopics: **silently drop** (`topic = '$drop'`, `retain = false`, `callback(null)`) **without disconnecting** (prevents client QoS 1 reconnect loops).
- **Retain stripping**: Force `packet.retain = false` on **all** `PUBLISHER` and `PEER` publishes so stale telemetry never lingers in persistence.
- **Payload validation**:
  - Standard subtopics (`packets`, `status`, `neighbors`, `raw`): valid UTF-8 JSON object (non-array). Must contain `origin_id` matching `client.publicKey` (case-insensitive).
    - **OffbandMesh compatibility**: If `subtopic === 'packets'` and `origin_id` is `undefined` or `""`, inject `origin_id: clientPublicKey`, re-serialize, and verify `Buffer.length <= maxPacketBytes`.
  - `serial/responses`: payload is a 3-part base64url JWT string (`^[A-Za-z0-9_-]+$` per part), NOT JSON. Forwarded only to Role 1 (`admin`).
- **`serial/commands` (Admin -> Observer)**:
  - Only Role 1 (`admin`) can publish to `meshcore/{IATA}/{64_HEX_PUBKEY}/serial/commands`.
  - `PUBLISHER` may subscribe **only** to their own `meshcore/{IATA}/{OWN_PUBKEY}/serial/commands` (validated against IATA/placeholder/`ALLOWED_REGIONS` rules); any other subscription suppresses LWT and closes the connection.
- **Broker-generated `/internal`**:
  - Topic: `meshcore/{IATA}/{UPPERCASE_PUBKEY}/internal`, `qos: 0`, `retain: true`.
  - Throttled to once per `30,000` ms per observer, or published immediately when `trustState.status` changes (`allowed` <-> `muted` / `would_mute`).
  - Payload:
    ```json
    {
      "origin_id": "<UPPERCASE_64_HEX>",
      "timestamp": 1700000000000,
      "jwt_payload": { "...decoded JWT claims..." },
      "trust_state": {
        "status": "allowed | muted | would_mute",
        "mutedUntil": null,
        "enforcement_enabled": false,
        "totalPacketsReceived": 0,
        "totalPacketsSilenced": 0,
        "duplicateCount": 0,
        "anomalyCount": 0,
        "anomalies": ["...max 20..."],
        "peakRateObserved": 0,
        "tokenBucket": { "tokens": 20, "capacity": 20 },
        "iataTracking": { "currentIata": "DFW", "iataChangeCount24h": 0, "iataHistory": ["DFW"] },
        "clockTracking": { "estimatedOffset": 0, "erraticJumpCount": 0, "lastDeviceTimestamp": 0, "clockQuality": "stable | syncing | erratic" },
        "recentIPs": ["...max 10..."]
      }
    }
    ```

---

## 4. CoreDrive RX / CoreScope Client Topics (`meshcore/client/*`)

Disabled by default (`ENABLE_CLIENT_TOPICS=false`, fail-closed). Intercept `isClientTopic(topic)` (`parts[0] === 'meshcore' && parts[1].trim().toLowerCase() === 'client'`) *before* IATA validation.

- **Auth**: Ed25519 JWT (`v1_{PUBKEY}`) only (plus `PEER` when `PEER_FORWARD_CLIENT_TOPICS=true`), optionally restricted to `CLIENT_ALLOWED_PUBKEYS` (lowercased 64-hex set). Enforce existing `AbuseDetector` mutes so muted observers cannot bypass via `meshcore/client/*`.
- **Canonical Topic**: `meshcore/client/{lowercase_64_hex_pubkey}/{subtopic}` where `subtopic` is one of `packets`, `rf`, `regions`, `names`, `uplink`.
  - Structural/wildcard/pubkey-mismatch errors -> disconnect (`suppressWill`, close).
  - `internal` or unknown subtopic -> drop silently.
  - Always strip `retain: true`.
  - Never record client topics in `$SYS/broker/regions` or apply `ALLOWED_REGIONS` to them.
- **Per-Subtopic Strict JSON Schemas (`MAX_CLIENT_PAYLOAD_BYTES = 8192`)**:
  - Reject non-plain-objects and any key in `['__proto__', 'constructor', 'prototype']` or outside each subtopic's allowlist (`Object.getOwnPropertyNames(obj)`).
  - **Common optional keys**: `origin_id` (if present, must match authenticated pubkey), `origin` (<= 64 non-control chars), `timestamp` (non-negative finite number or <= 64 non-control string), `type`.
  - **GPS object (`gps`)**: keys `{lat, lon, acc_m}`; `lat` in `[-90, 90]`, `lon` in `[-180, 180]`, optional `acc_m >= 0`. (`allowEmpty: true` permits omitted `lat`/`lon` on `regions`/`names`/`uplink`).
  - **`packets`**: `type?: "PACKET"`, required `raw` (even-length hex, `>= 4` chars, `<= maxRawPacketBytes * 2`), required `gps`, optional `direction`/`Direction` (`"rx" | "tx"`), optional finite `SNR`/`snr`/`RSSI`/`rssi`.
  - **`rf`**: `type?: "RF_SAMPLE"`, required `gps`, required non-negative finite `uptime_secs`, optional boolean `stationary`, optional finite signed (`noise_floor`, `last_rssi`, `last_snr`), optional finite non-negative (`battery_mv`, `queue_len`, `errors`, `tx_air_secs`, `rx_air_secs`, `recv`, `sent`, `flood_rx`, `direct_rx`, `flood_tx`, `direct_tx`, `recv_errors`).
  - **`regions`**: `type?: "REGIONS"`, required 64-hex `target`, required array `regions` (max 64 strings, trailing `\0` stripped, <= 64 non-control chars each), optional boolean `truncated`, optional non-negative finite `repeater_clock`, optional `gps` (`allowEmpty: true`).
  - **`names`**: `type?: "NODE_NAME"`, required 64-hex `target`, required string `name` (trailing `\0` stripped, trimmed, 1-31 Unicode codepoints via `Array.from(cleaned).length`, no control chars), optional `repeater_clock`, optional `gps` (`allowEmpty: true`).
  - **`uplink`**: `type?: "UPLINK_PING"`, required `tag` (1-128 non-control), required `channel` (1-64 non-control), optional `scope` (<= 64), optional `pkt_hash` (2-64 even-length hex), optional `echoes` (max 64 objects with keys `{first_hop, last_hop, hops, snr?, rssi?}` where hops is integer `1..63` and `first_hop`/`last_hop` are 2-8 char even hex), optional `gps` (`allowEmpty: true`).
- **Burst-Tolerant `ClientRateLimiter`**:
  - Dual token buckets: per-pubkey (`burst=150`, `refill=5/s`) and per-IP (`3x` pubkey bucket = `450` burst / `15/s`). Check IP bucket first so one IP cannot exhaust pubkey map capacity (`maxEntries=10_000`; fail-closed on saturation without evicting depleted buckets). Soft-drops excess without muting or disconnecting.

---

## 5. LWT Grace Window, Stale-Status Protection & Role 3 Filtering

### LWT Grace Window (`MQTT_LWT_GRACE_MS`, default `1000`, max `30000`)
- When a `PUBLISHER` disconnects unexpectedly and Aedes triggers its `/status` LWT (`isWillPacket && subtopic === 'status'`):
  - If `LWT_GRACE_MS > 0`, defer publishing the LWT by `LWT_GRACE_MS` and store it in `pendingPublisherWills[pubkey]`.
  - When a replacement `PUBLISHER` with the same `pubkey` registers on `client` event, **cancel the pending LWT timer** (eliminating offline flickers during quick reconnects).
  - On displaced same-`clientId` session takeover, clear the displaced client's in-memory `client.will = null` at `registerClient` time (after `storeWill` persisted the new client's will—do NOT delete from persistence or you erase the new will).
  - Suppress wills (`persistence.delWill` + `client.will = null`) before closing any client for ACL/topic/region violations.

### Stale Status & Timestamp Skew Protection (`authorizeForward`)
- Parse `/status` `timestamp` (epoch ms or ISO string; infer non-UTC `localtime_r` offsets for zoneless ISO strings by snapping 15-minute boundaries `|quarters| >= 4` in `[-12h, +14h]` within `60s` of `now`).
- Clamp timestamps to `now + MAX_FUTURE_STATUS_SKEW_MS` (`60_000` ms) to prevent future-timestamp poisoning DoS.
- Track `lastStatusTimestamps` per `origin_id` (bounded to `10,000` entries). Drop any `/status` whose effective timestamp is `< lastStatusTimestamps.get(originId)`.
- In `refreshLwtPayloadIfStale`: if a newer status arrived from another session/peer (`globalLastTs > effectiveOwnTs`), drop the LWT; if the dying session sent newer statuses after `CONNECT` (`ownLastTs > rawWillTs`), rewrite the LWT JSON `timestamp` to `new Date(ownLastTs).toISOString()`.

### Role 3 (`limited`) Payload Filtering
- Only when `clientType === SUBSCRIBER && role === LIMITED`:
  - On `*/status`: delete `stats`, `model`, `firmware_version`.
  - On `*/packets`: delete `SNR`, `RSSI`, `score`.
- Cache filtered `Buffer` in a `WeakMap<Buffer, Buffer>` keyed by the incoming payload `Buffer` so filtering + JSON serialization happens at most once per packet across all Role 3 subscribers.
