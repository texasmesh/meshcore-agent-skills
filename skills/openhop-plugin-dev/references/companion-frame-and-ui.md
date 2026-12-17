# openHop Companion REST, WebSocket Frame Proxy & UI Patterns

Verified contracts against `openhop-dev/openhop_repeater`, `openhop-dev/openhop_core`, `meshcore-dev/meshcore_py`, and production plugin implementations.

---

## 1. openHop Repeater Plugin & Companion Endpoints

| Endpoint | Method | Purpose & Notes |
|---|---|---|
| `/api/plugins/runtime?id=<id>` | `GET` | Returns `{ "id": "<id>", "exists": true, "runtime": { ... } }` — always unwrap `.runtime` before reading plugin metrics. |
| `/api/plugins/settings?id=<id>` | `GET` | Returns saved plugin config (`{ id, config }` or `{ saved }`), which may include `_runtime` on older hosts. |
| `/api/plugins/settings` | `POST` | Saves config (`{ id, config, restart: true \| false }`). Strip `_runtime` (and `pending_commands` on normal saves). |
| `/api/plugins/install` | `POST` | Multipart upload (`-F "wheel=@...whl"`) to install or upgrade a plugin wheel. |
| `/api/plugins/enable` | `POST` | Enables an installed plugin (`{ "id": "<id>" }`). |
| `/api/companion` | `GET` | Lists Virtual Companions (`companion_name`, `node_name`, `public_key`, `is_running`). |
| `/api/companion/contacts` | `GET` | Returns all stored companion nodes (`public_key`, `name`, `adv_type`, `flags`, `out_path_len`, `last_advert_timestamp`). Fallback: `/api/contacts`. |
| `/api/companion/stats?type=packets&companion_name=<name>` | `GET` | Returns packet counters (`recv`, `sent`, `flood_tx`, `direct_tx`, `flood_rx`, `direct_rx`, `recv_errors`). |
| `/api/companion/send_text` | `POST` | Sends an encrypted direct message immediately (`{ pub_key, text }`). |
| `/api/send_advert` | `POST` | **Repeater-only** advert (`{"mode": "direct" \| "flood"}`). Does **not** advertise Virtual Companions. |

> [!IMPORTANT]
> `openhop_repeater` has **no** REST endpoint to advertise a Virtual Companion. Interactive Virtual Companion adverts must be sent as binary frames over `/ws/companion_frame` (from the UI) or over the companion TCP frame server (`CMD_SEND_SELF_ADVERT`, `0x07`).

### Response-Shape Normalization (`/api/companion`, `/api/companion/contacts`, `/api/companion/stats`)
openHop endpoints can return either bare arrays/objects or `{ data: ... }` / `{ contacts: ... }` envelopes:
- **Companion list:** Normalize `Array.isArray(json) ? json : json?.data || []`, then select `items.find((c) => c && c.companion_name && c.is_running !== false) || items.find((c) => c && c.companion_name) || items[0]`.
- **Contacts list:** Normalize `Array.isArray(res) ? res : res?.data || res?.contacts || []`.
- **Packet stats:** Unwrap `const stats = json?.data && typeof json.data === "object" ? json.data : json;` and verify `typeof stats?.direct_tx === "number"`.

---

## 2. Contact-Only Filtering (`adv_type`), ARIA Combobox & Multi-Recipient DMs

`/api/companion/contacts` returns all MeshCore advertisement types mixed together:

| `adv_type` | MeshCore Constant | Node Role | Include in DM Contact Picker? |
|---|---|---|---|
| `0` | `ADV_TYPE_NONE` | Unknown / Transient | **No** |
| `1` | `ADV_TYPE_CHAT` | Personal Chat / Companion | **Yes** |
| `2` | `ADV_TYPE_REPEATER` | Repeater | **No** |
| `3` | `ADV_TYPE_ROOM` | Room Server | **No** |
| `4` | `ADV_TYPE_SENSOR` | Sensor | **No** |

