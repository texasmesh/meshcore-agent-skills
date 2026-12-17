# Configuration, `$SYS` Telemetry & Verification Blueprint

Complete reference for configuration precedence, environment/JSON options, HTTP health & startup banner contracts, `$SYS/broker/#` topics, and test suite design.

---

## 1. Configuration System (`.env` + Optional JSON `CONFIG_FILE` / `--config`)

When implementing dual `.env` + JSON config support (as in `feat/region-filter-and-redis-clustering`):
- Support `CONFIG_FILE` env var and `--config <path>` CLI argument.
- **Precedence**: Keys explicitly defined in JSON override env vars; omitted keys fall back to env vars and then safe defaults.
- **Non-Docker required-vars guard**: When no JSON config is loaded, fail fast with exit code `1` if core required env vars (`MQTT_WS_PORT`, `MQTT_HOST`, `AUTH_EXPECTED_AUDIENCE` when required, `SUBSCRIBER_MAX_CONNECTIONS_DEFAULT`, core `ABUSE_*`) are undefined.
- **Fail-closed `ALLOWED_REGIONS`**: If `ALLOWED_REGIONS` is non-blank and parses to zero valid 3-letter IATA codes (or `test`)—e.g. a semicolon typo `"DFW;ORD"`—**throw and exit at startup** rather than silently disabling the filter.

### Complete Environment Variable & JSON Reference

