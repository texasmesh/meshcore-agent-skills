# Companion Radio Binary Protocol Reference

Verified against MeshCore `v1.18.0` (`FIRMWARE_VER_CODE = 14`, `examples/companion_radio/MyMesh.cpp`).

---

## 1. Frame Wire Envelope

- **Serial / TCP (`5000`, Virtual Companion `5050+`)**:
  - Inbound (App → Firmware): `0x3C` (`'<'`) + `uint16_le(len)` + `payload[len]`
  - Outbound (Firmware → App): `0x3E` (`'>'`) + `uint16_le(len)` + `payload[len]`
  - Maximum frame payload: `MAX_FRAME_SIZE = 176` bytes.
- **BLE Nordic UART Service**:
  - Service UUID: `6E400001-B5A3-F393-E0A9-E50E24DCCA9E`
  - RX (App → FW): `6E400002-B5A3-F393-E0A9-E50E24DCCA9E`
  - TX (FW → App): `6E400003-B5A3-F393-E0A9-E50E24DCCA9E`

---

## 2. Commands (`CMD_*`)

| Code | Constant | Notes |
|---:|---|---|
| `1` | `CMD_APP_START` | Handshake (`[1, 0x03] + 6 reserved bytes + app_name`) -> `RESP_CODE_SELF_INFO` (`5`) |
| `2` | `CMD_SEND_TXT_MSG` | Direct text (`[2, txt_type, attempt, ts(4B LE), pub_prefix(6B), text]`) -> `RESP_CODE_SENT` (`6`) |
| `3` | `CMD_SEND_CHANNEL_TXT_MSG` | Channel text (`[3, txt_type, chan_idx, ts(4B LE), text]`) -> `RESP_CODE_OK` (`0`) |
| `4` | `CMD_GET_CONTACTS` | Starts contact dump (`CONTACTS_START`, `CONTACT*`, `END_OF_CONTACTS`) |
| `5` | `CMD_GET_DEVICE_TIME` | Returns `RESP_CODE_CURR_TIME` (`9`) |
| `6` | `CMD_SET_DEVICE_TIME` | `[6, epoch_u32_le]` -> `RESP_CODE_OK` (`0`) |
| `7` | `CMD_SEND_SELF_ADVERT` | `[7]` (zero-hop) or `[7, 1]` (flood) -> `RESP_CODE_OK` (`0`) |
| `8` | `CMD_SET_ADVERT_NAME` | Set node display name |
| `9` | `CMD_ADD_UPDATE_CONTACT` | Add or update contact record |
| `10` | `CMD_SYNC_NEXT_MESSAGE` | Pop queued inbound message -> `CONTACT_MSG_RECV*` / `CHANNEL_MSG_RECV*` / `NO_MORE_MESSAGES` (`10`) |
| `11` | `CMD_SET_RADIO_PARAMS` | Set freq, bw, sf, cr |
| `12` | `CMD_SET_RADIO_TX_POWER` | Set TX power (dBm) |
| `13` | `CMD_RESET_PATH` | Reset cached direct path for contact |
| `14` | `CMD_SET_ADVERT_LATLON` | Set node coordinates (`int32 * 1e6`) |
| `15` | `CMD_REMOVE_CONTACT` | Remove contact by pubkey |
| `16` | `CMD_SHARE_CONTACT` | Share contact advert |
| `17` | `CMD_EXPORT_CONTACT` | Export contact URI/blob (`RESP_CODE_EXPORT_CONTACT` `11`) |
| `18` | `CMD_IMPORT_CONTACT` | Import contact blob |
| `19` | `CMD_REBOOT` | Reboot node |
| `20` | `CMD_GET_BATT_AND_STORAGE` | Returns `RESP_CODE_BATT_AND_STORAGE` (`12`) |
| `21` | `CMD_SET_TUNING_PARAMS` | Set airtime/rxdelay tuning |
| `22` | `CMD_DEVICE_QUERY` | `[22, proto_ver]` -> `RESP_CODE_DEVICE_INFO` (`13`) |
| `23` | `CMD_EXPORT_PRIVATE_KEY` | Requires `ENABLE_PRIVATE_KEY_EXPORT=1`, else `RESP_CODE_DISABLED` (`15`) |
| `24` | `CMD_IMPORT_PRIVATE_KEY` | Import 64B Ed25519 private key |
| `25` | `CMD_SEND_RAW_DATA` | Send raw direct payload |
| `26` | `CMD_SEND_LOGIN` | Login to repeater/room server (`PUSH_CODE_LOGIN_SUCCESS`/`FAIL`) |
| `27` | `CMD_SEND_STATUS_REQ` | Request repeater/room status (`PUSH_CODE_STATUS_RESPONSE`) |
| `28` | `CMD_HAS_CONNECTION` | Check active connection state |
| `29` | `CMD_LOGOUT` | Logout from remote node |
| `30` | `CMD_GET_CONTACT_BY_KEY` | Lookup single contact |
| `31` | `CMD_GET_CHANNEL` | `[31, slot]` -> `RESP_CODE_CHANNEL_INFO` (`18`) |
| `32` | `CMD_SET_CHANNEL` | `[32, slot, name(32B zero-padded), secret(16B)]` -> `RESP_CODE_OK` (`0`) |
| `33` | `CMD_SIGN_START` | Begin on-device Ed25519 signature -> `RESP_CODE_SIGN_START` (`19`) |
| `34` | `CMD_SIGN_DATA` | Feed payload chunk to sign |
| `35` | `CMD_SIGN_FINISH` | Finalize signature -> `RESP_CODE_SIGNATURE` (`20`) |
| `36` | `CMD_SEND_TRACE_PATH` | Send direct trace (`PUSH_CODE_TRACE_DATA` `0x89`) |
| `37` | `CMD_SET_DEVICE_PIN` | Set BLE pairing PIN |
| `38` | `CMD_SET_OTHER_PARAMS` | Manual add contacts, telemetry mode, advert loc policy |
| `39` | `CMD_SEND_TELEMETRY_REQ` | Request CayenneLPP telemetry (`PUSH_CODE_TELEMETRY_RESPONSE` `0x8B`) |
| `40` | `CMD_GET_CUSTOM_VARS` | Returns `RESP_CODE_CUSTOM_VARS` (`21`) |
| `41` | `CMD_SET_CUSTOM_VAR` | Set custom key/value |
| `42` | `CMD_GET_ADVERT_PATH` | Returns `RESP_CODE_ADVERT_PATH` (`22`) |
| `43` | `CMD_GET_TUNING_PARAMS` | Returns `RESP_CODE_TUNING_PARAMS` (`23`) |
| `50` | `CMD_SEND_BINARY_REQ` | Send binary request (`PUSH_CODE_BINARY_RESPONSE` `0x8C`) |
| `51` | `CMD_FACTORY_RESET` | Wipe flash identity & prefs |
| `52` | `CMD_SEND_PATH_DISCOVERY_REQ` | Path discovery (`PUSH_CODE_PATH_DISCOVERY_RESPONSE` `0x8D`) |
| `54` | `CMD_SET_FLOOD_SCOPE_KEY` | Set active transport flood scope key |
| `55` | `CMD_SEND_CONTROL_DATA` | Send control/discovery packet (`PUSH_CODE_CONTROL_DATA` `0x8E`) |
| `56` | `CMD_GET_STATS` | Subtypes: `0` Core, `1` Radio, `2` Packets (`RESP_CODE_STATS` `24`) |
| `57` | `CMD_SEND_ANON_REQ` | Send anonymous request |
| `58` | `CMD_SET_AUTOADD_CONFIG` | Configure contact auto-add policy |
| `59` | `CMD_GET_AUTOADD_CONFIG` | Query contact auto-add policy (`25`) |
| `60` | `CMD_GET_ALLOWED_REPEAT_FREQ` | Query allowed client-repeat bands (`26`) |
| `61` | `CMD_SET_PATH_HASH_MODE` | Set path hash byte size (`0`=1B, `1`=2B, `2`=3B) |
| `62` | `CMD_SEND_CHANNEL_DATA` | Send `GRP_DATA` datagram (`<= 165` bytes) |
| `63` | `CMD_SET_DEFAULT_FLOOD_SCOPE` | Set default flood scope |
| `64` | `CMD_GET_DEFAULT_FLOOD_SCOPE` | Get default flood scope (`28`) |
| `65` | `CMD_SEND_RAW_PACKET` | Transmit raw packet bytes |
| `66` | `CMD_RUN_CLI_COMMAND` | Run local node CLI command (`RESP_CODE_CLI_REPLY` `29`, v14+) |

