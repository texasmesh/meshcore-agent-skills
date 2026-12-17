# MeshCore Radio, Virtual Companion & Event-Driven Alerting Reference

Detailed MeshCore communication and radio etiquette recipes linked from [SKILL.md](../SKILL.md).

---

## 1. Companion Client Connection (Official `meshcore` or Zero-Dependency `asyncio` TCP)

Choose between the official `meshcore>=2.2.0` Python package or a zero-dependency embedded `asyncio` frame client (`dependencies = []` for instant offline wheel installs):

### Option A: Official `meshcore` Library
Connect to the configured Virtual Companion port (starts at `5050` for the first companion and increments to `5051`, `5052`, etc.):

```python
from meshcore import MeshCore
from meshcore.events import EventType

mc = await MeshCore.create_tcp(host=companion_host, port=companion_port)  # Default port: 5050
mc.subscribe(EventType.CHANNEL_MSG_RECV, on_channel_message)
mc.subscribe(EventType.CONTACT_MSG_RECV, on_contact_message)
```

### Option B: Zero-Dependency Embedded `asyncio` TCP Frame Client
Embed the MeshCore frame constants directly in `mesh/constants.py` and speak the `<` (`0x3c`) / `>` (`0x3e`) + 2-byte LE length TCP frame protocol over `asyncio.open_connection` (see [companion-frame-and-ui.md](./companion-frame-and-ui.md#4-zero-dependency-python-tcp-client-layouts--command-mailbox-hygiene)).
- **Dual-Port Fallback:** Try `companion_port` first with automatic `5050` <-> `5000` fallback, record `active_port`, and publish `port`, `node_name`, and `public_key` into `runtime.json`.
- **Quiet Reconnect Backoff:** Use progressive backoff (`[5, 10, 20, 30, 60]` seconds) and log connection-refused only once at `INFO` so hardware/telemetry plugins run cleanly even when no Companion is running.
- **Protocol Reply Distinction:** `CMD_SEND_TXT_MSG` (`2`) expects **`RESP_CODE_SENT` (`6`)**, whereas `CMD_SEND_CHANNEL_TXT_MSG` (`3`), `CMD_SET_DEVICE_TIME` (`6`), and `CMD_SEND_SELF_ADVERT` (`7`) expect **`RESP_CODE_OK` (`0`)**.

---

## 2. Additive Channel Provisioning (Never Overwrite Slots!)

Virtual Companion channels must be provisioned **additively**:
- Slot 0 is reserved for `Public`.
- Existing user-configured channels on slots 1..N must be preserved. Never overwrite, shift, or delete existing slots.
- Algorithm: Query all slots. Reuse any slot that already has the desired channel name. Allocate unmapped channels to the first available empty slot (`channel_name == ""` or null secret).

```python
async def provision_channels(mc, desired_channels: list[str], max_channels: int = 8) -> dict[str, int]:
    mapped: dict[str, int] = {}
    empty_slots: list[int] = []

    for slot in range(max_channels):
        info = await mc.commands.get_channel(slot)
        name = info.payload.get("channel_name", "").strip()
        secret = info.payload.get("channel_secret")
        if not name or secret == b"\x00" * 16:
            if slot > 0:
                empty_slots.append(slot)
        else:
            for ch in desired_channels:
                # Preserve leading '#' so hash channels (#test) are never conflated with private channels (test)
                if name.lower() == ch.lower():
                    mapped[ch] = slot

    for ch in desired_channels:
        if ch not in mapped and empty_slots:
            slot = empty_slots.pop(0)
            await mc.commands.set_channel(slot, ch, generate_channel_secret(ch))
            mapped[ch] = slot

    return mapped
```

---

## 3. Text Cleaning, 135-Byte Clamping & Word-Boundary Chunking

MeshCore radio packets fail or drop if payload text exceeds **135 bytes**. Strip disallowed control characters (`[\x00-\x08\x0b\x0c\x0e-\x1f\x7f]`), collapse repeated whitespace, and either clamp to 135 UTF-8 bytes or split multi-part replies on word boundaries (`max_chunk_bytes = 120`–`135`):

```python
import re

_DISALLOWED_CHARS = re.compile(r"[\x00-\x08\x0b\x0c\x0e-\x1f\x7f]")
_MULTIPLE_SPACES = re.compile(r"[ \t]+")

def clean_for_radio(text: str) -> str:
    text = _DISALLOWED_CHARS.sub("", str(text or ""))
    return _MULTIPLE_SPACES.sub(" ", text).strip()

def clamp_lora_message(text: str, max_bytes: int = 135) -> str:
    raw = clean_for_radio(text)
    encoded = raw.encode("utf-8")
    if len(encoded) <= max_bytes:
        return raw

    ellipsis_bytes = b"..."
    target = max_bytes - len(ellipsis_bytes)
    trimmed = encoded[:target]
    while trimmed:
        try:
            return trimmed.decode("utf-8") + "..."
        except UnicodeDecodeError:
            trimmed = trimmed[:-1]
    return "..."

def split_for_meshcore(text: str, max_chunk_bytes: int = 120) -> list[str]:
    text = clean_for_radio(text)
    if not text:
        return []
    if len(text.encode("utf-8")) <= max_chunk_bytes:
        return [text]
    chunks, current, cur_len = [], [], 0
    for word in text.split(" "):
        wlen = len(word.encode("utf-8"))
        sep = 1 if current else 0
        if cur_len + sep + wlen <= max_chunk_bytes:
            current.append(word)
            cur_len += sep + wlen
        else:
            if current:
                chunks.append(" ".join(current))
                current, cur_len = [], 0
            while len(word.encode("utf-8")) > max_chunk_bytes:
                part = word.encode("utf-8")[:max_chunk_bytes].decode("utf-8", errors="ignore")
                chunks.append(part)
                word = word[len(part):]
            if word:
                current.append(word)
                cur_len = len(word.encode("utf-8"))
    if current:
        chunks.append(" ".join(current))
    return chunks
```

---

## 4. Inbound Radio Frame Sanitization

Incoming packets frequently contain sender prefixes added by radio companion bridges or clients (`@[BotName]`, `KI5ABC: Hello`, `KI5ABC 📡: 76131`). Strip prefixes before parsing bot commands, keywords, or queries:

```python
import re

def sanitize_mesh_text(raw_text: str) -> str:
    clean = re.sub(r"^@\[[^\]]+\]\s*", "", str(raw_text or "")).strip()
    clean = re.sub(r"^[^:\[\]\r\n]{1,40}:\s*", "", clean).strip()
    clean = re.sub(r"^@\[[^\]]+\]\s*", "", clean).strip()
    return clean

# Match query triggers exactly or with trailing arguments, and reply on the originating medium
def matches_trigger(clean_text: str, triggers: tuple[str, ...]) -> bool:
    lower = clean_text.casefold()
    return any(lower == t or lower.startswith(f"{t} ") for t in triggers if t)

# Reply routing: DM -> send_direct_text(msg.sender_prefix, reply); Channel -> send_channel_text(msg.channel_idx, reply)
```

---

## 5. Outbound Priority TX Queue

Maintain an asynchronous priority queue with rate pacing (`PRIORITY_ALERT = 0`, `PRIORITY_REPLY = 1`, `PRIORITY_BROADCAST = 2`) to ensure urgent alerts bypass routine telemetry and prevent channel congestion.

---

## 6. Event-Driven Alerting vs. Periodic Beacons (Radio Etiquette)

To conserve LoRa airtime and prevent notification fatigue on mesh networks:
- **Silent During Normal Operation & Migration Escape Hatch:** Hardware, sensor, and infrastructure monitors must default to `telemetry_beacon_interval_seconds = 0` (no routine hourly/periodic status pings when everything is normal). When auto-migrating legacy `3600 -> 0` values on upgrade, honor an explicit opt-in escape hatch flag (e.g., `explicit_hourly_beacon: true`) for operators who genuinely want periodic beacons.
- **4-Stage Fault & Outage State Machine (with Hardware Health Flags):**
  1. **Instant Fault Entry Alert:** Trigger immediately on transition into a fault/outage state (e.g., `ONLINE -> ONBATT`), recording `fault_start_time` and `last_progress_time`.
  2. **Periodic Progress Updates Only During Active Fault:** While the fault condition remains active, emit periodic progress updates at a configurable interval (e.g., `outage_update_interval_seconds = 600` for 10-minute updates) reporting elapsed time (`format_duration(now - fault_start_time)`) and remaining capacity/runtime.
  3. **Instant Recovery Notice with Total Duration:** When returning to normal state, send a single recovery alert including total fault duration (`after 24m 15s`) and clear the progress timers.
  4. **Hardware Flag & Debounced Comm-Loss Alerts:** Track stateful edge-triggered hardware conditions (`OVERLOAD` / `OVERLOAD_CLEARED`, `REPLACEBATT` battery replacement) and separate transient poll hiccups from true hardware disconnection by requiring `N >= 2` consecutive failed polls before firing `COMM_LOST` (and firing `COMM_RESTORED` on reconnection).

---

## 7. Multi-Recipient Encrypted Direct Alerts & Safety Mute

For private infrastructure telemetry (e.g., repeater UPS status, system health, private alarms):
- **Encrypted Direct Delivery:** Store `direct_recipients` deduplicated by 6-byte (`12` hex char) prefix (`pubkey[:12]`) and mirror `[0]` to legacy `direct_recipient_pubkey` / `direct_recipient_name`. Because `CMD_SEND_TXT_MSG` addresses one 6-byte prefix per frame, dispatch alerts **sequentially** to each configured recipient (`send_msg` / `send_direct_text`), catching per-recipient exceptions so a single timeout never blocks remaining recipients.
- **No Unintended Public Broadcast Fallback:** If no recipients are configured or valid, **mute** outbound alerts and log a clear notice rather than falling back to broadcasting sensitive infrastructure alerts on the public mesh channel.

---

## 8. Clean Socket Shutdown & Cross-Platform Signal Handling

- **Reader Loop EOF Suppression:** When using custom async TCP streams or companion clients, suppress expected socket read cancellations (`asyncio.IncompleteReadError`, `ConnectionError`, `OSError`) inside the reader loop so normal plugin restarts or container stops do not emit noisy tracebacks.
- **POSIX + Windows Signal Handling:** Register `loop.add_signal_handler(sig, stop_event.set)` on POSIX and fall back to `signal.signal(sig, ...)` on `win32` (since `ProactorEventLoop` raises `NotImplementedError`).
- **Orderly Teardown:** On shutdown, `await mesh_client.close()` (canceling reader task + closing socket) **before** canceling background tasks and `await asyncio.gather(*tasks, return_exceptions=True)`.
