# Multi-Peer Interconnect, Deduplication & Scaling Architecture

Blueprint for building origin-only multi-broker forwarding, cross-path deduplication, 200+ observer single-instance optimization, and optional Redis horizontal scaling.

---

## 1. Origin-Only Multi-Peer Architecture

### Core Topology Invariant
A broker **ONLY** forwards packets published directly by its own local observers/clients (`ClientType.PUBLISHER`). Packets received from another peer broker (`ClientType.PEER`) are **NEVER** re-forwarded to outbound peers.

```text
  Local Observers ---> [ Broker A ] ---> (PEER_1) ---> [ Broker B ]
                             |                             ^
                             +---> (PEER_2) ---> [ Broker C ]
                                                   ^
                                   Local Observers-+
  Result:
  - Broker A forwards A's local observers to B and C.
  - Broker C forwards C's local observers to B, and NEVER re-forwards A's packets to B.
  - Broker B deduplicates dual-connected observers or multi-path packets via SHA-256 cache.
```

### Forwardable Topics
- Standard observer telemetry: `meshcore/{IATA}/{PUBLIC_KEY}/{packets,status,neighbors,raw}` (`ALLOWED_PEER_SUBTOPICS`).
- Never forward `/internal` or `/serial/*` across peers.
- `meshcore/client/*` topics are forwarded **only** when both `ENABLE_CLIENT_TOPICS=true` and `PEER_FORWARD_CLIENT_TOPICS=true` on the sender (and accepted on the receiver only when both flags are true there as well).

---

## 2. Persistent Peer Identity & Configuration

### Peer Keypair (`loadOrCreatePeerIdentity`)
1. If `PEER_PRIVATE_KEY` is provided (64-hex seed or 128-hex expanded `orlp/ed25519` key), derive `PeerKeyPair` deterministically.
2. Otherwise, check `<dataDir>/peer-identity.json` (where `dataDir = dirname(ABUSE_PERSISTENCE_PATH)`, defaulting to `/data`).
3. If missing, generate 32 random bytes, expand via RFC 8032 SHA-512 clamping, derive `publicKeyHex`, and persist `{ privateKeyHex, publicKeyHex }` with mode `0600`.
4. **Always** initialize this identity on startup—even if `PEER_N` is empty—and expose `publicKeyHex` in the startup banner and `$SYS/broker/public_key`.

### Outbound Peer Parsing (`PEER_1`, `PEER_2`, ...)
Sequential from `PEER_1` without gaps. Supports both pipe-delimited (`|`, recommended) and colon-delimited (`:`):
- **Ed25519 JWT Mode (Recommended)**:
  - `wss://peer.example.com:8883|peer.example.com` -> `{ url, targetAudience }`
  - `wss://peer.example.com|peer.example.com` (default HTTPS/WSS port 443 behind reverse proxy / Cloudflare Tunnel)
- **Role 4 Username/Password Fallback**:
  - `wss://peer.example.com:8883|peer_user|peer_pass`

### Inbound Peer Authorization
- **Ed25519 JWT**: Receiver lists sender's 64-hex uppercase pubkey in `AUTHORIZED_PEERS` (comma-separated) or `PEER_1_KEY`, `PEER_2_KEY`, ...
- **Role 4 Account**: `SUBSCRIBER_N=peer_user:peer_pass:4:2`.

---

## 3. Outbound Peer Bridge Mechanics (`PeerBridgeManager`)

Each configured `PeerTarget` runs an independent WebSocket MQTT v3.1.1 client (`ws` + `mqtt-packet`):
- **Connection**:
  - WebSocket subprotocol `['mqtt']`, `handshakeTimeout: 10000`, `perMessageDeflate: false`.
  - Mints a fresh 24h Ed25519 JWT (`createPeerJwt(identity, targetAudience, 86400)`) right before connecting (`username = v1_${identity.publicKeyHex}`).
  - Sends MQTT `CONNECT` (`protocolVersion: 4`, `clean: true`, `keepalive: 30`, `clientId: peer_${id}_${pub8}`).
  - Enforces `CONNACK_TIMEOUT_MS = 10000`.
- **Keepalive & Token Rotation**:
  - Sends MQTT `PINGREQ` every `25,000` ms (`KEEPALIVE_INTERVAL_MS` < 30s keeps Cloudflare Tunnels & NAT sessions open); terminates socket if previous `PINGRESP` was not received.
  - Rotates 24h JWT every `12 hours` by cleanly closing the socket (`ws.close()`), triggering immediate reconnect with a freshly signed token.
- **Reconnect Backoff**:
  - Normal disconnect/error: exponential backoff `min(60000, 1000 * 2^min(attempts, 6))` with `+/- 25%` jitter.
  - Explicit auth refusal (HTTP `401`/`403`/`429`/`508` on upgrade or non-zero `CONNACK` return code): long cooldown `AUTH_REFUSED_BACKOFF_MS = 300000` (5 minutes) to avoid IP rate-limit bans.
- **Bounded Outbound Queue & `/status` Coalescing**:
  - Bounds: `PEER_QUEUE_MAX_SIZE = 5000`, `PEER_QUEUE_MAX_BYTES = 8388608` (8 MiB), `PEER_QUEUE_TTL_MS = 600000` (10 min).
  - Estimate item byte size as `payload.length + Buffer.byteLength(topic) + 64`.
  - For `/status` topics: coalesce in-place by updating the existing queued item for that exact topic rather than appending stale snapshots (`coalescedStatus++`).
  - Prune expired head items (`now - enqueuedAt > queueTtlMs`) and evict oldest items whenever count or byte cap would be exceeded (`dropped++`).
