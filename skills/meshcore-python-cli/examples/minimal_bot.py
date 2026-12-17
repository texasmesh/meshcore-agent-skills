#!/usr/bin/env python3
"""Minimal MeshCore async bot demonstrating core radio and channel invariants.

Features:
- Connects via TCP (default 127.0.0.1:5000) or USB Serial.
- Provisions a #hashtag channel additively without overwriting slot 0 (Public).
- Strips companion/bridge sender prefixes before command matching.
- Clamps outbound messages to <= 135 UTF-8 bytes.
- Uses a monotonic-clock per-sender rate limiter initialized to None (never 0.0).
- Supports clean POSIX and Windows signal-driven shutdown.
"""

from __future__ import annotations

import argparse
import asyncio
import hashlib
import re
import signal
import sys
import time

MAX_RADIO_BYTES = 135
_DISALLOWED_CHARS = re.compile(r"[\x00-\x08\x0b\x0c\x0e-\x1f\x7f]")
_MULTIPLE_SPACES = re.compile(r"[ \t]+")


def clamp_lora_message(text: str, max_bytes: int = MAX_RADIO_BYTES) -> str:
    """Clean control characters and clamp text to at most max_bytes UTF-8 bytes."""
    cleaned = _MULTIPLE_SPACES.sub(" ", _DISALLOWED_CHARS.sub("", text)).strip()
    encoded = cleaned.encode("utf-8")
    if len(encoded) <= max_bytes:
        return cleaned
    trimmed = encoded[: max_bytes - 3]
    while trimmed:
        try:
            return trimmed.decode("utf-8") + "..."
        except UnicodeDecodeError:
            trimmed = trimmed[:-1]
    return "..."


def sanitize_mesh_text(raw_text: str) -> str:
    """Remove leading @[Bot] mentions and 'Sender: ' bridge prefixes."""
    clean = re.sub(r"^@\[[^\]]+\]\s*", "", raw_text or "").strip()
    clean = re.sub(r"^[^:\[\]\r\n]{1,40}:\s*", "", clean).strip()
    return re.sub(r"^@\[[^\]]+\]\s*", "", clean).strip()


def derive_hashtag_secret(channel_name: str) -> bytes:
    """Compute the 16-byte SHA-256 secret for a #hashtag channel."""
    if not channel_name.startswith("#") or len(channel_name) < 2:
        raise ValueError(f"Expected #hashtag channel name, got: {channel_name!r}")
    return hashlib.sha256(channel_name.encode("utf-8")).digest()[:16]


class CooldownTracker:
    """Per-sender monotonic cooldown initialized with None (safe at low uptime)."""

    def __init__(self, cooldown_seconds: float = 30.0) -> None:
        self.cooldown_seconds = cooldown_seconds
        self._last_sent: dict[str, float | None] = {}

    def allow(self, key: str) -> bool:
        now = time.monotonic()
        prev = self._last_sent.get(key)
        if prev is not None and (now - prev) < self.cooldown_seconds:
            return False
        self._last_sent[key] = now
        return True


async def provision_channels(mc, desired: list[str], max_slots: int = 8) -> dict[str, int]:
    """Provision #hashtag channels additively while preserving slot 0 and existing slots."""
    mapped: dict[str, int] = {}
    empty_slots: list[int] = []

    for slot in range(max_slots):
        info = await mc.commands.get_channel(slot)
        payload = getattr(info, "payload", {}) or {}
        name = str(payload.get("channel_name", "")).strip()
        secret = payload.get("channel_secret")
        if not name or secret == b"\x00" * 16:
            if slot > 0:
                empty_slots.append(slot)
            continue
        for target in desired:
            if name.lower() == target.lower():
                mapped[target] = slot

    for target in desired:
        if target not in mapped and empty_slots:
            slot = empty_slots.pop(0)
            await mc.commands.set_channel(slot, target, derive_hashtag_secret(target))
            mapped[target] = slot
    return mapped


async def run_bot(args: argparse.Namespace) -> None:
    from meshcore import MeshCore
    from meshcore.events import EventType

    if args.serial:
        mc = await MeshCore.create_serial(port=args.serial, baudrate=args.baud)
    else:
        mc = await MeshCore.create_tcp(host=args.host, port=args.port)

    cmd_lock = asyncio.Lock()
    cooldown = CooldownTracker(cooldown_seconds=args.cooldown)
    stop_event = asyncio.Event()

    loop = asyncio.get_running_loop()
    for sig in (signal.SIGINT, signal.SIGTERM):
        try:
            loop.add_signal_handler(sig, stop_event.set)
        except NotImplementedError:
            signal.signal(sig, lambda *_: loop.call_soon_threadsafe(stop_event.set))

    async with cmd_lock:
        mc.auto_update_contacts = True
        mc.set_decrypt_channel_logs(True)
        await mc.ensure_contacts()
        await mc.start_auto_message_fetching()
        channels = await provision_channels(mc, [args.channel])

    target_slot = channels.get(args.channel)
    if target_slot is None:
        raise RuntimeError(f"No free channel slot available for {args.channel}")

    async def on_channel_message(event) -> None:
        payload = getattr(event, "payload", {}) or {}
        if payload.get("channel_idx") != target_slot:
            return
        text = sanitize_mesh_text(str(payload.get("text", "")))
        if text.casefold() != "!ping":
            return
        sender = str(payload.get("sender_name") or payload.get("pubkey_prefix") or "anon")
        if not cooldown.allow(f"chan:{sender}"):
            return
        reply = clamp_lora_message(f"@[{sender}] pong")
        async with cmd_lock:
            await mc.commands.send_chan_msg(target_slot, reply)

    mc.subscribe(EventType.CHANNEL_MSG_RECV, on_channel_message)
    await stop_event.wait()
    await mc.disconnect()


def main() -> int:
    parser = argparse.ArgumentParser(description="Minimal MeshCore starter bot")
    parser.add_argument("--host", default="127.0.0.1", help="Companion TCP host")
    parser.add_argument("--port", type=int, default=5000, help="Companion TCP port")
    parser.add_argument("--serial", default=None, help="Serial device path instead of TCP")
    parser.add_argument("--baud", type=int, default=115200, help="Serial baudrate")
    parser.add_argument("--channel", default="#bots", help="Monitored #hashtag channel")
    parser.add_argument("--cooldown", type=float, default=30.0, help="Per-sender cooldown (s)")
    args = parser.parse_args()

    try:
        asyncio.run(run_bot(args))
    except KeyboardInterrupt:
        pass
    return 0


if __name__ == "__main__":
    sys.exit(main())