| Env Var | JSON Key | Default | Notes |
| :--- | :--- | :--- | :--- |
| `LOG_LEVEL` | `logLevel` | `info` | `debug`, `info`, `warn`, or `error` |
| `CONFIG_FILE` | *(CLI `--config`)* | `""` | Optional path to JSON config file |
| `MQTT_HOST` | `mqtt.host` | `0.0.0.0` | Bind interface |
| `MQTT_WS_PORT` | `mqtt.wsPort` | `8883` | HTTP + WebSocket MQTT port |
| `ENABLE_TCP_MQTT` | `mqtt.enableTcp` | `false` | Optional plain TCP MQTT (restrict to localhost/private net) |
| `MQTT_TCP_PORT` | `mqtt.tcpPort` | `1883` | Plain TCP MQTT port |
| `HTTP_REDIRECT_URL` | `mqtt.httpRedirectUrl` | `""` | Optional HTTP 302 target for non-WS requests to `/` |
| `MQTT_MAX_PACKET_BYTES` | `mqtt.maxPacketBytes` | `65536` | Max MQTT publish payload bytes (`+4096` stream validator headroom) |
| `MQTT_SYS_INTERVAL_MS` | `mqtt.sysIntervalMs` | `10000` | `$SYS/broker/#` publish interval (ms) |
| `MQTT_LWT_GRACE_MS` | `mqtt.lwtGraceMs` | `1000` | Deferred LWT window (clamped max `30000` ms) |
| `AUTH_EXPECTED_AUDIENCE` | `auth.expectedAudience` | `""` | Expected JWT `aud` claim (empty = skip audience validation) |
| `AUTH_MAX_TOKEN_AGE_SECONDS` | `auth.maxTokenAgeSeconds` | `0` | Max publisher JWT age/TTL (`0` = disabled; peers exempted) |
| `PUBLISHER_MAX_CONNECTIONS_PER_KEY` | `auth.publisherMaxConnectionsPerKey` | `4` | Concurrent sessions per pubkey (`0` = unlimited) |
| `PUBLISHER_MAX_CONNECTIONS_PER_IP` | `auth.publisherMaxConnectionsPerIp` | `0` | Concurrent JWT publisher sessions per IP (`0` = unlimited) |
| `TRUSTED_PROXIES` | `auth.trustedProxies` | `""` | Comma-separated proxy IPs/CIDRs (empty = fail-closed) |
| `ALLOWED_REGIONS` | `allowedRegions` | `null` | Comma-separated 3-letter IATA allowlist + filterable `test` |
| `REGION_ENFORCEMENT_ENABLED` | `regionLimiter.enabled` | `false` | Optional per-IATA concurrent direct publisher cap |
| `REGION_MAX_CLIENTS_PER_IATA` | `regionLimiter.maxClientsPerIata` | `3` | Max concurrent local publishers per IATA when enabled |
| `ENABLE_SCALE` | `scale.enabled` | `false` | Optional Redis clustering (`mqemitter-redis`) |
| `SCALE_REDIS_HOST` / `PORT` / `PASSWORD` / `DB` / `INSTANCE_ID` | `scale.*` | `127.0.0.1` / `6379` / `""` / `0` / `"0"` | Redis clustering coordinates |
| `SUBSCRIBER_MAX_CONNECTIONS_DEFAULT` | `subscribers.defaultMaxConnections` | `2` | Default max concurrent sessions per subscriber |
| `SUBSCRIBER_1..N` | `subscribers.accounts[]` | — | Sequential `user:pass:role:maxConns` (`1`-`4`) |
| `ENABLE_CLIENT_TOPICS` | `clientTopics.enabled` | `false` | Opt-in `meshcore/client/*` support (fail-closed) |
| `CLIENT_ALLOWED_PUBKEYS` | `clientTopics.allowedPubkeys` | `""` | Comma-separated 64-hex allowlist (empty = any valid key) |
| `CLIENT_RATE_LIMIT_BURST` | `clientTopics.rateLimitBurst` | `150` | Client token-bucket burst (`3x` per IP) |
| `CLIENT_RATE_LIMIT_PER_SEC` | `clientTopics.rateLimitPerSec` | `5` | Client token-bucket refill/sec (`3x` per IP) |
| `CLIENT_ALLOW_LIMITED_SUBSCRIBERS` | `clientTopics.allowLimitedSubscribers` | `false` | Expose mobile GPS `meshcore/client/*` to Role 3 |
| `PEER_FORWARD_CLIENT_TOPICS` | `clientTopics.peerForwardEnabled` | `false` | Forward `meshcore/client/*` over peer bridges |
| `PEER_PRIVATE_KEY` | `peers.privateKey` | `""` | Optional 64-hex seed or 128-hex expanded Ed25519 key |
| `AUTHORIZED_PEERS` / `PEER_N_KEY` | `peers.authorizedKeys` | `""` | 64-hex pubkeys of authorized inbound peer brokers |
| `PEER_1..N` | `peers.targets[]` | — | Outbound peers (`url\|audience` or `url\|user\|pass`) |
| `PEER_QUEUE_MAX_SIZE` | `peers.maxQueueSize` | `5000` | Max queued packets per outbound peer |
| `PEER_QUEUE_MAX_BYTES` | `peers.maxQueueBytes` | `8388608` | Max queued bytes (8 MiB) per outbound peer |
| `PEER_QUEUE_TTL_MS` | `peers.queueTtlMs` | `600000` | Max packet age (10 min) in outbound peer queue |
| `PEER_RATE_LIMIT_PER_SEC` | `peers.rateLimitPerSec` | `500` | Outbound drain pace & inbound sustained msg/s limit |
| `ABUSE_ENFORCEMENT_ENABLED` | `abuse.enforcementEnabled` | `false` | Mute violators (`muted`) vs dry-run (`would_mute`) |
| `ABUSE_MUTE_DURATION_MS` | `abuse.muteDurationMs` | `14400000` | Temporary mute timeout (4 hours) |
| `ABUSE_DUPLICATE_WINDOW_SIZE` / `MS` / `THRESHOLD` | `abuse.duplicate*` | `100` / `300000` / `10` | Sliding duplicate hash window |
| `ABUSE_MAX_DUPLICATES_PER_PACKET` / `RATE_THRESHOLD` / `RATE_WINDOW_MS` | `abuse.*` | `5` / `0.3` / `300000` | Per-packet copy allowance & 30% duplicate ratio |
| `ABUSE_BUCKET_CAPACITY` / `REFILL_RATE` | `abuse.bucket*` | `20` / `3` | Publisher leaky token bucket |
| `ABUSE_MAX_PACKET_SIZE` | `abuse.maxPacketSize` | `255` | Max raw LoRa packet byte length (`raw.length / 2`) |
| `ABUSE_MAX_TOPICS_PER_DAY` / `ANOMALY_THRESHOLD` / `MAX_IATA_CHANGES_24H` | `abuse.*` | `3` / `10` / `3` | Behavioral anomaly & IATA churn thresholds |
| `ABUSE_TOPIC_HISTORY_SIZE` / `WINDOW_MS` | `abuse.topicHistory*` | `50` / `86400000` | 24h topic tracking window |
| `ABUSE_PERSISTENCE_PATH` / `INTERVAL_MS` / `STATE_RETENTION_MS` | `abuse.*` | `/data/abuse-detection.db` / `300000` / `604800000` | SQLite path, 5m save interval, 7-day idle eviction |

