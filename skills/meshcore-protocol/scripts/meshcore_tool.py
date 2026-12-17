#!/usr/bin/env python3
"""Stdlib CLI utility for MeshCore packets, #hashtag channels, scope codes, and UTF-8 message caps."""

from __future__ import annotations

import argparse
import base64
import hashlib
import hmac
import json
import re
import struct
import sys
from typing import Any

PUBLIC_CHANNEL_PSK = bytes.fromhex("8b3387e9c5cdea6ac9e5edbaa115cd72")
_DISALLOWED_CHARS = re.compile(r"[\x00-\x08\x0b\x0c\x0e-\x1f\x7f]")
_MULTIPLE_SPACES = re.compile(r"[ \t]+")

ROUTE_TYPES = {
    0x00: "TRANSPORT_FLOOD",
    0x01: "FLOOD",
    0x02: "DIRECT",
    0x03: "TRANSPORT_DIRECT",
}

PAYLOAD_TYPES = {
    0x00: "REQ",
    0x01: "RESPONSE",
    0x02: "TXT_MSG",
    0x03: "ACK",
    0x04: "ADVERT",
    0x05: "GRP_TXT",
    0x06: "GRP_DATA",
    0x07: "ANON_REQ",
    0x08: "PATH",
    0x09: "TRACE",
    0x0A: "MULTIPART",
    0x0B: "CONTROL",
    0x0F: "RAW_CUSTOM",
}

ADVERT_ROLES = {
    0x01: "CHAT",
    0x02: "REPEATER",
    0x03: "ROOM_SERVER",
    0x04: "SENSOR",
}


def compute_packet_hash(payload_type: int, path_len: int, payload: bytes) -> str:
    """Compute the 8-byte MeshCore deduplication hash (16 uppercase hex chars)."""
    hasher = hashlib.sha256()
    hasher.update(bytes([payload_type]))
    if payload_type == 0x09:  # PAYLOAD_TYPE_TRACE includes path_len as uint16_le
        hasher.update(struct.pack("<H", path_len))
    hasher.update(payload)
    return hasher.digest()[:8].hex().upper()


def decode_advert_payload(payload: bytes) -> dict[str, Any]:
    """Decode PAYLOAD_TYPE_ADVERT fields when payload is at least 100 bytes."""
    if len(payload) < 100:
        return {"error": f"ADVERT payload too short ({len(payload)} < 100 bytes)"}
    pub_key = payload[:32].hex().upper()
    timestamp = struct.unpack_from("<I", payload, 32)[0]
    signature = payload[36:100].hex().lower()
    appdata = payload[100:]
    info: dict[str, Any] = {
        "public_key": pub_key,
        "timestamp": timestamp,
        "signature": signature,
        "appdata_len": len(appdata),
    }
    if not appdata:
        return info

    flags = appdata[0]
    role_code = flags & 0x0F
    info["flags"] = f"0x{flags:02x}"
    info["role"] = ADVERT_ROLES.get(role_code, f"UNKNOWN(0x{role_code:02x})")
    offset = 1
    if (flags & 0x10) and offset + 8 <= len(appdata):
        lat_raw, lon_raw = struct.unpack_from("<ii", appdata, offset)
        info["latitude"] = round(lat_raw / 1_000_000.0, 6)
        info["longitude"] = round(lon_raw / 1_000_000.0, 6)
        offset += 8
    if (flags & 0x20) and offset + 2 <= len(appdata):
        info["feat1"] = appdata[offset : offset + 2].hex()
        offset += 2
    if (flags & 0x40) and offset + 2 <= len(appdata):
        info["feat2"] = appdata[offset : offset + 2].hex()
        offset += 2
    if (flags & 0x80) and offset < len(appdata):
        raw_name = appdata[offset:].split(b"\x00", 1)[0]
        info["name"] = raw_name.decode("utf-8", errors="replace")
    return info


