#!/usr/bin/env python3
"""Offline validator for MeshCore Ed25519 MQTT JWT headers, claims, and hex signature formatting.

Never commit live signed JWTs or private keys into source control.
"""

from __future__ import annotations

import argparse
import base64
import json
import re
import sys
import time
from typing import Any

_UPPER_64_HEX = re.compile(r"^[0-9A-F]{64}$")
_LOWER_128_HEX = re.compile(r"^[0-9a-f]{128}$")


def _b64url_decode(segment: str) -> bytes:
    pad = "=" * ((4 - len(segment) % 4) % 4)
    return base64.urlsafe_b64decode(segment + pad)


def validate_jwt_structure(
    token: str,
    *,
    username: str | None = None,
    expected_aud: str | None = None,
    max_age_seconds: int = 0,
    now: int | None = None,
) -> dict[str, Any]:
    """Validate MeshCore Ed25519 JWT structure, claims, signature format, and optional username."""
    errors: list[str] = []
    warnings: list[str] = []
    parts = token.strip().split(".")
    if len(parts) != 3:
        return {
            "valid": False,
            "errors": [f"Expected 3 dot-separated JWT segments, got {len(parts)}"],
            "warnings": [],
        }

    header_b64, payload_b64, sig_hex = parts

    try:
        header = json.loads(_b64url_decode(header_b64).decode("utf-8"))
    except Exception as exc:
        return {"valid": False, "errors": [f"Invalid header encoding/JSON: {exc}"], "warnings": []}

    try:
        payload = json.loads(_b64url_decode(payload_b64).decode("utf-8"))
    except Exception as exc:
        return {"valid": False, "errors": [f"Invalid payload encoding/JSON: {exc}"], "warnings": []}

    if not isinstance(header, dict):
        errors.append("JWT header must be a JSON object")
    else:
        if header.get("alg") != "Ed25519":
            errors.append(f"Header alg must be 'Ed25519', got {header.get('alg')!r}")
        if header.get("typ") != "JWT":
            errors.append(f"Header typ must be 'JWT', got {header.get('typ')!r}")

    if not isinstance(payload, dict):
        errors.append("JWT payload must be a JSON object")
        payload = {}

    pub_key = payload.get("publicKey")
    if not isinstance(pub_key, str) or not _UPPER_64_HEX.match(pub_key):
        errors.append("Payload publicKey must be 64 uppercase hexadecimal characters")

    if username is not None:
        if not isinstance(pub_key, str) or username != f"v1_{pub_key}":
            errors.append(f"MQTT username {username!r} does not match expected 'v1_{pub_key}'")

    cur_time = int(time.time()) if now is None else now
    iat = payload.get("iat")
    exp = payload.get("exp")

    if not isinstance(iat, int) or isinstance(iat, bool):
        errors.append("Payload 'iat' must be an integer Unix timestamp")
    elif iat > cur_time + 300:
        errors.append(f"Payload 'iat' ({iat}) is more than 300s in the future (now={cur_time})")

    if exp is not None:
        if not isinstance(exp, int) or isinstance(exp, bool):
            errors.append("Payload 'exp' must be an integer Unix timestamp when present")
        elif exp <= cur_time:
            errors.append(f"Token is expired (exp={exp} <= now={cur_time})")
        elif max_age_seconds > 0 and isinstance(iat, int):
            if (exp - iat) > max_age_seconds:
                errors.append(f"Token TTL ({exp - iat}s) exceeds max_age_seconds ({max_age_seconds}s)")
            if (cur_time - iat) > max_age_seconds:
                errors.append(f"Token age ({cur_time - iat}s) exceeds max_age_seconds ({max_age_seconds}s)")
    else:
        if max_age_seconds > 0:
            errors.append("Payload missing 'exp', which is required when max_age_seconds > 0")
        else:
            warnings.append("Payload omits 'exp' (valid on meshcore-mqtt-broker when AUTH_MAX_TOKEN_AGE_SECONDS=0; rejected by Waev/strict TTL brokers)")

    if expected_aud is not None and payload.get("aud") != expected_aud:
        errors.append(f"Payload aud {payload.get('aud')!r} != expected {expected_aud!r}")

    owner = payload.get("owner")
    if owner is not None and (not isinstance(owner, str) or not _UPPER_64_HEX.match(owner)):
        errors.append("Payload 'owner' must be 64 uppercase hexadecimal characters when present")

    if not _LOWER_128_HEX.match(sig_hex):
        errors.append(
            "Signature segment must be 128 lowercase hex characters (64-byte Ed25519 signature, not base64url)"
        )

    return {
        "valid": len(errors) == 0,
        "header": header,
        "payload": payload,
        "signature_bytes": len(sig_hex) // 2 if _LOWER_128_HEX.match(sig_hex) else None,
        "errors": errors,
        "warnings": warnings,
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Validate MeshCore Ed25519 MQTT JWT structure and claims")
    parser.add_argument("token", nargs="?", help="JWT string (reads stdin if omitted)")
    parser.add_argument("--username", help="Expected MQTT username (v1_<UPPER_PUBKEY>)")
    parser.add_argument("--aud", help="Expected audience claim")
    parser.add_argument("--max-age", type=int, default=0, help="Max token age/TTL in seconds")
    args = parser.parse_args(argv)

    token = args.token if args.token is not None else sys.stdin.read().strip()
    if not token:
        print(json.dumps({"valid": False, "errors": ["Empty token input"]}), file=sys.stderr)
        return 1

    result = validate_jwt_structure(
        token,
        username=args.username,
        expected_aud=args.aud,
        max_age_seconds=args.max_age,
    )
    print(json.dumps(result, indent=2))
    return 0 if result["valid"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
