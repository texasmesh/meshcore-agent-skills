---
name: meshcore-mqtt
description: >-
  Comprehensive MeshCore MQTT skill covering both observer packet-capture clients
  (meshcore-packet-capture, TOML/env config, presets, JSON schemas, Ed25519 JWT signing
  & verification) and building or maintaining MeshCore MQTT brokers (meshcore-mqtt-broker,
  Ed25519 JWT auth, Role 1-4 ACLs, CoreDrive client topics, origin-only peer
  interconnects, $SYS telemetry, abuse detection, and Docker/Portainer triage).
---

# MeshCore MQTT Observer & Broker Guide

Unified reference for the entire MeshCore MQTT stack:
1. **Observer & Packet Capture (`meshcore-packet-capture`)**: Connecting Companion radios to MQTT brokers, topic templates, JSON payload schemas, Ed25519 JWT signing, and client verification.
2. **Building a MeshCore-Compatible MQTT Broker from Scratch** (TypeScript/Node.js, Go, Rust, Python, etc.).
3. **Maintaining `meshcore-mqtt-broker`** cleanly across security, scaling, peering, testing, and CI/CD boundaries.
4. **Triaging Live Docker / Portainer / Peering Deployments** and operator configurations.

---

## Ecosystem Topology

```text
  +--------------------------+        +-----------------------------+
  | MeshCore Observers       |        | Mobile Companions           |
  | (meshcoretomqtt /        |        | (CoreDrive RX)              |
  |  OffbandMesh)            |        |                             |
  | User: v1_{PUBKEY_HEX}    |        | User: v1_{PUBKEY_HEX}       |
  | Pass: Ed25519 JWT (hex)  |        | Pass: Ed25519 JWT (hex)     |
  +------------+-------------+        +--------------+--------------+
               |  WSS :443 / :8883                   |  WSS :443 / :8883
               +------------------+------------------+
                                  v
              +---------------------------------------+
              | Cloudflare Tunnel / Reverse Proxy     |
              | (Supply CF-Connecting-IP / XFF;       |
              |  only trusted if in TRUSTED_PROXIES)  |
              +-------------------+-------------------+
                                  v
    +-----------------------------------------------------------+
    | MeshCore MQTT Broker                                      |
    | - WS MQTT (:8883) + MqttStreamValidator + Duplex backpress|
    | - HTTP /health & /healthz (200 JSON) + / (optional 302)   |
    | - Optional private TCP MQTT (:1883, localhost/VPN only)   |
    | - Ed25519 JWT Auth + Role 1-4 Subscribers                 |
    | - AbuseDetector (SQLite) + RateLimiter + RegionBlocklist  |
    | - $SYS/broker/# Retained Telemetry (Admin Role 1 only)    |
    +------+------------------------+-------------------+-------+
           |                        |                   |
           | Subscribe (Roles 1-3)  | Origin-Only       | Inbound Peer
           v                        | Peer Bridge       | (AUTHORIZED_PEERS
  +--------+---------+              | (ClientType.      |  or Role 4; NEVER
  | Consumers        |              |  PUBLISHER only)  |  re-forwarded)
  | - CoreScope      |              v                   ^
  | - MeshMapper     |     +--------+-------------------+-------+
  | - MeshBot        |     | Remote Peer MeshCore MQTT Brokers  |
  | - MQTT Explorer  |     | (e.g. Broker A -> B & C; C -> B)   |
  | - Mosquitto Pull |     +------------------------------------+
  +------------------+
```

---

## Observer & Packet Capture Quick Guide

- **Topics & IATA**: Default observer topics use `meshcore/{IATA}/{PUBLIC_KEY}/{status,packets,decoded,debug}` (`raw` is opt-in). `{IATA}` must be a valid 3-letter airport code or `test` (never `LOC`/`XXX`).
- **Config Precedence (`meshcore-packet-capture`)**: `PACKETCAPTURE_*` env > TOML (`config.toml` + `config.d/*.toml`) > `.env.local` > `.env`. Force `qos=0` on publishes; WebSockets use path `/` with `120s` keepalive.
- **Ed25519 JWT Auth**: Username `v1_{UPPER_64_HEX_PUBKEY}`, signature is **128 lowercase hex chars** (not base64url). Prefer on-device `mc.commands.sign()` (overriding `publicKey` with `self_info['public_key']`), else expanded 64B `orlp` key.
- **Offline JWT Validator**:
  ```bash
  python scripts/verify_jwt.py --username v1_<UPPER_PUBKEY> "<jwt>"
  ```
