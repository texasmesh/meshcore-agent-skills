---
name: meshcore-protocol
description: >-
  Authoritative MeshCore wire packet format, cryptography, hashtag channel key derivation,
  transport scope codes, and Companion Radio binary protocol reference. Use when decoding
  raw MeshCore packets, implementing binary frame clients, debugging path or MAC parsing,
  computing channel secrets, or enforcing MeshCore radio payload limits.
---

# MeshCore Protocol & Wire Format

Single authoritative reference for MeshCore over-the-air packets, cryptographic primitives, and Companion Radio binary framing (aligned with MeshCore firmware `v1.18.0` / `FIRMWARE_VER_CODE = 14`).

## 1. Over-the-Air Packet Layout

```text
[header (1B)] [transport_codes (4B, optional)] [path_len (1B)] [path (0..64B)] [payload (1..184B)]
```

### Header (`uint8_t`, `0bVVPPPPRR`)
- **Route Type (`header & 0x03`)**:
  - `0x00` `ROUTE_TYPE_TRANSPORT_FLOOD` (flood + 4-byte LE `transport_codes[2]`)
  - `0x01` `ROUTE_TYPE_FLOOD` (flood; repeaters append `self_id` hash)
  - `0x02` `ROUTE_TYPE_DIRECT` (direct; repeaters pop leading `self_id` hash)
  - `0x03` `ROUTE_TYPE_TRANSPORT_DIRECT` (direct + 4-byte LE `transport_codes[2]`)
- **Payload Type (`(header >> 2) & 0x0F`)**:
  - `0x00` `REQ`, `0x01` `RESPONSE`, `0x02` `TXT_MSG`, `0x03` `ACK`, `0x04` `ADVERT`, `0x05` `GRP_TXT`, `0x06` `GRP_DATA`, `0x07` `ANON_REQ`, `0x08` `PATH`, `0x09` `TRACE`, `0x0A` `MULTIPART`, `0x0B` `CONTROL` (`0x80` req / `0x90` resp), `0x0F` `RAW_CUSTOM` (direct-only).
- **Payload Version (`(header >> 6) & 0x03`)**: `0x00` `PAYLOAD_VER_1` (1B hashes, 2B MAC). Firmware drops `> PAYLOAD_VER_1`.

### Transport Codes, Packed `path_len` & Dedup Hash
- **Transport Codes (4B, `uint16_le[2]`)**: Present **only** when `route_type` is `0x00` or `0x03`. `transport_codes[0]` = `HMAC-SHA256(SHA256("#region")[:16], bytes([payload_type]) + payload)[:2]` LE (clamping `0 -> 1`, `0xFFFF -> 0xFFFE`); `transport_codes[1]` is `0`. Never treat transport codes as contact public key prefixes.
- **Packed `path_len` (`uint8_t`)**:
  - `hash_size = (path_len >> 6) + 1` → `1`, `2`, or `3` bytes/hop (mode `3` is rejected as invalid by firmware).
  - `hop_count = path_len & 0x3F` (`0..63`), `path_byte_len = hop_count * hash_size <= 64` (`MAX_PATH_SIZE`).
- **Packet Hash (8B / 16 uppercase hex)**: `SHA256(bytes([payload_type]) + (uint16_le(path_len) if TRACE else b"") + payload)[:8]`.

## 2. Exact Size & Payload Limits

| Constant | Value | Meaning |
|---|---|---|
| `MAX_TRANS_UNIT` | `255` B | Maximum LoRa radio MTU |
| `MAX_PACKET_PAYLOAD` | `184` B | Maximum payload section size |
| `MAX_PATH_SIZE` | `64` B | Maximum path buffer bytes |
| `MAX_ADVERT_DATA_SIZE` | `32` B | Maximum advert appdata bytes |
| `MAX_FRAME_SIZE` | `176` B | Companion Serial/BLE/TCP binary frame cap |
| `MAX_TEXT_LEN` | `160` B | `BaseChatMesh` plaintext cap (`"Sender: " + text`) |
| Safe outbound text cap | `135` B | Recommended UTF-8 cap for channel messages |
| `MAX_GROUP_DATA_LENGTH` | `165` B | Radio limit for `PAYLOAD_TYPE_GRP_DATA` (`184 - 16 - 3`) |

