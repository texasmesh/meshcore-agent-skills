# Docker, CI/CD & Deployment Triage Runbook

Reference for container packaging, GitHub Actions CI/CD, operator deployments (Docker Compose, Portainer, Unraid, Cloudflare Tunnels), and troubleshooting live deployments.

---

## 1. Production Multi-Arch Container (`Dockerfile`)

- **Base runtime**: `FROM node:24-alpine` (keep synchronized with `.node-version` and `package.json` `engines.node >= 24.22.1`; for Go/Rust rewrites, use a static distroless/alpine runtime with `wget` and `su-exec`).
- **QEMU ARM64 CI build guard**: In Node.js `Dockerfile`s, pass `NODE_OPTIONS="--jitless"` during `npm ci` / `npm run build` / `npm prune --omit=dev` to prevent V8 ARM64 JIT `SIGILL` crashes under QEMU emulation.
- **Non-root `PUID`/`PGID` entrypoint (`docker-entrypoint.sh`)**:
  - Install `wget` (for healthchecks) and `su-exec`.
  - When running as UID `0`, compute `DATA_DIR=$(dirname "${ABUSE_PERSISTENCE_PATH:-/data/abuse-detection.db}")`, `mkdir -p "$DATA_DIR"`, `chown -R "${PUID}:${PGID}" "$DATA_DIR"`, and drop privileges via `exec su-exec "${PUID}:${PGID}" "$@"`.
- **Defaults & Healthcheck**:
  - Pre-populate safe `ENV` defaults in `Dockerfile` so container deploys don't crash on missing `.env` keys.
  - `EXPOSE 8883 1883`
  - `HEALTHCHECK --interval=30s --timeout=5s --start-period=10s --retries=3 CMD wget --no-verbose --tries=1 --max-redirect=0 --spider http://127.0.0.1:${MQTT_WS_PORT:-8883}/health || exit 1`
- **Log rotation**: Configure Compose `logging` driver `json-file` (`max-size: "10m"`, `max-file: "3"`).

---

## 2. GitHub Actions CI/CD (`.github/workflows/docker-build.yml`)

- **Node 24 action majors**: Use current Node 24-compatible action versions (e.g., `actions/checkout@v7`, `actions/setup-node` / `actions/setup-python@v7`, `actions/upload-artifact@v7`, `softprops/action-gh-release@v3`) instead of deprecated Node 20 majors (`v4`/`v5`).
- **Triggers**:
  - Run `test` + build on `push` to `main`/`master` and `tags: ['v*.*.*']`, plus `pull_request` to `main`/`master` (ignoring `**.md` and `docs/**`).
  - **Do NOT** add wildcard feature-branch push triggers that push throwaway branch tags to GHCR.
- **Multi-arch Build & Push**:
  - Gate `build-and-push` on `needs: test`.
  - Use `docker/setup-qemu-action` + `docker/setup-buildx-action` with `platforms: linux/amd64,linux/arm64`.
  - Publish `:latest` on `main`/`master` and semver tags on `vX.Y.Z` to `ghcr.io/<owner>/<repo>` (never overwrite a rolling release for versioned GitHub Releases).
  - Optional `PORTAINER_WEBHOOK_URL` secret trigger on `main` pushes.

---

## 3. Operator Deployment Best Practices

- **Preserve live volumes**: Never recommend removing `/data` (`meshcore_data`) volumes holding `peer-identity.json`, `abuse-detection.db`, or custom `config.json`.
- **Cloudflare Tunnels**: Point ingress to `http://meshcore-mqtt-broker:8883` (or `http://localhost:8883`), keep `TRUSTED_PROXIES` scoped to the `cloudflared` container/subnet if real client IPs are needed, and rely on the broker's 25s peer keepalive + WebSocket ping/pong to keep tunnel streams alive.
- **Plain TCP MQTT (`ENABLE_TCP_MQTT=true`)**: Always bind `127.0.0.1:1883:1883` or keep on an isolated private Docker/VPN network because port `1883` has no TLS.

---

## 4. Docker & Peering Triage Runbook

Use this checklist whenever reviewing a user's `docker-compose.yml`, Portainer stack, or container startup logs.

