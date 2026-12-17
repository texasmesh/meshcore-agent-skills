# Security, Transport Hardening & Abuse Detection

Complete security, transport-layer protection, and behavioral abuse detection blueprint for building or maintaining a MeshCore MQTT broker.

---

## 1. Transport & Stream Security

### WebSocket & TCP Listeners
- **WebSocket Server**: Bound `maxPayload: 1024 * 1024` (1 MiB) to stop unauthenticated oversized frame allocation before parsing.
- **MQTT Stream Packet Size Validator (`MqttStreamValidator`)**:
  - Run byte-chunk validation on every WebSocket `message` and TCP `data` chunk *before* feeding the broker parser, with budget `MQTT_MAX_PACKET_BYTES + 4096` (default `65536 + 4096` = 69,632 bytes headroom for headers/topic):
    - `HEADER` state: consume 1-byte fixed header -> `LENGTH`.
    - `LENGTH` state: decode MQTT Variable Byte Integer (`(byte & 0x7f) * multiplier`, `multiplier *= 128`). Reject immediately if `remainingLength > maxPacketBytes` or `lengthBytesRead >= 4` with continuation bit `0x80` still set.
    - `PAYLOAD` state: decrement `payloadBytesRemaining`; reset to `HEADER` when exhausted.
  - On any error: log truncated context, `ws.terminate()` / `socket.destroy()`, and `stream.destroy()`.
- **Duplex Stream Backpressure**: Pause `ws.pause()` whenever `stream.push(buf)` returns `false`, and call `ws.resume()` inside Duplex `read()`.
- **`authorizePublish` Async Deferral Invariant (Aedes / `mqtt-packet`)**:
  - Always wrap the `authorizePublish` completion callback in `process.nextTick(rawCallback, err ?? null)` so `mqtt-packet`'s synchronous `_newPacket()` loop always finishes resetting parser state before Aedes calls `client._nextBatch()`—even when 0 subscribers are connected.
- **Plain TCP MQTT (`ENABLE_TCP_MQTT=false` default)**:
  - Unencrypted (cleartext subscriber passwords). Document and bind to `127.0.0.1` or private VPN/Docker networks only.

---

## 2. Fail-Closed Trusted Proxy IP Resolution (`ip-utils.ts`)

Proxy headers (`CF-Connecting-IP`, `X-Forwarded-For`, `X-Real-IP`) are **spoofable** if honored unconditionally.
1. Parse `TRUSTED_PROXIES` (comma-separated IPv4, IPv6, or CIDR subnets) into a `net.BlockList`. Ignore invalid entries without logging raw env strings.
2. Normalize IPs: trim, lowercase, strip `::ffff:` IPv4-mapped IPv6 prefixes.
3. **Fail-closed check**: If `TRUSTED_PROXIES` is unset/empty OR `req.socket.remoteAddress` is NOT in `trustedProxies`, ignore all proxy headers and return `remoteAddr`.
4. Only when the direct TCP peer IS trusted, evaluate in order:
   1. `CF-Connecting-IP` (valid IP)
   2. `X-Forwarded-For` walked **right-to-left**, returning the first valid IP that is NOT in `trustedProxies` (falls back to `validIps[0]` if all hops are trusted)
   3. `X-Real-IP` (valid IP)
   4. `remoteAddr` fallback.

---

## 3. IP Connection Rate Limiter (`RateLimiter`)