- See [references/observer-and-packet-capture.md](./references/observer-and-packet-capture.md) for complete CLI, JSON schemas (`/packets`, `/raw`, `/status`), presets, and observer pitfalls.

---

## Broker From-Scratch Build Roadmap (9 Phases)

Follow these phases in order when building a new MeshCore-compatible MQTT broker from scratch:

1. **Phase 1 — Transport, Streaming Frame Validation & Proxy IP Resolution**
   - Serve MQTT-over-WebSocket (`ws://<host>:8883`, 1 MiB max WebSocket frame payload) and HTTP `/health` + `/healthz` (`200 OK` JSON) on the same HTTP server, plus optional plain TCP MQTT (`:1883`) for private Mosquitto pull bridges.
   - Inspect raw incoming MQTT packet framing *before* full-packet buffering (`MqttStreamValidator`: fixed header + 1-4 byte Variable Byte Integer remaining length capped at `maxPacketBytes + 4096`), and wire stream backpressure (`ws.pause()` / `ws.resume()`).
   - Resolve client IP fail-closed via `TRUSTED_PROXIES` CIDR/IP matching (`CF-Connecting-IP` -> right-to-left `X-Forwarded-For` -> `X-Real-IP` -> TCP socket address).
   - See [references/security-and-abuse.md](./references/security-and-abuse.md).

2. **Phase 2 — Cryptographic Auth & Session Guard**
   - Authenticate `v1_{64_UPPERCASE_HEX_PUBKEY}` via MeshCore Ed25519 JWTs (`header.payload.signature` where signature is **128 hex chars**, not base64url). Verify `alg === "Ed25519"`, `typ === "JWT"`, `publicKey` match, `iat`, optional `exp`, optional `AUTH_EXPECTED_AUDIENCE`, and optional `AUTH_MAX_TOKEN_AGE_SECONDS`.
   - Authenticate Roles 1-4 (`admin`, `full_access`, `limited`, `peer`) with constant-time password comparison (`timingSafeEqual`). Never implement shared-password publisher roles (e.g., Role 5).
   - Enforce anti-hijack `clientId` collision checks (`canReplaceExistingClient`), unique per-connection slot tokens with idempotent release, and per-key / per-IP session caps.
   - See [references/protocol-and-auth.md](./references/protocol-and-auth.md).

3. **Phase 3 — Topic/Payload Authorization & Normalization**
   - Enforce `meshcore/{IATA}/{PUBLIC_KEY}/{subtopic}` (`packets`, `status`, `neighbors`, `raw`, `serial/responses`), normalize IATA (`XXX` forbidden; valid 3-letter IATA or `test`) and pubkey to uppercase, strip `retain: true` on all publisher/peer telemetry, silently sink unknown subtopics and direct `/internal` publishes via `$drop` (avoiding QoS 1 reconnect storms), and validate JSON `origin_id` (enriching missing `origin_id` on `/packets` for OffbandMesh compatibility).
   - Implement optional fail-closed CoreDrive RX / CoreScope client topics (`meshcore/client/{lowercase_64_hex_pubkey}/{packets,rf,regions,names,uplink}`) with strict per-subtopic schemas, prototype-pollution key rejection, and burst-tolerant dual token-bucket soft-dropping.
   - See [references/protocol-and-auth.md](./references/protocol-and-auth.md).

4. **Phase 4 — Forwarding ACL, Role 3 Filtering & LWT Race Protection**
   - Enforce subscribe ACLs: peers are publish-only; publishers may subscribe *only* to their own `meshcore/{IATA}/{OWN_PUBKEY}/serial/commands` (after IATA validation).
   - Enforce forward ACLs: block `$SYS/*`, `/internal`, and `/serial/*` for non-Admin subscribers; hide `meshcore/client/*` from Role 3 (`limited`) unless explicitly enabled; strip `SNR`, `RSSI`, `score` (`/packets`) and `stats`, `model`, `firmware_version` (`/status`) for Role 3 with `WeakMap<Buffer, Buffer>` caching.
   - Implement `MQTT_LWT_GRACE_MS` deferral, `refreshLwtPayloadIfStale`, and `lastStatusTimestamps` with `MAX_FUTURE_STATUS_SKEW_MS` (60s) to eliminate offline flicker and LWT/status races.
   - See [references/protocol-and-auth.md](./references/protocol-and-auth.md).