---

## 3. Responses (`RESP_CODE_*`) & Pushes (`PUSH_CODE_*`)

### Responses (`0..29`)

`0` `OK`, `1` `ERR` (`payload[1]` = error code), `2` `CONTACTS_START`, `3` `CONTACT`, `4` `END_OF_CONTACTS`, `5` `SELF_INFO`, `6` `SENT`, `7` `CONTACT_MSG_RECV`, `8` `CHANNEL_MSG_RECV`, `9` `CURR_TIME`, `10` `NO_MORE_MESSAGES`, `11` `EXPORT_CONTACT`, `12` `BATT_AND_STORAGE`, `13` `DEVICE_INFO`, `14` `PRIVATE_KEY`, `15` `DISABLED`, `16` `CONTACT_MSG_RECV_V3`, `17` `CHANNEL_MSG_RECV_V3`, `18` `CHANNEL_INFO`, `19` `SIGN_START`, `20` `SIGNATURE`, `21` `CUSTOM_VARS`, `22` `ADVERT_PATH`, `23` `TUNING_PARAMS`, `24` `STATS`, `25` `AUTOADD_CONFIG`, `26` `ALLOWED_REPEAT_FREQ`, `27` `CHANNEL_DATA_RECV`, `28` `DEFAULT_FLOOD_SCOPE`, `29` `CLI_REPLY`.

