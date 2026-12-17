#!/usr/bin/env python3
"""Zero-dependency MeshCore starter MCP server over newline-delimited JSON-RPC 2.0 stdio."""

from __future__ import annotations

import importlib.util
import json
import re
import sys
from pathlib import Path
from typing import Any

PROTOCOL_VERSION = "2024-11-05"
SERVER_INFO = {"name": "meshcore-tools", "version": "0.1.0"}

_DISALLOWED_CHARS = re.compile(r"[\x00-\x08\x0b\x0c\x0e-\x1f\x7f]")
_MULTIPLE_SPACES = re.compile(r"[ \t]+")


def _load_decoder_module():
    decoder_path = (
        Path(__file__).resolve().parents[2]
        / "skills"
        / "meshcore-protocol"
        / "scripts"
        / "decode_packet.py"
    )
    spec = importlib.util.spec_from_file_location("meshcore_decode_packet", decoder_path)
    if spec is None or spec.loader is None:
        raise RuntimeError(f"Unable to load decoder module from {decoder_path}")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


_DECODER = _load_decoder_module()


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


TOOLS: list[dict[str, Any]] = [
    {
        "name": "meshcore_decode_packet",
        "description": "Decode a raw MeshCore wire packet hex string (header, transport codes, packed path_len, hops, packet hash, and payload summary).",
        "inputSchema": {
            "type": "object",
            "properties": {
                "raw_hex": {
                    "type": "string",
                    "description": "Raw MeshCore packet bytes encoded as hexadecimal.",
                }
            },
            "required": ["raw_hex"],
        },
    },
    {
        "name": "meshcore_derive_hash_channel",
        "description": "Derive the 16-byte secret (hex + base64) and 1-byte channel hash for 'Public' or a '#hashtag' MeshCore channel.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "name": {
                    "type": "string",
                    "description": "Channel name ('Public' or '#hashtag' starting with '#').",
                }
            },
            "required": ["name"],
        },
    },
    {
        "name": "meshcore_check_message_length",
        "description": "Check UTF-8 byte length against MeshCore's 135-byte safe channel cap and 160-byte MAX_TEXT_LEN, returning word-boundary chunks if over limit.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "text": {"type": "string", "description": "Outbound message text."},
                "max_bytes": {
                    "type": "integer",
                    "description": "Chunk/clamp byte limit (default 135, range 16..160).",
                    "default": 135,
                },
            },
            "required": ["text"],
        },
    },
]


def _handle_tool_call(name: str, arguments: dict[str, Any]) -> dict[str, Any]:
    if name == "meshcore_decode_packet":
        result = _DECODER.decode_packet(str(arguments["raw_hex"]))
    elif name == "meshcore_derive_hash_channel":
        result = _DECODER.derive_channel(str(arguments["name"]))
    elif name == "meshcore_check_message_length":
        max_b = int(arguments.get("max_bytes", 135))
        result = check_message_length(str(arguments["text"]), max_bytes=max_b)
    else:
        raise KeyError(f"Unknown tool: {name}")

    return {
        "content": [{"type": "text", "text": json.dumps(result, indent=2)}],
        "isError": False,
    }


def _make_error(req_id: Any, code: int, message: str) -> dict[str, Any]:
    return {"jsonrpc": "2.0", "id": req_id, "error": {"code": code, "message": message}}


def handle_message(msg: dict[str, Any]) -> dict[str, Any] | None:
    """Process one parsed JSON-RPC 2.0 request and return a response dict or None."""
    method = msg.get("method")
    req_id = msg.get("id")
    params = msg.get("params") or {}

    if method == "notifications/initialized" or req_id is None:
        return None
    if method == "initialize":
        return {
            "jsonrpc": "2.0",
            "id": req_id,
            "result": {
                "protocolVersion": PROTOCOL_VERSION,
                "capabilities": {"tools": {}},
                "serverInfo": SERVER_INFO,
            },
        }
    if method == "ping":
        return {"jsonrpc": "2.0", "id": req_id, "result": {}}
    if method == "tools/list":
        return {"jsonrpc": "2.0", "id": req_id, "result": {"tools": TOOLS}}
    if method == "tools/call":
        tool_name = params.get("name", "")
        arguments = params.get("arguments") or {}
        try:
            res = _handle_tool_call(tool_name, arguments)
        except KeyError as exc:
            return _make_error(req_id, -32601, str(exc))
        except Exception as exc:
            res = {"content": [{"type": "text", "text": json.dumps({"error": str(exc)})}], "isError": True}
        return {"jsonrpc": "2.0", "id": req_id, "result": res}

    return _make_error(req_id, -32601, f"Method not found: {method}")


def main() -> int:
    for raw_line in sys.stdin:
        line = raw_line.strip()
        if not line:
            continue
        try:
            msg = json.loads(line)
        except json.JSONDecodeError as exc:
            resp = _make_error(None, -32700, f"Parse error: {exc}")
            sys.stdout.write(json.dumps(resp) + "\n")
            sys.stdout.flush()
            continue

        resp = handle_message(msg)
        if resp is not None:
            sys.stdout.write(json.dumps(resp) + "\n")
            sys.stdout.flush()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