Protects HTTP, WebSocket, and TCP listeners from brute-force and connection-flood attacks:
- **Defaults**: `windowMs = 60_000` (1 min), `maxFailedConnections = 10`, `blockDurationMs = 300_000` (5 min), `maxEntries = 10_000`, `cleanupIntervalMs = 300_000` (timer `.unref()`'d).
- **When to record a failure**: Unauthenticated WebSocket/TCP closes where `!wasAuthenticated && !isTrustedPeer && !isRegionBlocked`. **Never** clear a failure record on a successful login from the same IP (prevents an attacker with one valid low-privilege credential from resetting their brute-force counter).
- **When blocked (`rateLimiter.isBlocked(ip)`)**: Immediately destroy HTTP sockets, terminate WebSockets, and destroy TCP sockets before MQTT parsing.
- **Eviction priority at `maxEntries`**:
  1. Expired entries first.
  2. Oldest unblocked entry.
  3. **Never evict active blocks** to make room (fail-closed against block-table eviction attacks).

---

## 4. Observer Region Blocklist (`ObserverRegionBlocklist`)

Prevents misconfigured observers (`XXX`, invalid IATA, or unapproved `ALLOWED_REGIONS`) from hammering reconnects:
- **Defaults**: `blockDurationMs = 60_000` (1 min), `maxEntries = 10_000`, `cleanupIntervalMs = 60_000` (`.unref()`'d).
- **Ordering invariant**: Check `observerRegionBlocklist.checkBlock(publicKey)` **ONLY AFTER** `verifyAuthToken` succeeds! Checking before signature verification would let an unauthenticated attacker send `v1_<VICTIM_PUBKEY>` and read/trigger victim block state.
- When triggered on invalid/disallowed IATA publish or `/serial/commands` subscribe: set `stream.regionBlocked = true` (so IP `RateLimiter` isn't falsely charged), suppress LWT, add pubkey to 60s blocklist, close client.

---

## 5. Publisher Abuse Detection & 4-Hour Temporary Mute (`AbuseDetector`)

Tracks per-observer behavior in memory (`Map<uppercasePubkey, ClientTrustState>`) and persists to SQLite (`node:sqlite` `DatabaseSync` at `ABUSE_PERSISTENCE_PATH`).

### Trust Status & 4-Hour Temporary Timeout
- States: `'allowed'`, `'would_mute'` (when `ABUSE_ENFORCEMENT_ENABLED=false`), `'muted'` (when `ABUSE_ENFORCEMENT_ENABLED=true`).
- Default timeout: `ABUSE_MUTE_DURATION_MS = 14_400_000` (4 hours).
- While `status === 'muted'` and `now < mutedUntil`:
  - Increment `totalPacketsSilenced` and **silently drop** all packets (`$drop`)—**do NOT disconnect** the WebSocket (disconnecting causes aggressive observer reconnect storms).
- When `now >= mutedUntil`:
  - Automatically restore `status = 'allowed'`, clear `mutedAt`/`mutedUntil`/`muteReason`, refill token bucket to `capacity`, and reset `anomalyCount = 0` and short-term duplicate window counters.

### Detection Checks & Defaults
1. **Leaky Token Bucket**: `ABUSE_BUCKET_CAPACITY = 20`, `ABUSE_BUCKET_REFILL_RATE = 3` tokens/sec. Empty bucket -> `rate_limit` anomaly + trigger violation.
2. **SHA-256 Duplicate Detection**:
   - Window: `ABUSE_DUPLICATE_WINDOW_SIZE = 100` unique hashes, `ABUSE_DUPLICATE_WINDOW_MS = 300_000` (5 min).
   - Hash payload (normalized JSON / raw). Tolerates up to `ABUSE_MAX_DUPLICATES_PER_PACKET = 5` copies (legitimate LoRa RF multi-path repeaters). Exceeding `5` records an anomaly.
   - Duplicate rate ratio: evaluated after >= 20 packets in `ABUSE_DUPLICATE_RATE_WINDOW_MS = 300_000`; exceeding `ABUSE_DUPLICATE_RATE_THRESHOLD = 0.3` (30%) records an anomaly.
3. **Raw LoRa Packet Size**: If `typeof message.raw === 'string'`, check `message.raw.length / 2 > ABUSE_MAX_PACKET_SIZE` (default `255` bytes) -> `packet_size` anomaly.
4. **24h IATA Location Changes**: Track distinct IATAs in last 24h; exceeding `ABUSE_MAX_IATA_CHANGES_24H = 3` triggers violation.
5. **Anomaly Threshold**: Reaching `ABUSE_ANOMALY_THRESHOLD = 10` triggers temporary mute (`muted` or `would_mute`).
6. **Clock Quality & `O(1)` 10s Peak Rate**: Track erratic device clock jumps (`stable` / `syncing` / `erratic`) and update 10x1s ring buffers (`Float64Array`/`Uint16Array`) for `peakRateObserved`.

### SQLite Persistence & Memory Hygiene
- Table schema stores serialized `ClientTrustState` keyed by `public_key`.
- Cap `anomalies` array per client at `MAX_STORED_ANOMALIES = 100` (while keeping `anomalyCount` lifetime counter) so periodic `JSON.stringify` never stalls the event loop.
- Save periodically (`ABUSE_PERSISTENCE_INTERVAL_MS = 300_000`, timer `.unref()`'d) and on `SIGINT`/`SIGTERM` inside a single `BEGIN TRANSACTION` ... `COMMIT`.
- Evict states idle longer than `ABUSE_STATE_RETENTION_MS = 604_800_000` (7 days) from both memory and SQLite on save.

---

## 6. Static Analysis & Implementation Security Checklist
- **CodeQL (`Clear-text logging of sensitive information`)**: Never log raw `process.env.*` strings or substrings parsed from env vars (redact or log counts/indexes only, e.g. `Invalid format for PEER_1 (value redacted)`).
- **Never log JWTs or passwords**: Log only 8-char public key prefixes (`[O:7E766267]`, `[P:7E766267]`) and validation failure categories (`expired`, `invalid signature`, `audience mismatch`).
- **Prototype pollution**: Always check `Object.getOwnPropertyNames(obj)` and reject `__proto__`, `constructor`, `prototype` on untrusted schema-validated payloads.
- **Unref all background timers**: Every `setInterval` / `setTimeout` used for cleanup, telemetry, reconnects, or persistence must call `.unref()` and be cleared in `shutdown()`.
