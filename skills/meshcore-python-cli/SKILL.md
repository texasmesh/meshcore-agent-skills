---
name: meshcore-python-cli
description: >-
  Self-contained guide for building MeshCore Python bots, Virtual Companion clients, and
  CLI automation using meshcore (>=2.3.7) and meshcore-cli (meshcli). Use when connecting
  via Serial, TCP, or BLE, provisioning channels, parsing inbound messages, clamping radio
  text, rate-limiting replies, scheduling UTC-safe jobs, or running repeater admin commands.
---

# MeshCore Python SDK & CLI Development

Self-contained guide for `meshcore` (`>=2.2.0` / `2.3.7`) and `meshcore-cli` (`meshcli`).

## 1. Connections & Lifecycle

```python
from meshcore import MeshCore
from meshcore.events import EventType

mc = await MeshCore.create_tcp(host="127.0.0.1", port=5000, debug=False)     # Virtual Companion: 5050+
mc = await MeshCore.create_serial(port="/dev/ttyUSB0", baudrate=115200)
mc = await MeshCore.create_ble(address="AA:BB:CC:DD:EE:FF", pin=False)        # macOS: pass BleakClient(address) as client=
```

Initialize after connect and serialize `mc.commands.*` calls with an `asyncio.Lock`:

```python
mc.auto_update_contacts = True
mc.set_decrypt_channel_logs(True)
await mc.ensure_contacts()
await mc.start_auto_message_fetching()
```

### `EventType` Subscriptions
- **Messages / ACKs**: `CONTACT_MSG_RECV`, `CHANNEL_MSG_RECV`, `MESSAGES_WAITING`, `NO_MORE_MSGS`, `ACK`, `ERROR`
- **Contacts / Paths**: `ADVERTISEMENT`, `NEW_CONTACT`, `CONTACTS`, `NEXT_CONTACT`, `PATH_UPDATE`, `DISCOVER_RESPONSE`
- **RF / Telemetry**: `RX_LOG_DATA`, `RAW_DATA`, `TRACE_DATA`, `STATUS_RESPONSE`, `TELEMETRY_RESPONSE`, `BINARY_RESPONSE`
- **Remote Sessions**: `LOGIN_SUCCESS`, `LOGIN_FAILED`, `DISCONNECTED`

### Key `mc.commands.*` Methods
- **Node / Radio**: `send_device_query()`, `send_appstart()`, `get_time()`, `set_time(epoch)`, `reboot()`, `send_advert(flood=False)`, `get_self_telemetry()`, `get_custom_vars()`, `set_custom_var(k, v)`, `get_stats_core()`, `get_stats_radio()`, `get_stats_packets()`, `set_flood_scope(scope)`, `get_default_flood_scope()`, `get_path_hash_mode()`, `get_allowed_repeat_freq()`, `send_node_discover_req(types, prefix_only=...)`
- **Messaging / Channels**: `send_msg(c, msg)`, `send_msg_with_retry(c, msg, max_attempts=3, flood_after=2, max_flood_attempts=1, timeout=...)`, `send_chan_msg(slot, msg)`, `get_msg()`, `get_channel(slot)`, `set_channel(slot, name, key_bytes)`
- **Contacts / Paths**: `get_contacts()`, `get_contacts_async()`, `mc.get_contact_by_key_prefix(prefix)`, `mc.get_contact_by_name(name)`, `add_contact(c)`, `update_contact(c)`, `remove_contact(c)`, `share_contact(c)`, `export_contact(c=None)`, `import_contact(raw)`, `reset_path(c)`, `change_contact_path(c, path)`, `change_contact_flags(c, flags)`, `get_advert_path(c)`, `send_path_discovery_sync(c, timeout)`
- **Repeater Admin**: `send_login_sync(c, pwd, timeout)`, `send_logout(c)`, `send_cmd(c, cmd)`, `req_status_sync`, `fetch_all_neighbours`, `req_regions_sync`, `req_owner_sync`, `req_basic_sync`, `req_telemetry_sync`, `req_acl_sync`, `req_mma_sync`, `req_binary`, `send_trace(path=..., flags=...)`

## 2. Bot & Radio Invariants

- **Additive channel provisioning**: Slot `0` is `Public`. Scan all slots, reuse existing names (preserving leading `#` so `#test` ≠ `test`), and write missing `#hashtag` channels (`SHA256("#name")[:16]`) only into empty non-zero slots. Never overwrite slot `0` or fall back to `Public` when a channel is missing.
- **135-byte UTF-8 clamping**: Strip `[\x00-\x08\x0b\x0c\x0e-\x1f\x7f]` and clamp or word-split outbound replies to `<= 135` UTF-8 bytes.
- **Sender prefix sanitization & mentions**: Strip leading `@[Bot]` and `^[^:\[\]\r\n]{1,40}:\s*` before matching triggers. Format mentions as `@[SenderName]`, allow emojis anywhere in sender names, and never infer channel senders from hop paths or fuzzy-match distinct names/pubkeys.
- **Monotonic cooldowns**: Initialize per-user `last_sent` timestamps to `None` (never `0.0`) so freshly started containers (`time.monotonic() < cooldown`) do not drop the first send.
- **Timezone-aware scheduling**: Target Linux hosts often run in **UTC**; evaluate cron/daily jobs against configured local timezone (`zoneinfo`), never raw host local time.
- **Cross-platform shutdown**: Use `loop.add_signal_handler` on POSIX with `signal.signal` fallback on Windows (`ProactorEventLoop` raises `NotImplementedError`), and disconnect `mc` before canceling background tasks.

## 3. `meshcore-cli` (`meshcli`) Reference

- **Connection flags**: `-s <port>`, `-b <baud>` (default `115200`), `-t <host>`, `-p <port>` (default `5000`), `-a <addr>` / `-d <name>` (BLE), `-P` (OS pairing), `-f` / `-S` / `-l` (BLE first/selector/list), `-T <secs>` (scan timeout), `-r` (raw `\r`-terminated repeater serial CLI, requires `-s` for `log`, `region`, `tempradio`, `clock sync`, `script`).
- **Output flags**: `-j` (JSON mode, disables `~/.config/meshcore/init`), `-D` (debug), `-q` (quiet), `-C` (classic prompt), `-c off` (no ANSI color).

## 4. Runnable Starter Bot

See [minimal_bot.py](./examples/minimal_bot.py) for a complete async starter implementing TCP/serial connection, additive `#bots` channel setup, prefix cleaning, 135B clamping, monotonic cooldowns, and POSIX/Windows shutdown.