def decode_packet(raw_hex: str) -> dict[str, Any]:
    """Decode a raw MeshCore wire packet from a hex string."""
    cleaned = "".join(raw_hex.split())
    try:
        data = bytes.fromhex(cleaned)
    except ValueError as exc:
        raise ValueError(f"Invalid hex input: {exc}") from exc

    if len(data) < 3:
        raise ValueError(f"Packet too short ({len(data)} bytes; minimum 3)")

    header = data[0]
    route_type = header & 0x03
    payload_type = (header >> 2) & 0x0F
    payload_ver = (header >> 6) & 0x03

    offset = 1
    transport_codes: list[int] | None = None
    if route_type in (0x00, 0x03):
        if len(data) < offset + 5:
            raise ValueError("Packet truncated before transport_codes and path_len")
        c0, c1 = struct.unpack_from("<HH", data, offset)
        transport_codes = [c0, c1]
        offset += 4

    path_len_byte = data[offset]
    offset += 1

    size_mode = (path_len_byte >> 6) & 0x03
    if size_mode == 3:
        raise ValueError(f"Invalid path_len mode 3 in byte 0x{path_len_byte:02x}")
    hash_size = size_mode + 1
    hop_count = path_len_byte & 0x3F
    path_byte_len = hop_count * hash_size
    if path_byte_len > 64:
        raise ValueError(f"Path byte length {path_byte_len} exceeds MAX_PATH_SIZE (64)")
    if len(data) < offset + path_byte_len + 1:
        raise ValueError("Packet truncated before end of path/payload")

    path_bytes = data[offset : offset + path_byte_len]
    offset += path_byte_len
    hops = [
        path_bytes[i : i + hash_size].hex().upper()
        for i in range(0, path_byte_len, hash_size)
    ]

    payload = data[offset:]
    if len(payload) > 184:
        raise ValueError(f"Payload length {len(payload)} exceeds MAX_PACKET_PAYLOAD (184)")

    result: dict[str, Any] = {
        "total_bytes": len(data),
        "header": f"0x{header:02x}",
        "route_type": ROUTE_TYPES.get(route_type, f"UNKNOWN({route_type})"),
        "route_type_code": route_type,
        "payload_type": PAYLOAD_TYPES.get(payload_type, f"UNKNOWN(0x{payload_type:02x})"),
        "payload_type_code": payload_type,
        "payload_version": payload_ver,
        "transport_codes": transport_codes,
        "path_len_byte": f"0x{path_len_byte:02x}",
        "path_hash_size": hash_size,
        "hop_count": hop_count,
        "path_byte_len": path_byte_len,
        "hops": hops,
        "payload_bytes": len(payload),
        "packet_hash": compute_packet_hash(payload_type, path_len_byte, payload),
    }

    if payload_type == 0x04:
        result["payload_detail"] = decode_advert_payload(payload)
    elif payload_type in (0x05, 0x06) and len(payload) >= 3:
        result["payload_detail"] = {
            "channel_hash": f"0x{payload[0]:02x}",
            "mac": payload[1:3].hex(),
            "ciphertext_bytes": len(payload) - 3,
        }
    elif payload_type in (0x00, 0x01, 0x02, 0x08) and len(payload) >= 4:
        result["payload_detail"] = {
            "dest_hash": f"0x{payload[0]:02x}",
            "src_hash": f"0x{payload[1]:02x}",
            "mac": payload[2:4].hex(),
            "ciphertext_bytes": len(payload) - 4,
        }
    elif payload_type == 0x03 and len(payload) >= 4:
        result["payload_detail"] = {"ack_checksum": payload[:4].hex()}

    return result


def derive_channel(name: str) -> dict[str, Any]:
    """Derive 16-byte secret and 1-byte channel hash for Public or #hashtag channel."""
    if name == "Public":
        secret = PUBLIC_CHANNEL_PSK
        kind = "public"
    elif name.startswith("#") and len(name) > 1:
        secret = hashlib.sha256(name.encode("utf-8")).digest()[:16]
        kind = "hashtag"
    else:
        raise ValueError("Channel must be 'Public' or a '#hashtag' name starting with '#'")

    ch_hash = hashlib.sha256(secret).digest()[0]
    return {
        "name": name,
        "kind": kind,
        "secret_hex": secret.hex(),
        "secret_base64": base64.b64encode(secret).decode("ascii"),
        "channel_hash": f"0x{ch_hash:02x}",
    }