### Async Push Frames (`0x80..0x90`)

| Code | Constant | Trigger |
|---|---|---|
| `0x80` | `PUSH_CODE_ADVERT` | Known contact advert received |
| `0x81` | `PUSH_CODE_PATH_UPDATED` | Contact direct path updated |
| `0x82` | `PUSH_CODE_SEND_CONFIRMED` | ACK received for sent direct message |
| `0x83` | `PUSH_CODE_MSG_WAITING` | Unread message queued; drain with `CMD_SYNC_NEXT_MESSAGE` (`10`) |
| `0x84` | `PUSH_CODE_RAW_DATA` | Raw custom payload received |
| `0x85` | `PUSH_CODE_LOGIN_SUCCESS` | Remote repeater/room login accepted |
| `0x86` | `PUSH_CODE_LOGIN_FAIL` | Remote login failed |
| `0x87` | `PUSH_CODE_STATUS_RESPONSE` | Remote status response received |
| `0x88` | `PUSH_CODE_LOG_RX_DATA` | Sniffed RF packet (`[0x88, snr*4(i8), rssi(i8), raw_packet...]`) |
| `0x89` | `PUSH_CODE_TRACE_DATA` | Trace packet return |
| `0x8A` | `PUSH_CODE_NEW_ADVERT` | Unknown contact advert received |
| `0x8B` | `PUSH_CODE_TELEMETRY_RESPONSE` | CayenneLPP telemetry response |
| `0x8C` | `PUSH_CODE_BINARY_RESPONSE` | Binary request response |
| `0x8D` | `PUSH_CODE_PATH_DISCOVERY_RESPONSE` | Path discovery result |
| `0x8E` | `PUSH_CODE_CONTROL_DATA` | Zero-hop control/discovery frame |
| `0x8F` | `PUSH_CODE_CONTACT_DELETED` | Contact auto-evicted/deleted |
| `0x90` | `PUSH_CODE_CONTACTS_FULL` | Contact table capacity reached |

### Error Codes (`RESP_CODE_ERR` `1`, byte `payload[1]`)

`1` `UNSUPPORTED_CMD`, `2` `NOT_FOUND`, `3` `TABLE_FULL`, `4` `BAD_STATE`, `5` `FILE_IO_ERROR`, `6` `ILLEGAL_ARG`.