## 3. Payload Layouts & Cryptography

- **Identity Keys**: Ed25519 (`PUB_KEY_SIZE = 32`, `PRV_KEY_SIZE = 64`, `SIGNATURE_SIZE = 64`). Leading pubkey bytes `0x00` and `0xFF` are rejected.
- **Direct Payloads (`REQ`, `RESPONSE`, `TXT_MSG`, `PATH`)**: `[dest_hash(1B)][src_hash(1B)][MAC(2B)][AES-128-ECB ciphertext]`. (`ANON_REQ` uses `[dest_hash(1B)][sender_pub(32B)][MAC(2B)][cipher]`.)
  - ECDH X25519 shared secret (`32B`): encrypt plaintext (zero-padded to 16B blocks) with **first 16B** via AES-128-ECB; prepend 2-byte `HMAC-SHA256(full_32B_secret, ciphertext)[:2]`.
- **`ADVERT` (`0x04`)**: `[pub_key(32B)][timestamp(4B LE)][Ed25519 sig(64B) over pub||ts||appdata][appdata(0..32B)]`.
  - `appdata[0]` flags: role `0x01` Chat, `0x02` Repeater, `0x03` Room, `0x04` Sensor; `0x10` lat/lon (`int32_le * 1e6`, 8B); `0x20` feat1 (2B); `0x40` feat2 (2B); `0x80` UTF-8 name.
- **`GRP_TXT` (`0x05`) / `GRP_DATA` (`0x06`)**: `[channel_hash(1B)][MAC(2B)][AES-128-ECB ciphertext]`.
  - `GRP_TXT` plaintext: `[timestamp(4B LE)][flags(1B)]["Sender: text"]`.
  - `GRP_DATA` plaintext: `[data_type(2B LE)][data_len(1B)][blob]`.
  - **Public PSK**: base64 `izOH6cXN6mrJ5e26oRXNcg==` (`8b3387e9c5cdea6ac9e5edbaa115cd72`).
  - **Hashtag `#name`**: `secret = SHA256("#name")[:16]` (preserve `#`). Channel hash = `SHA256(secret)[0]`.
- **`ACK` (`0x03`)**: 4-byte checksum `SHA256(timestamp(4B LE) || flags(1B) || text || sender_pub(32B))[:4]`.

## 4. Companion Radio Framing

- **USB Serial & Wi-Fi/Ethernet TCP (`5000`, Virtual Companion `5050+`)**:
  - Host → Radio: `0x3C` (`'<'`) + `uint16_le(len)` + payload; Radio → Host: `0x3E` (`'>'`) + `uint16_le(len)` + payload.
  - All multi-byte ints are **little-endian** (except CayenneLPP telemetry).
- **BLE Nordic UART Service**: `6E400001-B5A3-F393-E0A9-E50E24DCCA9E` (`RX ...0002`, `TX ...0003`).
- **Reply Distinction**: `CMD_SEND_TXT_MSG` (`2`) → `RESP_CODE_SENT` (`6`), whereas `CMD_SEND_CHANNEL_TXT_MSG` (`3`), `CMD_SET_DEVICE_TIME` (`6`), and `CMD_SEND_SELF_ADVERT` (`7`) → `RESP_CODE_OK` (`0`).

## 5. Command Tables & CLI Utility

- Full `CMD_*`, `RESP_CODE_*`, `PUSH_CODE_*`, and `ERR_CODE_*` tables: [companion-binary-protocol.md](./references/companion-binary-protocol.md)
- All-in-one stdlib CLI ([meshcore_tool.py](./scripts/meshcore_tool.py)):

```bash
python scripts/meshcore_tool.py decode <raw_packet_hex>
python scripts/meshcore_tool.py channel "#bots"
python scripts/meshcore_tool.py scope "#texas" 5 <payload_hex>
python scripts/meshcore_tool.py check-len "Your outbound message"
```