### Step 1: Verify Image & Runtime Fingerprints
- **Canonical image**: `ghcr.io/dhovin/meshcore-mqtt-broker:latest`
- **Legacy image trap**: `ghcr.io/dhovin/meshcore-mqtt-broker-docker:latest` is an older, separate image that lacks Ed25519 peer identity generation and modern `$SYS`/peering features.
- **Old-image log fingerprints**:
  - `Node Version: v22.x` (current image runs Node `v24.x` via `node:24-alpine`).
  - `__internal_relay` subscriber or `ENABLE_OUTBOUND_RELAY` env var (neither exists in `meshcore-mqtt-broker`).
  - Startup banner reading `▲▲▲ MESHCORE MQTT BROKER STARTUP / REBOOT DETECTED ▲▲▲` with no `Broker Peer Public Key:` line.
- **Remediation**:
  1. Change `image:` to `ghcr.io/dhovin/meshcore-mqtt-broker:latest`.
  2. Force re-pull and recreate:
     - Compose CLI: `docker compose pull && docker compose up -d --force-recreate`
     - Portainer Stacks: toggle **"Re-pull image and redeploy"** ON and click **Update the stack**.
  3. Verify running image: `docker inspect --format '{{.Config.Image}}' meshcore-mqtt-broker`.

### Step 2: Check Peer Identity & Server Migration
- Without `PEER_PRIVATE_KEY`, the broker auto-generates an Ed25519 identity on first start and saves it to `/data/peer-identity.json` (`dirname(ABUSE_PERSISTENCE_PATH)`).
- Confirm startup logs contain:
  - `[PEER] Broker peer identity initialized - Public Key: <64-HEX>`
  - `Broker Peer Public Key:     <64-HEX>`
  - Or read `$SYS/broker/public_key` as a Role 1 (`admin`) subscriber.
- **Moving hosts without rotating pubkey**: Copy `/data/peer-identity.json` from the old `/data` volume to the new `/data` volume (or set `PEER_PRIVATE_KEY` to its `privateKeyHex`), then restart.

### Step 3: Audit `docker-compose.yml` / Portainer YAML
- **`PEER_N` formatting**:
  - Quote strings containing `|` in YAML: `"PEER_1=wss://mqtt.example.com:443|mqtt.example.com"` or `"PEER_1=wss://mqtt.example.com|user|pass"`.
  - Check for hostname typos between URL and `targetAudience` (e.g., `conchan.net` vs `comchan.net`).
  - Check port `:443` vs `:8883`: omit `:8883` when the remote peer terminates TLS on `443` (Cloudflare Tunnel / reverse proxy).
  - Verify sequential numbering (`PEER_1`, `PEER_2`, ...) with no gaps.
- **Port mappings (`HOST:CONTAINER`)**:
  - Container-side ports must match `MQTT_WS_PORT` and `MQTT_TCP_PORT` (e.g., `${MQTT_WS_PORT:-8883}:${MQTT_WS_PORT:-8883}` — a mismatch like `${MQTT_WS_PORT:-8883}:7883` breaks ingress).
  - Comment out TCP port mapping if `ENABLE_TCP_MQTT=false`, or bind `127.0.0.1:` when enabled.
- **Healthchecks & Uptime Kuma**:
  - Healthcheck must target `/health` (or `/healthz`) with `--max-redirect=0` and `|| exit 1` (never `|| exit 0`, which masks crashes, and remember `$$` escaping inside Compose YAML: `http://127.0.0.1:$${MQTT_WS_PORT:-8883}/health`).
  - Point Uptime Kuma HTTP monitors at `/health` (always returns `200 OK` JSON even when `HTTP_REDIRECT_URL` redirects `/` with `302`).
- **Audience & Secrets**:
  - Watch for unreplaced placeholder fallback `AUTH_EXPECTED_AUDIENCE=${AUTH_EXPECTED_AUDIENCE:-mqtt.yourdomain.com}` (use actual broker domain, or empty `${AUTH_EXPECTED_AUDIENCE:-}` to skip audience check).
  - Warn users to rotate hardcoded production passwords accidentally pasted into shared YAML snippets.

### Step 4: Mosquitto Bridge & Subscriber Checks
- **Mosquitto pull bridge**: Use Role `2` (`full_access`) or Role `1` (`admin`) so the broker allows Mosquitto's `$SYS/broker/connection/<id>/state` publish without rejecting or disconnecting the bridge.
- **Sequential `SUBSCRIBER_N`**: Loader stops at the first missing number (`SUBSCRIBER_1`, `SUBSCRIBER_2`, ... with no gaps).