---

## 2. HTTP Endpoints & Startup Banner Contract

- **HTTP Endpoints** (on `MQTT_WS_PORT`):
  - `GET /health` and `GET /healthz`: **Always** return `200 OK` with `Content-Type: application/json` and body `{"status":"ok","service":"MeshCore MQTT Broker"}`—even when `HTTP_REDIRECT_URL` is configured (critical for Docker healthchecks and Uptime Kuma).
  - Non-WebSocket `GET /` (or other paths): `302 Found` (`Location: HTTP_REDIRECT_URL`) if set; otherwise `200 OK` JSON status.
  - Blocked IPs (`RateLimiter.isBlocked(ip)`): destroy socket immediately without responding.
- **Startup Banner**: Must log broker version, runtime/arch, `Broker Peer Public Key: <64-HEX>`, WS/TCP listener status, HTTP redirect status, `$SYS` interval, `Log Level`, `Allowed Regions`, `Client Topics (CoreDrive)`, subscriber usernames, publisher auth rules (session caps, max JWT age, audience), and peer interconnect counts (`Local Peer Public Key`, `Outbound Peers`, `Authorized Inbound Peer Keys`).

---

## 3. Complete `$SYS/broker/#` Telemetry Specification

- **Access**: Retained (`retain: true`, `qos: 0`), published every `MQTT_SYS_INTERVAL_MS` (default `10000` ms) with fixed broker ID `'broker'`. **Strictly filtered to Role 1 (`admin`) subscribers in `authorizeForward`**.
- **Deduplication**: Cache last payload string per `$SYS` topic (`lastPublishedPayloads`) and skip republishing unchanged scalar values. Clear evicted regions by publishing empty payload `''`.
- **Rolling 1m / 5m Rates (`SysMetricsCollector`)**: Maintain a `60`-slot ring buffer of `5`-second buckets (`Float64Array` timestamps, `Uint32Array` messages, `Float64Array` bytes). Sum last `12` buckets (`60s`) for `1m` rates and all `60` buckets (`300s`) for `5m` rates (`O(60)` per tick, `O(1)` per publish).

### Topic Tree
- **Top-level**:
  - `$SYS/broker/summary` (JSON snapshot), `$SYS/broker/version`, `$SYS/broker/public_key`, `$SYS/broker/started_at`, `$SYS/broker/uptime`, `$SYS/broker/uptime/formatted`
- **System (`$SYS/broker/system`)**:
  - JSON + scalars: `memory/{rss_mb, heap_used_mb, heap_total_mb}`, `cpu_percent`, `event_loop_lag_ms`, `retained_messages`, `subscriptions`
- **Clients (`$SYS/broker/clients`)**:
  - JSON + scalars: `connected`, `maximum`, `publishers`, `peers`, `subscribers`, `websocket`, `tcp`, `total_connections`, `total_disconnects`, `subscribers_by_account` (JSON `{username: {role, active, max}}`)
- **Peers (`$SYS/broker/peers`)**:
  - JSON + `public_key`, `authorized_keys_count`, `inbound_connected`, `inbound/{received_packets, received_bytes, duplicates_filtered, rate_limited, invalid_dropped, region_filtered}`
  - Per-inbound peer `$SYS/broker/peers/inbound/{PEER_ID}` (JSON + `connected`, `received`, `received_bytes`, `duplicates_filtered`, `rate_limited`, `region_filtered`)
  - `outbound_connected`, `outbound_count`, `outbound/{forwarded_packets, forwarded_bytes, queued_packets, queued_bytes, dropped_packets}`
  - Per-outbound peer `$SYS/broker/peers/outbound/{PEER_ID}` (JSON + `connected`, `url`, `forwarded`, `forwarded_bytes`, `queued`, `queued_bytes`, `dropped`, `reconnect_attempts`, `uptime`)
