---
name: meshcore-python-cli
description: >-
  Guide for building MeshCore Python bots, Virtual Companion clients, and CLI automation
  using the official meshcore library and meshcore-cli (meshcli). Use when connecting
  to MeshCore nodes via Serial, TCP, or BLE, provisioning channels, parsing inbound
  messages, clamping radio text, rate-limiting replies, or running repeater commands.
---

# MeshCore Python SDK & CLI Development

Practical patterns for `meshcore` (`>=2.2.0` / `2.3.7`) and `meshcore-cli` (`meshcli`).

## 1. Connecting via Serial, TCP, or BLE

```python
from meshcore import MeshCore
from meshcore.events import EventType

# TCP (Physical Wi-Fi node port 5000, or Virtual Companion port 5050+)
mc = await MeshCore.create_tcp(host="127.0.0.1", port=5000, debug=False)

# USB Serial
mc = await MeshCore.create_serial(port="/dev/ttyUSB0", baudrate=115200)

# BLE (on macOS, pass a BleakClient(address) instance as `client=...`)
mc = await MeshCore.create_ble(address="AA:BB:CC:DD:EE:FF", pin=False)
```

Immediately after connecting:

```python
mc.auto_update_contacts = True
mc.set_decrypt_channel_logs(True)
await mc.ensure_contacts()
await mc.start_auto_message_fetching()
```

- **Command serialization**: Serialize calls into `mc.commands.*` with an `asyncio.Lock` so concurrent handlers do not interleave frames on the single underlying transport.
- **Clean teardown**: Unsubscribe/close `mc` before canceling background tasks, and handle POSIX `loop.add_signal_handler` with `signal.signal` fallback on Windows (`ProactorEventLoop` raises `NotImplementedError`).

## 2. Channel Provisioning & Radio Text Discipline

- **Additive channel provisioning**: Slot `0` is `Public`. Query all slots (`0..7`), reuse existing matching names (case-insensitively, preserving leading `#` so `#test` never collides with `test`), and write missing `#hashtag` channels (`SHA256("#name")[:16]`) only into empty non-zero slots. Never overwrite slot `0` or fall back to `Public` if a channel is missing.
- **135-byte UTF-8 clamping & word-boundary chunking**: Strip control chars (`[\x00-\x08\x0b\x0c\x0e-\x1f\x7f]`) and clamp replies to `<= 135` UTF-8 bytes (or split multi-part replies on word boundaries at `120–135` bytes).
- **Sender prefix sanitization & mentions**:
  - Inbound companion text often begins with `@[BotName]` or `SenderName: `. Strip leading `@[...]` and `^[^:\[\]\r\n]{1,40}:\s*` before matching commands.
  - Format mentions as `@[SenderName]`. Support emojis anywhere in sender names; never infer a channel message's original sender from packet hop paths, and never fuzzy-match distinct names/pubkeys.

## 3. Monotonic Rate Limiters & `TRANSPORT_FLOOD` Pitfalls

- Initialize per-user `last_sent` timestamps to `None` (never `0.0`): freshly started containers or CI runners can have `time.monotonic() < cooldown` and silently drop the first message.
- When inspecting `RX_LOG_DATA` alongside `CHANNEL_MSG_RECV`, remember `ROUTE_TYPE_TRANSPORT_FLOOD` (`0x00`) carries 4 bytes of region transport scope codes before `path_len` — never treat those bytes as a sender public key prefix.

## 4. `meshcore-cli` (`meshcli`) & Repeater Admin

- **Client mode**: `meshcli -t 127.0.0.1 -p 5000`, `meshcli -s /dev/ttyUSB0`, or `meshcli -j` (JSON output, skips `~/.config/meshcore/init`) for shell scripting.
- **Remote repeater admin**: Log in with `send_login_sync(contact, pwd, timeout)`, run `send_cmd` / `req_status_sync` / `req_telemetry_sync` / `fetch_all_neighbours` / `send_trace`.
- **Direct serial repeater CLI**: `meshcli -r -s /dev/ttyUSB0` speaks raw `\r`-terminated UART text for local-only commands (`log`, `log erase`, `region upload/load/download/list`, `tempradio`, `clock sync`, `script <file>`).

## 5. References & Starter Bot

- Complete `MeshCore` API & `meshcli` flag reference: [meshcore-py-api.md](./references/meshcore-py-api.md)
- Runnable async starter bot (additive channel setup, 135B clamp, monotonic cooldown): [minimal_bot.py](./examples/minimal_bot.py)
