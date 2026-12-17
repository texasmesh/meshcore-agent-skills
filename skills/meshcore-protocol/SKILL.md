---
name: meshcore-protocol
description: >-
  Authoritative MeshCore wire packet format, cryptography, hashtag channel key derivation,
  transport scope codes, and Companion Radio binary protocol reference. Use when decoding
  raw MeshCore packets, implementing binary frame clients, debugging path or MAC parsing,
  computing channel secrets, or enforcing MeshCore radio payload limits.
---

# MeshCore Protocol & Wire Format

Reference for MeshCore over-the-air packets, cryptographic primitives, and the Companion Radio binary frame protocol (aligned with MeshCore firmware `v1.18.0` / `FIRMWARE_VER_CODE = 14`).

## 1. Over-the-Air Packet Layout

```text
[header (1B)] [transport_codes (4B, optional)] [path_len (1B)] [path (0..64B)] [payload (1..184B)]
```

- **Header (`uint8_t`, `0bVVPPPPRR`)**:
  - **Route Type (`header & 0x03`)**:
    - `0x00` `ROUTE_TYPE_TRANSPORT_FLOOD` (flood + 4-byte LE `transport_codes[2]`)
    - `0x01` `ROUTE_TYPE_FLOOD`
    - `0x02` `ROUTE_TYPE_DIRECT`
    - `0x03` `ROUTE_TYPE_TRANSPORT_DIRECT` (direct + 4-byte LE `transport_codes[2]`)
  - **Payload Type (`(header >> 2) & 0x0F`)**:
    - `0x00` `REQ`, `0x01` `RESPONSE`, `0x02` `TXT_MSG`, `0x03` `ACK`, `0x04` `ADVERT`,
      `0x05` `GRP_TXT`, `0x06` `GRP_DATA`, `0x07` `ANON_REQ`, `0x08` `PATH`,
      `0x09` `TRACE`, `0x0A` `MULTIPART`, `0x0B` `CONTROL`, `0x0F` `RAW_CUSTOM`
  - **Payload Version (`(header >> 6) & 0x03`)**:
    - `0x00` `PAYLOAD_VER_1` (1-byte src/dest hashes, 2-byte MAC). Firmware drops `> PAYLOAD_VER_1`.
- **Transport Codes (4 bytes, LE `uint16_t[2]`)**: Present **only** when `route_type` is `0x00` or `0x03`. These are region/scope routing codes — **never** a contact public key prefix.
- **Packed `path_len` (`uint8_t`)**:
  - `hash_size = (path_len >> 6) + 1` → `1`, `2`, or `3` bytes per hop (mode `3` / `0b11` = 4 bytes is rejected as invalid by firmware `Packet::isValidPathLen`).
  - `hop_count = path_len & 0x3F` (`0..63`).
  - `path_byte_len = hop_count * hash_size <= 64` (`MAX_PATH_SIZE`).
- **Packet Deduplication Hash**:
  - `SHA256(payload_type(1B) || [path_len(1B) if PAYLOAD_TYPE_TRACE] || payload)[:8]` (displayed as 16 uppercase hex chars).

## 2. Exact Size & Payload Limits

| Constant | Value | Meaning |
|---|---|---|
| `MAX_TRANS_UNIT` | `255` B | Maximum LoRa radio packet MTU |
| `MAX_PACKET_PAYLOAD` | `184` B | Maximum payload section size |
| `MAX_PATH_SIZE` | `64` B | Maximum path buffer bytes |
| `MAX_ADVERT_DATA_SIZE` | `32` B | Maximum advert appdata bytes |
| `MAX_FRAME_SIZE` | `176` B | Companion Serial/BLE/TCP binary frame cap |
| `MAX_TEXT_LEN` | `160` B | `BaseChatMesh` plaintext cap (`"sender: " + text`) |
| Safe outbound text cap | `135` B | Recommended UTF-8 cap for channel messages to leave room for sender prefix |
| `MAX_GROUP_DATA_LENGTH` | `165` B | Radio limit for `PAYLOAD_TYPE_GRP_DATA` (`184 - 16 - 3`) |

## 3. Cryptography & Channel Key Derivation

- **Identity Keys**: Ed25519 (`PUB_KEY_SIZE = 32`, `PRV_KEY_SIZE = 64`, `SIGNATURE_SIZE = 64`). Leading public key bytes `0x00` and `0xFF` are reserved/invalid.
- **Direct Encryption (`Utils::encryptThenMAC`)**:
  1. X25519 ECDH shared secret (`32` bytes) derived from Ed25519 keys.
  2. **AES-128-ECB** with the **first 16 bytes** of the secret; final block is zero-padded to 16 bytes.
  3. **2-byte MAC**: `HMAC-SHA256` keyed with the **full 32-byte** secret over ciphertext, truncated to 2 bytes and prepended (`[MAC (2B)][ciphertext]`).
- **Public Channel PSK**: Base64 `izOH6cXN6mrJ5e26oRXNcg==` (`8b3387e9c5cdea6ac9e5edbaa115cd72`).
- **Hashtag Channel (`#name`)**: `secret = SHA256("#name")[:16]`. Preserve `#` (`#test` ≠ `test`).
- **Channel Hash (`1` byte)**: `SHA256(secret)[0]` (over 16B if bytes `16..31` are zero, else 32B).

## 4. Companion Radio Framing & Transports

- **USB Serial & Wi-Fi/Ethernet TCP (port `5000` / Virtual Companion `5050+`)**:
  - Host → Radio: `0x3C` (`'<'`) + `uint16_le length` + payload
  - Radio → Host: `0x3E` (`'>'`) + `uint16_le length` + payload
  - Multi-byte integers are **little-endian** (except CayenneLPP sensor values, which are big-endian).
- **BLE Nordic UART Service**: `6E400001-B5A3-F393-E0A9-E50E24DCCA9E` (RX `...0002`, TX `...0003`), one binary protocol frame per GATT write/notification.
- **Key Reply Distinction**: `CMD_SEND_TXT_MSG` (`2`) returns `RESP_CODE_SENT` (`6`), whereas `CMD_SEND_CHANNEL_TXT_MSG` (`3`), `CMD_SET_DEVICE_TIME` (`6`), and `CMD_SEND_SELF_ADVERT` (`7`) return `RESP_CODE_OK` (`0`).

## 5. References & CLI Tool

- Packet byte layouts, crypto formulas, and transport scope codes: [packet-and-crypto-spec.md](./references/packet-and-crypto-spec.md)
- Companion `CMD_*`, `RESP_CODE_*`, `PUSH_CODE_*`, and `ERR_CODE_*` tables: [companion-binary-protocol.md](./references/companion-binary-protocol.md)
- Stdlib packet/channel/scope decoder CLI: [decode_packet.py](./scripts/decode_packet.py)

```bash
python scripts/decode_packet.py decode <raw_packet_hex>
python scripts/decode_packet.py channel "#bots"
python scripts/decode_packet.py scope "#texas" 5 <payload_hex>
```