5. **Phase 5 — Rate Limiting, Region Filtering & Abuse Detection**
   - Add `RateLimiter` (10 unauth/failed attempts in 60s -> 5-minute IP block across HTTP/WS/TCP, bounded 10k entries), `ObserverRegionBlocklist` (60s block checked *after* Ed25519 signature verification), and optional `ALLOWED_REGIONS` (disconnect direct observers on mismatch; silently drop inbound peer packets on mismatch).
   - Add `AbuseDetector` with leaky token bucket, SHA-256 duplicate window, raw LoRa hex size check, 24h IATA change limit, `O(1)` 10s rolling rate ring buffer, 4-hour temporary mute timeout (`ABUSE_MUTE_DURATION_MS`, silently dropping packets), and batched transactional SQLite persistence with idle eviction.
   - Generate Admin-only retained `meshcore/{IATA}/{PUBKEY}/internal` throttled to 30s (or immediate on trust status transitions).
   - See [references/security-and-abuse.md](./references/security-and-abuse.md).

6. **Phase 6 — Origin-Only Multi-Peer Interconnect & Cross-Path Deduplication**
   - Initialize persistent Ed25519 peer identity (`PEER_PRIVATE_KEY` or auto-generated `<dataDir>/peer-identity.json`), accept inbound peers via `AUTHORIZED_PEERS` JWT or Role 4 accounts, and forward **strictly** local `ClientType.PUBLISHER` traffic (never `ClientType.PEER`).
   - Run bounded outbound WebSocket MQTT bridges (`PEER_N`) with `/status` coalescing, TTL pruning, `512 KiB` buffer backpressure, paced draining, 25s MQTT `PINGREQ` keepalives, 12h proactive JWT rotation, exponential backoff, and SHA-256 cross-path deduplication.
   - See [references/peering-and-scaling.md](./references/peering-and-scaling.md).

7. **Phase 7 — `$SYS/broker/#` Telemetry & Startup Banner**
   - Publish retained JSON + scalar metrics every `MQTT_SYS_INTERVAL_MS` (default 10s), deduplicating unchanged scalar strings and computing 1m/5m rolling traffic rates via a `60 x 5s` typed ring buffer.
   - Expose `Broker Peer Public Key`, active listeners, config source, region rules, and session caps in the startup banner.
   - See [references/config-sys-and-testing.md](./references/config-sys-and-testing.md).

8. **Phase 8 — Dual Configuration & Optional Horizontal Scaling**
   - Support `.env` / environment variables with optional JSON `CONFIG_FILE` / `--config` precedence (JSON overrides env; omitted keys fall back to env/defaults), and optional Redis clustering (`ENABLE_SCALE=true`) behind sticky/WebSocket-capable load balancers.
   - See [references/config-sys-and-testing.md](./references/config-sys-and-testing.md) and [references/peering-and-scaling.md](./references/peering-and-scaling.md).

9. **Phase 9 — Containerization, CI/CD & Verification Suite**
   - Package multi-arch (`linux/amd64`, `linux/arm64`) non-root (`PUID`/`PGID`) containers with `/health` healthchecks, Node 24-compatible GitHub Actions CI gating GHCR pushes on `main`/`v*.*.*`, and clean-teardown unit, security, peering, and 200-observer scale tests.
   - See [references/docker-ci-and-triage.md](./references/docker-ci-and-triage.md) and [references/config-sys-and-testing.md](./references/config-sys-and-testing.md).

---

## Non-Negotiable Engineering, Security & Workflow Rules

### Git, PR & Docker Workflow (`meshcore-mqtt-broker`)
- **Feature branches only**: Create and work on a dedicated feature branch off `main`. Do not commit directly to `main` or merge into `main` unless explicitly requested; the user creates and merges PRs manually.
- **No manual Docker builds on feature branches**: Do not build or push Docker images when working on feature branches unless explicitly asked. GitHub Actions (`.github/workflows/docker-build.yml`) builds and pushes `ghcr.io/dhovin/meshcore-mqtt-broker:latest` on `main` and `v*.*.*` tags. Do not add wildcard feature-branch push triggers to GHCR.
- **Upstream attribution**: When adapting changes or ideas from upstream (`michaelhart/meshcore-mqtt-broker`) or community forks (e.g., `EU-Meshcore-Analyzer/meshcore-mqtt-broker`), reference the source repo/PR and respect applicable licenses.