- **Regions (`$SYS/broker/regions`)**:
  - JSON + `allowed`, `active_count`, per-IATA `$SYS/broker/regions/{IATA}` (JSON + `publishers`, `packets`)
- **Traffic (`$SYS/broker/traffic`)**:
  - JSON + `messages/{received, bytes_received}`, `rate/{messages_per_sec_1m, messages_per_sec_5m, bytes_per_sec_1m, bytes_per_sec_5m}`, `by_subtopic/{packets, status, serial_commands, serial_responses, internal, client_packets, client_rf, client_regions, client_names, client_uplink}`, `stale_status_filtered`, `duplicates_filtered`, `peer_rate_limited`
- **Security (`$SYS/broker/security`)**:
  - JSON + `auth_failures`, `unauthorized_publishes`, `client_rate_limited`, `client_payload_rejected`
  - `rate_limiter` (JSON + `blocked_ips_count`, `tracked_ips_count`, `total_blocked_attempts`)
  - `region_filter` (JSON + `blocked_observers_count`, `peer_packets_dropped`)
  - `abuse_detector` (JSON + `violators`, `muted_count`, `would_mute_count`, `anomalies_total`, `duplicates_total`, `silenced_total`)

---

## 4. Verification & Test Suite Blueprint

Any new MeshCore broker implementation (or major feature PR) should pass an automated test suite covering:
1. **Ed25519 JWT & Peer Crypto (`peer-jwt-interconnect.test.ts`)**: 64-hex seed & 128-hex expanded key derivation, `header.payload.<128-hex>` signature roundtrip, audience rejection, `AUTH_MAX_TOKEN_AGE_SECONDS` skew/TTL/expiry enforcement, peer exemption.
2. **Security & ACLs (`security.test.ts`)**: Timing-safe subscriber roles 1-4, `$SYS`/`/internal`/`/serial/*` isolation from Roles 2 & 3, Role 1 & 2 `$SYS/broker/connection/#` bridge state publish, `MqttStreamValidator` oversized/malformed length disconnect, fail-closed `TRUSTED_PROXIES` right-to-left `XFF` parsing, IP `RateLimiter` block & eviction protection, `canReplaceExistingClient` anti-hijack, `AbuseDetector` 4h mute & SQLite reload.
3. **Observer Compatibility (`observer-compat.test.ts`)**: OffbandMesh missing `origin_id` enrichment on `/packets`, zoneless localtime ISO timestamp inference, LWT grace-window cancellation on rapid reconnect, stale-status timestamp clamping, Role 3 field stripping.
4. **CoreDrive Client Topics (`client-topic.test.ts`)**: Fail-closed default, JWT-only auth, prototype-pollution key rejection, all 5 subtopic schemas, dual pubkey+IP burst token-bucket soft-dropping, Role 3 privacy block, `$SYS/broker/regions` isolation.
5. **Region Filtering (`region-filtering.test.ts`)**: `ALLOWED_REGIONS` parsing (`test` filterability, fail-closed on bad syntax), disconnect + 60s blocklist checked *after* JWT verification for observers, silent drop without disconnect for inbound peers.
6. **Multi-Peer Origin-Only Forwarding (`peer-forwarding.test.ts`, `peer-multi-topology.test.ts`)**: `A -> B & C`, `C -> B` loop prevention, `/status` queue coalescing, queue size/byte/TTL caps, backup-path preservation in SHA-256 cross-path dedup.
7. **200+ Observer Parallel Scale Test (`scale-200-observers.test.ts`)**: Connect 200 concurrent observers in parallel batches, sustain telemetry + Role 1-3 fan-out + peer forwarding without event-loop stalls, connection drops, or memory blowups.
8. **Clean Teardown Invariant**: Every test file must close all clients, HTTP/WS/TCP servers, broker instances, and timers (`NotificationTimeoutSeconds` 60-120s on test runner) so the process exits cleanly with code 0.