### Strict Contact Filter (`isChatContact`)
1. Require a non-empty `public_key` or `pubkey`.
2. Reject if any boolean exclusion flag is truthy: `is_repeater`, `is_room`, `is_room_server`, `is_sensor`.
3. Resolve the type across field aliases: `contact.type ?? contact.contact_type ?? contact.adv_type ?? contact.node_type ?? contact.role`. Reject if missing/empty.
4. If numeric (`typeof rawType === "number" || /^\d+$/.test(String(rawType).trim())`), allow **only** `Number(rawType) === 1`.
5. Otherwise normalize lowercase and reject strings containing `"repeater"`, `"sensor"`, `"room"`, `"server"`, `"none"`, or `"unknown"`, allowing only `{"chat", "companion", "contact", "client", "user", "adv_type_chat"}`.
6. Deduplicate contacts by lowercase `public_key`, sort case-insensitively by `name` (`localeCompare(..., undefined, { sensitivity: "base" })`), and display an accessible hint showing how many repeaters/sensors/room servers were hidden.

### WAI-ARIA Searchable Combobox & Keyboard UX
Build the combobox with semantic attributes and purely with `document.createElement` / `textContent` / `replaceChildren` (zero `innerHTML` or inline handlers):
- `<input type="search" role="combobox" aria-autocomplete="list" aria-expanded="false" aria-controls="contact-listbox">` + `<ul role="listbox">` filtering by `name` and `public_key` hex.
- **Keyboard & IME Handling:** Guard `keydown` with `if (e.isComposing) return;`. Support `ArrowDown` / `ArrowUp` (wrapping modulo option count, updating `aria-selected`, `.active`, `aria-activedescendant`, and `activeEl.scrollIntoView({ block: "nearest" })`), `Enter` (selecting `activeOptionIndex` or sole filtered match), and `Escape` (closing listbox first, then clearing query).
- **Focus & Outside Click:** Prevent blur race on option click via `li.addEventListener("mousedown", (e) => e.preventDefault())`, and close the listbox on `document` `pointerdown` outside the combobox container.
- **Live Feedback Region:** Render status notices inside `<span role="status" aria-live="polite">` with an auto-clear timer.

### UI Dirty-State & Hydration Discipline
When the dashboard polls `/api/plugins/runtime` every 2.5–3s, never overwrite unsaved user edits:
- Track `savedRecipients`, `stagedRecipients`, `recipientsHydrated`, and `isDirty` (paired with an `"Unsaved changes"` pill).
- Only hydrate `stagedRecipients` from polled runtime payloads when `!recipientsHydrated && !isDirty && runtimeRecipients.length > 0`.
- When clicking **Save Recipients**, auto-commit any non-empty manual `pubkey` / `label` fields first so operators do not lose un-clicked manual entries, then `POST /api/plugins/settings` with `restart: true`.

### Multi-Recipient Storage (`direct_recipients`) & Immediate Test DM
- Accept `{ "pubkey": "<hex>", "name": "<label|null>" }`, `{ "public_key": ... }`, or bare hex strings (`>= 12` hex chars / 6 bytes).
- **Deduplicate by 6-byte (`12` hex char) routing prefix** (`pk[:12]`): if a duplicate prefix arrives with a longer key (e.g., full 32-byte key replacing a 6-byte prefix), keep the longer `pubkey` while preserving any existing non-null `name`.
- Mirror `direct_recipients[0]` onto legacy `direct_recipient_pubkey` / `direct_recipient_name` (or `null` when empty), and auto-migrate legacy single-recipient `config.json` files to disk in `load_settings()`.
- **Immediate Test DM:** Dispatch test DMs directly via `POST /api/companion/send_text` (`{ pub_key, text }`) against staged recipients (or pending manual input even before saving), reporting per-recipient success and partial failures cleanly.
- **CSP-Safe Unit-Testable Helpers:** Expose pure UI functions (`isChatContact`, `filterContacts`, `normalizeRecipients`, `buildZeroHopAdvertFrame`, `parseFrameResponseCode`) via a frozen global object `window.__openHop<Plugin>Helpers = Object.freeze({ ... })` inside the IIFE so Node/browser tests can assert them without breaking CSP.

