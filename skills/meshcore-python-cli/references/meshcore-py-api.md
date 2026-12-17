# `meshcore` Python Library & `meshcore-cli` API Reference

Verified against `meshcore >= 2.3.7` and `meshcore-cli`.

---

## 1. `MeshCore` Factory Methods & Lifecycle

```python
await MeshCore.create_tcp(host=..., port=5000, debug=False, only_error=False)
await MeshCore.create_serial(port=..., baudrate=115200, debug=False, only_error=False)
await MeshCore.create_ble(address=..., device=None, client=None, debug=False, only_error=False, pin=False)
```

Useful attributes and lifecycle helpers:
- `mc.auto_update_contacts = True`
- `mc.set_decrypt_channel_logs(True)`
- `await mc.ensure_contacts()`
- `await mc.start_auto_message_fetching()`
- `mc.get_contact_by_key_prefix(prefix)` / `mc.get_contact_by_name(name)`
- `mc.pending_contacts`, `mc.pop_pending_contact(...)`, `mc.flush_pending_contacts()`

---

## 2. `EventType` Subscriptions

Subscribe with `mc.subscribe(EventType.<NAME>, callback)` (sync or async callback receiving `event` with `.payload` and `.attributes`):

- Messages & ACKs: `CONTACT_MSG_RECV`, `CHANNEL_MSG_RECV`, `MESSAGES_WAITING`, `NO_MORE_MSGS`, `ACK`, `ERROR`
- Contacts & Paths: `ADVERTISEMENT`, `NEW_CONTACT`, `CONTACTS`, `NEXT_CONTACT`, `PATH_UPDATE`, `DISCOVER_RESPONSE`
- RF Logs & Telemetry: `RX_LOG_DATA`, `RAW_DATA`, `TRACE_DATA`, `STATUS_RESPONSE`, `TELEMETRY_RESPONSE`, `BINARY_RESPONSE`
- Remote Sessions: `LOGIN_SUCCESS`, `LOGIN_FAILED`, `DISCONNECTED`

---

## 3. `mc.commands.*` Reference

### Node, Radio & Diagnostics
- `send_device_query()`, `send_appstart()`, `get_time()`, `set_time(epoch)`, `reboot()`, `send_advert(flood=False)`
- `get_self_telemetry()`, `get_custom_vars()`, `set_custom_var(k, v)`
- `get_stats_core()`, `get_stats_radio()`, `get_stats_packets()`
- `set_flood_scope(scope)`, `get_default_flood_scope()`, `get_path_hash_mode()`, `get_allowed_repeat_freq()`
- `send_node_discover_req(types, prefix_only=...)`

### Messaging & Channels
- `send_msg(contact, msg)`
- `send_msg_with_retry(contact, msg, max_attempts=3, flood_after=2, max_flood_attempts=1, timeout=...)`
- `send_chan_msg(slot, msg)`
- `get_msg()`
- `get_channel(slot)`
- `set_channel(slot, name, key_bytes)`

### Contacts & Paths
- `get_contacts()`, `get_contacts_async()`
- `add_contact(c)`, `update_contact(c)`, `remove_contact(c)`
- `share_contact(c)`, `export_contact(c=None)`, `import_contact(raw_bytes)`
- `reset_path(c)`, `change_contact_path(c, path)`, `change_contact_flags(c, flags)`
- `get_advert_path(c)`, `send_path_discovery_sync(c, timeout)`

### Repeater / Room Server Admin
- Client binary mode (`to <repeater>`):
  - `send_login_sync(contact, password, timeout)` / `send_logout(contact)`
  - `send_cmd(contact, cmd_str)`
  - `req_status_sync(contact)`, `fetch_all_neighbours(contact)`, `req_regions_sync(contact)`, `req_owner_sync(contact)`, `req_basic_sync(contact)`, `req_telemetry_sync(contact)`, `req_acl_sync(contact)`, `req_mma_sync(contact)`, `req_binary(contact, ...)`, `send_trace(path=..., flags=...)`

---

## 4. `meshcore-cli` (`meshcli`) Flags

| Flag | Purpose |
|---|---|
| `-s <port>` | Serial port (e.g., `/dev/ttyUSB0`, `COM3`) |
| `-b <baud>` | Serial baudrate (default `115200`) |
| `-t <host>` | TCP host (e.g., `127.0.0.1`) |
| `-p <port>` | TCP port (default `5000`; Virtual Companions often `5050+`) |
| `-a <addr>` / `-d <name>` | BLE MAC/UUID or device name filter |
| `-P` | Request OS BLE pairing (`pin=True`) |
| `-f` / `-S` / `-l` | First BLE match on retry / interactive selector / list BLE & serial devices |
| `-T <secs>` | BLE scan timeout (default `2`) |
| `-r` | Raw repeater serial text CLI mode (`\r`-terminated, requires `-s`) |
| `-j` | JSON output mode (disables `~/.config/meshcore/init`) |
| `-D` / `-q` | Debug logging / quiet (`ERROR` only) |
| `-C` / `-c off` | Classic prompt / disable ANSI color |
