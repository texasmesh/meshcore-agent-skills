# MeshCore Packet Byte Layouts & Crypto Specification

Detailed reference grounded in MeshCore firmware (`src/Packet.h`, `src/Packet.cpp`, `src/MeshCore.h`, `src/Utils.cpp`, `src/helpers/BaseChatMesh.cpp`, `src/helpers/TransportKeyStore.cpp`).

---

## 1. Wire Packet Structure

```text
Offset   Size     Field
0        1        header            0bVVPPPPRR (bits 7..6=ver, 5..2=payload_type, 1..0=route_type)
1        0 or 4   transport_codes   2 x uint16_le (only when route_type is 0x00 or 0x03)
1|5      1        path_len          bits 7..6 = (hash_size - 1), bits 5..0 = hop_count
2|6      0..64    path              hop_count * hash_size bytes
...      1..184   payload           payload bytes (type-specific)
```

### Route Types (`header & 0x03`)

| Value | Constant | Transport Codes | Meaning |
|---|---|---|---|
| `0x00` | `ROUTE_TYPE_TRANSPORT_FLOOD` | Yes (4B) | Scoped flood with transport codes |
| `0x01` | `ROUTE_TYPE_FLOOD` | No | Standard flood; repeaters append `self_id` hash |
| `0x02` | `ROUTE_TYPE_DIRECT` | No | Direct route; repeaters pop leading `self_id` hash |
| `0x03` | `ROUTE_TYPE_TRANSPORT_DIRECT` | Yes (4B) | Scoped direct route with transport codes |

### Payload Types (`(header >> 2) & 0x0F`)

| Value | Constant | Description |
|---|---|---|
| `0x00` | `PAYLOAD_TYPE_REQ` | Encrypted request (`dest_hash[1] \| src_hash[1] \| MAC[2] \| cipher`) |
| `0x01` | `PAYLOAD_TYPE_RESPONSE` | Encrypted response to `REQ` or `ANON_REQ` |
| `0x02` | `PAYLOAD_TYPE_TXT_MSG` | Encrypted direct text/CLI message |
| `0x03` | `PAYLOAD_TYPE_ACK` | 4-byte checksum acknowledgment |
| `0x04` | `PAYLOAD_TYPE_ADVERT` | Signed node identity advertisement + appdata |
| `0x05` | `PAYLOAD_TYPE_GRP_TXT` | Channel-encrypted group text (`ch_hash[1] \| MAC[2] \| cipher`) |
| `0x06` | `PAYLOAD_TYPE_GRP_DATA` | Channel-encrypted binary datagram (`<= 165` bytes plaintext) |
| `0x07` | `PAYLOAD_TYPE_ANON_REQ` | Anonymous encrypted request (`dest_hash[1] \| eph_pub[32] \| MAC[2] \| cipher`) |
| `0x08` | `PAYLOAD_TYPE_PATH` | Encrypted returned path + optional extra payload |
| `0x09` | `PAYLOAD_TYPE_TRACE` | Direct path trace collecting per-hop SNR (`int8 / 4.0` dB) |
| `0x0A` | `PAYLOAD_TYPE_MULTIPART` | Multipart packet wrapper |
| `0x0B` | `PAYLOAD_TYPE_CONTROL` | Zero-hop unencrypted control/discovery (`0x80` req, `0x90` resp) |
| `0x0F` | `PAYLOAD_TYPE_RAW_CUSTOM` | Raw custom payload (direct-only) |

---

## 2. Payload Layouts

### `PAYLOAD_TYPE_ADVERT` (`0x04`)

```text
[pub_key (32B)] [timestamp (4B LE)] [signature (64B Ed25519)] [appdata (0..32B)]
```

- **Signature input**: `pub_key (32B) || timestamp (4B LE) || appdata`.
- **`appdata[0]` flags byte**:
  - Bits `0..3` (role): `0x01` Chat/Companion, `0x02` Repeater, `0x03` Room Server, `0x04` Sensor.
  - `0x10`: `lat` (`int32_le * 1e6`) + `lon` (`int32_le * 1e6`) present (`8` bytes).
  - `0x20`: `feat1` (`2` bytes) present.
  - `0x40`: `feat2` (`2` bytes) present.
  - `0x80`: UTF-8 node `name` (remaining bytes up to `32B` total appdata).

### Direct Encrypted Payloads (`REQ`, `RESPONSE`, `TXT_MSG`, `PATH`)

```text
[dest_hash (1B)] [src_hash (1B)] [MAC (2B)] [AES-128-ECB ciphertext (N * 16B)]
```

- `dest_hash = dest_pubkey[0]`, `src_hash = src_pubkey[0]`.
- Decrypted plaintext begins with a 4-byte LE `timestamp` (plus type-specific header/flags/text).
- `ANON_REQ` (`0x07`) replaces `src_hash (1B)` with the sender's 32-byte ephemeral/identity public key.

### Group Channel Payloads (`GRP_TXT` `0x05`, `GRP_DATA` `0x06`)

```text
[channel_hash (1B)] [MAC (2B)] [AES-128-ECB ciphertext (N * 16B)]
```

- `GRP_TXT` plaintext: `[timestamp (4B LE)] [flags (1B, attempt/txt_type)] ["SenderName: message"]`.
- `GRP_DATA` plaintext: `[data_type (2B LE)] [data_len (1B)] [blob]`. Radio limit `MAX_GROUP_DATA_LENGTH = 165` bytes.

### `PAYLOAD_TYPE_ACK` (`0x03`)

- 4-byte checksum: `SHA256(timestamp(4B LE) || flags(1B) || text || sender_pub_key(32B))[:4]`.

---

## 3. Transport Scope Codes & Packet Hash

### Transport Scope Code (`TransportKeyStore`)

For hashtag region `#region`:
1. `key = SHA256("#region")[:16]`
2. `digest = HMAC-SHA256(key, bytes([payload_type]) + payload)`
3. `code = int.from_bytes(digest[:2], "little")`
4. Clamp reserved sentinels: `if code == 0: code = 1`, `elif code == 0xFFFF: code = 0xFFFE`.

### Packet Deduplication Hash

```text
hash_input = bytes([payload_type]) + (bytes([path_len]) if payload_type == 0x09 else b"") + payload
packet_hash = SHA256(hash_input)[:8].hex().upper()
```

Note: `meshcore-packet-capture` uses `uint16_le` `path_len` in `TRACE` hashing, whereas C++ `Packet::calculatePacketHash` hashes `uint16_t path_len` (2 bytes LE on little-endian MCUs) when `payload_type == PAYLOAD_TYPE_TRACE`.

---

## 4. Known Implementation Pitfalls

1. **Packed `path_len` divergence**: Always compute `hash_size = (path_len >> 6) + 1`, `hop_count = path_len & 0x3F`, and `path_byte_len = hop_count * hash_size`. Never treat `path_len & 0x3F` alone as the byte length when `hash_size > 1`, and reject mode `3` (`path_len >> 6 == 3`).
2. **Sender prefix vs `path`**: Channel packets do **not** carry the sender's identity in `path` (which only holds relaying repeaters). The sender name is inside the decrypted `GRP_TXT` payload (`"Name: text"`).
3. **Reserved pubkey prefixes**: Ed25519 keys starting with `0x00` or `0xFF` are rejected by MeshCore nodes.
4. **Channel `#` prefix**: Hashing `"#test"` vs `"test"` produces completely different 16-byte AES keys and channel hashes.