---

## 3. Direct `/ws/companion_frame` Proxy (Interactive Companion Frames)

For one-shot interactive companion actions from a plugin Web UI (such as sending a **zero-hop self-advert**, since `/api/send_advert` is repeater-only), connect directly to openHop Repeater's built-in WebSocket-to-TCP pipe:

```text
ws(s)://<host>/ws/companion_frame?companion_name=<companion_name>&token=<jwt>
```

### Wire Framing
- **Inbound (browser -> companion):** `0x3c` (`'<'`) + 2-byte little-endian `length` + `payload`
- **Outbound (companion -> browser):** `0x3e` (`'>'`) + 2-byte little-endian `length` + `payload`

### Canonical `CMD_SEND_SELF_ADVERT` (`0x07`) Payloads
Matches `meshcore_py` (`src/meshcore/commands/device.py`) and `openhop_core` (`_cmd_send_self_advert`):
- **Zero-hop advert (1 byte):** `b"\x07"` -> WebSocket bytes `[0x3c, 0x01, 0x00, 0x07]`
- **Flood advert (2 bytes):** `b"\x07\x01"` -> WebSocket bytes `[0x3c, 0x02, 0x00, 0x07, 0x01]`

### Browser Binary Parsing, `direct_tx` Verification & Mailbox Fallback
1. Read `beforeStats` via `GET /api/companion/stats?type=packets&companion_name=<name>`.
2. Open `/ws/companion_frame` with `ws.binaryType = "arraybuffer"` (also handle `Blob` via `await event.data.arrayBuffer()`), send `[0x3c, 0x01, 0x00, 0x07]`, and append chunks into a growable `Uint8Array` `rxBuffer`.
3. Scan `rxBuffer` for `0x3e` + 2-byte LE `length` + `payload` (waiting if `offset + 3 + length > buffer.length`):
   - Ignore unsolicited push frames (`payload[0] >= 0x80`, e.g. `0x88`) and `RESP_CODE_CURR_TIME` (`9`).
   - Resolve on `RESP_CODE_OK` (`0`) or `RESP_CODE_ERR` (`1`, optional error byte `payload[1]`).
4. **Close the WebSocket immediately** (`ws.close(1000, "done")`) — `CompanionFrameServer` is **single-client** and evicts any prior TCP client while open.
5. Read `afterStats` via `GET /api/companion/stats?type=packets&companion_name=<name>` and confirm `afterStats.direct_tx > beforeStats.direct_tx` before reporting RF transmission success.
6. If WebSockets fail or time out (`6000ms`), fall back automatically to the plugin daemon Command Mailbox (`pending_commands` -> `pollCommandResult(cmdId, 10000)`).

---

## 4. Zero-Dependency Python TCP Client Layouts & Command Mailbox Hygiene

Plugins that embed the MeshCore frame constants directly (for zero-dependency `dependencies = []` instant offline wheels) use pure stdlib `asyncio` TCP streams with the following verified wire layouts:

### Verified Protocol Constants & Byte Layouts (`openhop_core` / `meshcore_py`)
- **Frame Delimiters:** `FRAME_INBOUND_PREFIX = 60` (`'<'`), `FRAME_OUTBOUND_PREFIX = 62` (`'>'`), followed by 2-byte little-endian length (`struct.pack("<H", len(payload))`).
- **`CMD_APP_START` (`1`):** `bytes([1, 0x03]) + b"      " + b"<app-name>"` (7-byte reserved prefix + app name).
- **`RESP_CODE_SELF_INFO` (`5`):**
  - `public_key` (32 bytes): `frame[4:36].hex()`
  - `node_name` (UTF-8): `frame[58:].split(b"\x00", 1)[0].decode("utf-8", errors="replace").strip()`