### Security & Protocol Invariants
- **Ed25519 JWT-only ingestion**: Do not add shared-password publisher accounts (e.g., Role 5) for observers or `meshcore/client/*` clients; keep publisher and client ingestion bound to Ed25519 JWT authentication.
- **No raw env logging (CodeQL)**: Never interpolate raw `process.env.*` values or substrings parsed from environment variables into `console.log`, `console.warn`, or `console.error` (triggers CodeQL `Clear-text logging of sensitive information`).
- **Origin-only peer forwarding**: Peer bridges forward only local observer traffic (`ClientType.PUBLISHER`) and never re-forward packets received from another peer broker.
- **Silent drop over disconnect on soft violations**: Unknown subtopics, muted publishers, client-topic rate-limit drops, and peer-forwarded `ALLOWED_REGIONS` mismatches must be silently dropped (`$drop`) without closing the socket, preventing QoS 1 reconnect storms.
- **Check blocklists after signature verification**: Always verify Ed25519 JWT signatures *before* checking/charging per-pubkey blocklists or session caps so unauthenticated spoofers cannot lock out real observers.
- **Observer hygiene**: Never add `meshtastic.org` to observer presets, always include `origin_id == {PUBLIC_KEY}` on JSON payloads, and decode packed `path_len` / 4-byte `transport_codes` accurately.

### Runtime, Testing & Documentation Sync
- **Keep Node.js versions aligned**: In Node.js builds, keep `.node-version`, `Dockerfile`, and `package.json` `engines.node` synchronized (minimum `>=24.22.1`; do not regress to Node 22).
- **Clean test teardown**: Ensure every integration test closes all Aedes/broker instances, HTTP/TCP/WebSocket servers, timers, and client sockets in teardown so test suites exit cleanly and never hang. Always pass `NotificationTimeoutSeconds` when running builds/tests.
- **Scale test awareness**: When tuning connection/rate-limit defaults (e.g., unauth connections per IP), run the full test suite including the 200-observer scale test to verify no regressions.
- **Documentation & config sync**: Whenever adding or modifying env vars, config options, subscriber roles, `$SYS` telemetry, or CLI/Docker behavior, update `.env.example`, `docker-compose.yml`, `Dockerfile` (`ENV` defaults), `config.example.json` (if present), `README.md`, `docs/portainer.md`, and `docs/unraid.md` in the same change.

---

## Bundled References & Scripts

- [references/observer-and-packet-capture.md](./references/observer-and-packet-capture.md): `meshcore-packet-capture` CLI, config precedence, broker presets, observer/CoreDrive topic templates, `/packets`/`/raw`/`/status` schemas, JWT client signing, and observer pitfalls.
- [references/protocol-and-auth.md](./references/protocol-and-auth.md): Language-agnostic MeshCore Ed25519 JWT wire spec (`orlp/ed25519` 64-byte keys + 128-hex signatures), Roles 1-4 ACLs, observer topics, CoreDrive `meshcore/client/*` schemas, LWT grace & stale-status rules, and Role 3 payload filtering.
- [references/peering-and-scaling.md](./references/peering-and-scaling.md): Origin-only multi-peer interconnect, `PEER_N` formats, `peer-identity.json`, queue coalescing & paced draining, SHA-256 cross-path deduplication, 200+ observer hot-path optimizations, and optional Redis clustering.
- [references/security-and-abuse.md](./references/security-and-abuse.md): `MqttStreamValidator` byte-level state machine, duplex backpressure, fail-closed `TRUSTED_PROXIES`, IP `RateLimiter`, `ObserverRegionBlocklist`, `AbuseDetector` 4-hour temporary mute + SQLite persistence, and CodeQL invariants.
- [references/config-sys-and-testing.md](./references/config-sys-and-testing.md): Complete env var + JSON `CONFIG_FILE` schema, HTTP `/health` & startup banner contract, full `$SYS/broker/#` topic hierarchy & `60 x 5s` rolling rate math, and test suite blueprint.
- [references/docker-ci-and-triage.md](./references/docker-ci-and-triage.md): Multi-arch Dockerfile, GitHub Actions CI/CD, Compose/Portainer/Unraid/Cloudflare Tunnel patterns, and the complete Docker & Peering triage runbook (legacy image traps, pubkey recovery, YAML audits).
- [scripts/verify_jwt.py](./scripts/verify_jwt.py): Offline stdlib validator for MeshCore Ed25519 JWT headers, claims, 128-hex signature format, and `v1_{PUBKEY}` username matching.