- **Paced Slice Draining**:
  - If connected, idle (`!draining`), queue empty, `ws.bufferedAmount <= 512 KiB`, and rate token available: send `PUBLISH` (`qos: 0`, `retain: false`) immediately.
  - Otherwise enqueue and drain in slices of `DRAIN_BATCH_SLICE = 32` per event-loop turn via `setImmediate`, pausing `25ms` when `ws.bufferedAmount > 512 KiB` or pacing via token bucket (`PEER_RATE_LIMIT_PER_SEC = 500`, `capacity = max(rate, 32)`).

---

## 4. Inbound Peer Handling & Cross-Path Deduplication

### Inbound Validation & Rate Limiting
- Validate topic + JSON + `origin_id === topicPubkey` + IATA (or `ALLOWED_REGIONS`) via `validatePeerPacket`.
- **Selective region drop**: If `ALLOWED_REGIONS` rejects an inbound peer packet's IATA, **silently drop** that packet and increment `regionFiltered`—**never** disconnect the peer bridge or block the pubkey.
- **Peer rate limit (`checkPeerRateLimit`)**: Sustained rate `PEER_RATE_LIMIT_PER_SEC` (default `500`), burst capacity `max(PEER_QUEUE_MAX_SIZE, 2 * PEER_RATE_LIMIT_PER_SEC, 100)` so a full reconnect queue drain is accepted without packet loss. Excess packets are silently dropped (`peerRateLimited++`).
- **Abuse detector interaction**: Inbound peer packets check `abuseDetector.shouldSilencePacket(originId)` (so locally muted violators stay muted), **but do NOT charge** the observer's local `AbuseDetector` token bucket or duplicate counters (preventing peer backlog drains from false-muting healthy observers).

### Cross-Path Deduplication (`checkCrossPathDuplicate`)
- Applies to `packets`, `neighbors`, `raw`, and `client:*` (NOT `/status`, which uses `lastStatusTimestamps` ordering).
- Compute `SHA-256("${normalizedTopic}:${payloadBytes}")` and store `{ timestamp, sourceId, forwardedByLocal }` in a bounded map (`DEDUP_MAX_ENTRIES = 100_000`, `DEDUP_TTL_MS = Math.max(120_000, PEER_QUEUE_TTL_MS)`).
- **Backup-path rule**:
  - If an identical packet arrives from a **different** `sourceId` or from a `PEER` within `DEDUP_TTL_MS`, drop it from local fan-out (`duplicatesFiltered++`).
  - **Crucial edge case**: If the packet arrived *first* via a `PEER` (`forwardedByLocal === false`) and *later* arrives directly from the local `PUBLISHER` (`!isPeerClient`), still drop it from local subscribers **but forward the local copy to outbound peers** and flip `forwardedByLocal = true`, preserving backup paths when direct peer links are down.

---

## 5. 200+ Observer Scaling & Hot-Path Engineering

To sustain 200+ concurrent observers cleanly on modest VPS / Raspberry Pi / ARM64 hardware:
1. **`O(1)` Rate Buffers**: Use fixed-size typed arrays (`Float64Array` epochs + `Uint16Array` counts) for 10-second observer peak-rate windows and `60 x 5s` typed ring buffers in `SysMetricsCollector`—zero `Array.filter()` / object allocations on the publish hot path.
2. **`WeakMap<Buffer, ...>` Caching**: Cache parsed JSON (`parsedPayloadCache`) and Role 3 stripped payloads (`limitedPayloadCache`) by payload `Buffer` reference (survives Aedes packet wrapper cloning).
3. **Batched Transactional SQLite Saves**: Wrap `AbuseDetector` periodic persistence in `BEGIN TRANSACTION` ... `COMMIT` and cap `anomalies` per client at `MAX_STORED_ANOMALIES = 100` to prevent 5-minute save stalls that drop subscriber keepalives.
4. **Throttled `/internal` Retained Updates**: Publish `/internal` at most once every 30s per observer unless trust status transitions.
5. **Unbounded Map Prevention**: Cap every in-memory map (`seenPacketHashes` 100k, `lastStatusTimestamps` 10k, `lastInternalPublishMap` 10k, `rateLimiter` 10k, `observerRegionBlocklist` 10k, `peerRateBuckets` 1k, `clientRateLimiter` 10k).
6. **Optional Per-IATA Concurrent Cap (`feat/region-filter-and-redis-clustering`)**: `REGION_ENFORCEMENT_ENABLED=true` with `REGION_MAX_CLIENTS_PER_IATA=3` limits concurrent local observers per IATA code, releasing slots on IATA switch or disconnect.

---

## 6. Optional Multi-Instance Horizontal Clustering (Redis)

For deployments exceeding single-process capacity (`ENABLE_SCALE=true`, implemented on `feat/region-filter-and-redis-clustering`):
- **Shared Aedes Pub/Sub & Persistence**: Swap in-memory `mqemitter` / `aedes-persistence` for `mqemitter-redis` + `aedes-persistence-redis` configured via `SCALE_REDIS_HOST`, `SCALE_REDIS_PORT`, `SCALE_REDIS_PASSWORD`, `SCALE_REDIS_DB`, and unique `SCALE_INSTANCE_ID` per worker.
- **Reverse Proxy (nginx)**: Terminate TLS in front of N broker containers with WebSocket upgrade headers (`Upgrade`, `Connection "upgrade"`, `proxy_read_timeout >= 300s`), forwarding `X-Forwarded-For` / `X-Real-IP` with `TRUSTED_PROXIES` set to the nginx/Docker subnet.
- **Note**: Keep single-instance in-memory mode as the default (`ENABLE_SCALE=false`) so zero external Redis dependency is required for standard deployments.