- **`CMD_DEVICE_QUERY` (`22`):** `bytes([22, 3])`
- **`CMD_SET_DEVICE_TIME` (`6`):** `bytes([6]) + struct.pack("<I", int(time.time()))` -> `RESP_CODE_OK` (`0`) / `RESP_CODE_ERR` (`1`). Send during handshake so self-adverts carry valid wall-clock timestamps.
- **`CMD_SEND_TXT_MSG` (`2`):**
  - Request: `bytes([2, TXT_TYPE_PLAIN, 1]) + struct.pack("<I", 0) + recipient_prefix[:6] + text.encode("utf-8", "replace")`
  - Reply: expects **`RESP_CODE_SENT` (`6`)** (not `RESP_CODE_OK`) or `RESP_CODE_ERR` (`1`).
- **`CMD_SEND_CHANNEL_TXT_MSG` (`3`):**
  - Request: `bytes([3, TXT_TYPE_PLAIN, channel_idx]) + struct.pack("<I", int(time.time())) + text.encode("utf-8", "replace")`
  - Reply: `RESP_CODE_OK` (`0`) or `RESP_CODE_ERR` (`1`).
- **`CMD_SEND_SELF_ADVERT` (`7`):** `bytes([7])` (zero-hop) or `bytes([7, 1])` (`ADVERT_TYPE_FLOOD = 1`) -> `RESP_CODE_OK` (`0`) or `RESP_CODE_ERR` (`1`).
- **`CMD_SYNC_NEXT_MESSAGE` (`10`):** Triggered by unsolicited `PUSH_CODE_MSG_WAITING` (`131` / `0x83`) or `2.0s` fallback poll. Loop until `RESP_CODE_NO_MORE_MESSAGES` (`10`), parsing `RESP_CODE_CONTACT_MSG_RECV` (`7`) / `V3` (`16`) (`sender_prefix = frame[1:7]`, `timestamp = <I` at `9:13`, `text = frame[13:]`) and `RESP_CODE_CHANNEL_MSG_RECV` (`8`) / `V3` (`17`) (`channel_idx = frame[1]`, `sender_prefix = frame[2:8]`, `timestamp = <I` at `8:12`, `text = frame[12:]`).
- **`CMD_GET_STATS` (`56`) with `STATS_TYPE_PACKETS` (`2`):**
  - Request: `bytes([56, 2])`
  - Reply `RESP_CODE_STATS` (`24`), `len >= 30`, `frame[1] == 2`:
    `recv, sent, flood_tx, direct_tx, flood_rx, direct_rx, recv_errors = struct.unpack("<IIIIIII", frame[2:30])`

### Client & Mailbox Reliability Rules
1. **Dual-Port Fallback & Live Metadata:** Probe `companion_port` first with automatic `5050` <-> `5000` fallback, update `active_port`, and publish `port`, `node_name`, and `public_key` into `runtime.json`. Use progressive reconnect backoff (`[5, 10, 20, 30, 60]` seconds) and log connection-refused only once at `INFO` so optional-radio plugins stay quiet when no Companion is running.
2. **Flush Stale Frames Before Sending:** Inside `_send_command_expect()` (under `_command_lock`), drain any unread frames from `_response_queue` immediately before writing a new command so an earlier `RESP_CODE_OK` cannot spoof a subsequent command. Ignore `RESP_CODE_CURR_TIME` (`9`) and unsolicited pushes (`code >= 0x80`) while waiting.
3. **Short Per-Command Timeouts:** Keep individual TCP command timeouts (`3s`–`6s`) strictly shorter than UI mailbox poll timeouts (`10s`), otherwise sequential commands (stats + advert + stats) will exceed the UI deadline.
4. **Fast Mailbox Polling & Safe `_runtime` Mirroring:** Poll `pending_commands` every `0.5s` (independently of the `3.0s` telemetry interval) and flush `runtime.json` immediately when a command is handled. When mirroring `_runtime` into `config.json` for older openHop hosts, read `config.json` first, abort the write on read/parse failure, and preserve existing `pending_commands` and user settings.