def derive_scope_code(region: str, payload_type: int, payload_hex: str) -> dict[str, Any]:
    """Compute MeshCore TransportKeyStore 16-bit LE region scope code."""
    if not region.startswith("#") or len(region) < 2:
        raise ValueError("Region name must start with '#' (e.g. '#texas')")
    if not 0 <= payload_type <= 15:
        raise ValueError("payload_type must be between 0 and 15")
    payload = bytes.fromhex("".join(payload_hex.split()))
    key = hashlib.sha256(region.encode("utf-8")).digest()[:16]
    digest = hmac.new(key, bytes([payload_type]) + payload, hashlib.sha256).digest()
    code = int.from_bytes(digest[:2], "little")
    if code == 0:
        code = 1
    elif code == 0xFFFF:
        code = 0xFFFE
    return {
        "region": region,
        "key_hex": key.hex(),
        "payload_type": payload_type,
        "scope_code": code,
        "scope_code_hex": f"0x{code:04x}",
    }


def check_message_length(text: str, max_bytes: int = 135) -> dict[str, Any]:
    """Inspect UTF-8 byte length against MeshCore limits and split on word boundaries if needed."""
    if max_bytes < 16 or max_bytes > 160:
        raise ValueError("max_bytes must be between 16 and 160")
    cleaned = _MULTIPLE_SPACES.sub(" ", _DISALLOWED_CHARS.sub("", text)).strip()
    utf8_bytes = len(cleaned.encode("utf-8"))

    chunks: list[str] = []
    current: list[str] = []
    cur_len = 0
    for word in cleaned.split(" ") if cleaned else []:
        wlen = len(word.encode("utf-8"))
        sep = 1 if current else 0
        if cur_len + sep + wlen <= max_bytes:
            current.append(word)
            cur_len += sep + wlen
        else:
            if current:
                chunks.append(" ".join(current))
                current, cur_len = [], 0
            while len(word.encode("utf-8")) > max_bytes:
                part = word.encode("utf-8")[:max_bytes].decode("utf-8", errors="ignore")
                chunks.append(part)
                word = word[len(part) :]
            if word:
                current.append(word)
                cur_len = len(word.encode("utf-8"))
    if current:
        chunks.append(" ".join(current))

    return {
        "cleaned_text": cleaned,
        "utf8_bytes": utf8_bytes,
        "max_safe_channel_bytes": max_bytes,
        "max_text_len_bytes": 160,
        "fits_safe_cap": utf8_bytes <= max_bytes,
        "fits_firmware_cap": utf8_bytes <= 160,
        "chunk_count": len(chunks),
        "chunks": chunks,
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="MeshCore packet, channel, scope, and message-length CLI")
    sub = parser.add_subparsers(dest="command", required=True)

    p_dec = sub.add_parser("decode", help="Decode a raw MeshCore wire packet hex string")
    p_dec.add_argument("hex", help="Raw packet bytes as hex")

    p_ch = sub.add_parser("channel", help="Derive channel secret and 1-byte hash")
    p_ch.add_argument("name", help="Channel name ('Public' or '#hashtag')")

    p_sc = sub.add_parser("scope", help="Compute region transport scope code")
    p_sc.add_argument("region", help="Hashtag region name (e.g. '#texas')")
    p_sc.add_argument("payload_type", type=int, help="Numeric payload type (0..15)")
    p_sc.add_argument("payload_hex", help="Payload bytes as hex")

    p_len = sub.add_parser("check-len", help="Check UTF-8 byte length and split on word boundaries")
    p_len.add_argument("text", help="Outbound message text")
    p_len.add_argument("--max-bytes", type=int, default=135, help="Safe byte cap (default 135)")

    args = parser.parse_args(argv)
    try:
        if args.command == "decode":
            out = decode_packet(args.hex)
        elif args.command == "channel":
            out = derive_channel(args.name)
        elif args.command == "scope":
            out = derive_scope_code(args.region, args.payload_type, args.payload_hex)
        else:
            out = check_message_length(args.text, max_bytes=args.max_bytes)
    except ValueError as exc:
        print(json.dumps({"error": str(exc)}), file=sys.stderr)
        return 1

    print(json.dumps(out, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
