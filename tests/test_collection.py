#!/usr/bin/env python3
"""Unit tests for meshcore-agent-skills validator, tools, installer, and standalone MCP server."""

from __future__ import annotations

import base64
import hashlib
import hmac
import importlib.util
import json
import shutil
import struct
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[1]


def _load_module(name: str, rel_path: str):
    path = REPO_ROOT / rel_path
    spec = importlib.util.spec_from_file_location(name, path)
    if spec is None or spec.loader is None:
        raise RuntimeError(f"Failed to load {path}")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


validate_mod = _load_module("validate", "scripts/validate.py")
tool_mod = _load_module("meshcore_tool", "skills/meshcore-protocol/scripts/meshcore_tool.py")
jwt_mod = _load_module("verify_jwt", "skills/meshcore-mqtt/scripts/verify_jwt.py")
install_mod = _load_module("install_collection", "scripts/install.py")


def _b64url(data: bytes) -> str:
    return base64.urlsafe_b64encode(data).rstrip(b"=").decode("ascii")


class CollectionValidationTests(unittest.TestCase):
    def test_validate_repo_clean(self) -> None:
        errors = validate_mod.validate_repo(REPO_ROOT)
        self.assertEqual(errors, [])


class MeshCoreToolTests(unittest.TestCase):
    def test_flood_grp_txt_1b_hops(self) -> None:
        header = (0x05 << 2) | 0x01  # GRP_TXT + FLOOD
        raw = bytes([header, 0x02, 0xAA, 0xBB, 0x42, 0x11, 0x22]) + b"\x00" * 16

        res = tool_mod.decode_packet(raw.hex())
        self.assertEqual(res["route_type"], "FLOOD")
        self.assertEqual(res["payload_type"], "GRP_TXT")
        self.assertEqual(res["path_hash_size"], 1)
        self.assertEqual(res["hop_count"], 2)
        self.assertEqual(res["hops"], ["AA", "BB"])
        self.assertIsNone(res["transport_codes"])
        self.assertEqual(res["payload_detail"]["channel_hash"], "0x42")
        self.assertEqual(res["payload_detail"]["mac"], "1122")
        self.assertEqual(len(res["packet_hash"]), 16)

    def test_transport_flood_packed_2b_hops(self) -> None:
        header = (0x05 << 2) | 0x00  # GRP_TXT + TRANSPORT_FLOOD
        transport_codes = struct.pack("<HH", 0x1234, 0x0000)
        path_len = (1 << 6) | 2  # hash_size=2, hop_count=2 (4 bytes)
        raw = bytes([header]) + transport_codes + bytes([path_len]) + bytes.fromhex("11223344") + bytes([0x7F, 0xDE, 0xAD]) + b"\x55" * 16

        res = tool_mod.decode_packet(raw.hex())
        self.assertEqual(res["route_type"], "TRANSPORT_FLOOD")
        self.assertEqual(res["transport_codes"], [0x1234, 0])
        self.assertEqual(res["path_hash_size"], 2)
        self.assertEqual(res["hop_count"], 2)
        self.assertEqual(res["path_byte_len"], 4)
        self.assertEqual(res["hops"], ["1122", "3344"])

    def test_invalid_mode3_path_len_rejected(self) -> None:
        header = (0x05 << 2) | 0x01
        raw = bytes([header, 0xC1, 0xAA, 0xBB, 0xCC, 0xDD, 0x01])
        with self.assertRaises(ValueError):
            tool_mod.decode_packet(raw.hex())

    def test_advert_payload_decoded(self) -> None:
        header = (0x04 << 2) | 0x01  # ADVERT + FLOOD
        pubkey = bytes(range(1, 33))
        ts = struct.pack("<I", 1767225600)
        sig = b"\xAB" * 64
        appdata = bytes([0x91]) + struct.pack("<ii", 32_776700, -96_797000) + b"RelayNode"
        raw = bytes([header, 0x00]) + pubkey + ts + sig + appdata

        res = tool_mod.decode_packet(raw.hex())
        detail = res["payload_detail"]
        self.assertEqual(detail["role"], "CHAT")
        self.assertEqual(detail["name"], "RelayNode")
        self.assertAlmostEqual(detail["latitude"], 32.7767, places=4)
        self.assertAlmostEqual(detail["longitude"], -96.7970, places=4)

    def test_channel_derivation_and_scope(self) -> None:
        pub = tool_mod.derive_channel("Public")
        self.assertEqual(pub["secret_hex"], "8b3387e9c5cdea6ac9e5edbaa115cd72")
        self.assertEqual(pub["secret_base64"], "izOH6cXN6mrJ5e26oRXNcg==")

        tag = tool_mod.derive_channel("#test")
        expected = hashlib.sha256(b"#test").digest()[:16]
        self.assertEqual(tag["secret_hex"], expected.hex())
        self.assertEqual(tag["channel_hash"], f"0x{hashlib.sha256(expected).digest()[0]:02x}")

        with self.assertRaises(ValueError):
            tool_mod.derive_channel("test")

        scope = tool_mod.derive_scope_code("#texas", 5, "aabbcc")
        key = hashlib.sha256(b"#texas").digest()[:16]
        exp_code = int.from_bytes(hmac.new(key, b"\x05\xaa\xbb\xcc", hashlib.sha256).digest()[:2], "little")
        if exp_code == 0:
            exp_code = 1
        elif exp_code == 0xFFFF:
            exp_code = 0xFFFE
        self.assertEqual(scope["scope_code"], exp_code)

    def test_check_message_length_and_word_split(self) -> None:
        short = tool_mod.check_message_length("Hello MeshCore", max_bytes=135)
        self.assertTrue(short["fits_safe_cap"])
        self.assertEqual(short["chunks"], ["Hello MeshCore"])

        long_res = tool_mod.check_message_length("word " * 40, max_bytes=135)
        self.assertFalse(long_res["fits_safe_cap"])
        self.assertGreater(long_res["chunk_count"], 1)
        self.assertTrue(all(len(c.encode("utf-8")) <= 135 for c in long_res["chunks"]))


class JwtValidatorTests(unittest.TestCase):
    def setUp(self) -> None:
        self.pubkey = "A1" * 32
        self.now = 1_767_225_600

    def _make_jwt(self, payload: dict, sig: str | None = None) -> str:
        header_b64 = _b64url(json.dumps({"alg": "Ed25519", "typ": "JWT"}, separators=(",", ":")).encode())
        payload_b64 = _b64url(json.dumps(payload, separators=(",", ":")).encode())
        sig_part = sig if sig is not None else ("ab" * 64)
        return f"{header_b64}.{payload_b64}.{sig_part}"

    def test_valid_jwt_and_username(self) -> None:
        tok = self._make_jwt({"publicKey": self.pubkey, "iat": self.now, "exp": self.now + 3600})
        res = jwt_mod.validate_jwt_structure(
            tok,
            username=f"v1_{self.pubkey}",
            max_age_seconds=86400,
            now=self.now + 60,
        )
        self.assertTrue(res["valid"], res["errors"])

    def test_rejects_base64_sig_and_username_mismatch(self) -> None:
        tok = self._make_jwt(
            {"publicKey": self.pubkey, "iat": self.now, "exp": self.now + 3600},
            sig=_b64url(b"\x01" * 64),
        )
        res = jwt_mod.validate_jwt_structure(tok, username="v1_" + ("B2" * 32), now=self.now)
        self.assertFalse(res["valid"])
        self.assertGreaterEqual(len(res["errors"]), 2)

    def test_rejects_expired_or_missing_exp_when_strict(self) -> None:
        expired = self._make_jwt({"publicKey": self.pubkey, "iat": self.now - 100, "exp": self.now - 1})
        self.assertFalse(jwt_mod.validate_jwt_structure(expired, now=self.now)["valid"])

        no_exp = self._make_jwt({"publicKey": self.pubkey, "iat": self.now})
        res_loose = jwt_mod.validate_jwt_structure(no_exp, max_age_seconds=0, now=self.now)
        self.assertTrue(res_loose["valid"])
        self.assertTrue(res_loose["warnings"])
        res_strict = jwt_mod.validate_jwt_structure(no_exp, max_age_seconds=3600, now=self.now)
        self.assertFalse(res_strict["valid"])


class InstallerTests(unittest.TestCase):
    def test_project_install_dry_run_copy_and_uninstall(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            dest = Path(tmp)
            dry = install_mod.run_install(
                root=REPO_ROOT,
                targets=["project"],
                mode="copy",
                dest_override=dest,
                dry_run=True,
            )
            self.assertTrue(any("WOULD COPY" in line for line in dry))
            self.assertFalse((dest / ".agents" / "skills").exists())

            installed = install_mod.run_install(
                root=REPO_ROOT,
                targets=["project"],
                mode="copy",
                dest_override=dest,
            )
            self.assertTrue(any("COPIED" in line for line in installed))
            self.assertTrue((dest / ".agents" / "skills" / "meshcore-protocol" / "SKILL.md").is_file())
            self.assertTrue((dest / ".agents" / "skills" / "meshcore-mqtt" / "SKILL.md").is_file())
            self.assertTrue((dest / ".agents" / "skills" / "meshcore-mqtt" / "references" / "observer-and-packet-capture.md").is_file())
            self.assertTrue((dest / ".agents" / "skills" / "meshcore-mqtt" / "references" / "protocol-and-auth.md").is_file())
            self.assertTrue((dest / ".agents" / "skills" / "openhop-plugin-dev" / "SKILL.md").is_file())

            removed = install_mod.run_install(
                root=REPO_ROOT,
                targets=["project"],
                dest_override=dest,
                uninstall=True,
            )
            self.assertTrue(any("REMOVED" in line for line in removed))
            self.assertFalse((dest / ".agents" / "skills" / "meshcore-protocol").exists())

    def test_antigravity_plugin_bundle_install(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            plugin_dest = Path(tmp) / "meshcore-agent-skills"
            actions = install_mod.run_install(
                root=REPO_ROOT,
                targets=["antigravity-plugin"],
                mode="copy",
                dest_override=plugin_dest,
            )
            self.assertTrue(any("customization://meshcore-agent-skills" in line for line in actions))
            self.assertTrue((plugin_dest / "plugin.json").is_file())
            self.assertTrue((plugin_dest / "rules" / "AGENTS.md").is_file())
            self.assertTrue((plugin_dest / "assets" / "logo.svg").is_file())
            self.assertTrue((plugin_dest / "agents" / "meshcore-reviewer.md").is_file())
            self.assertTrue((plugin_dest / "skills" / "meshcore-protocol" / "SKILL.md").is_file())


class StandaloneMcpServerTests(unittest.TestCase):
    def test_drag_and_drop_isolated_stdio_roundtrip(self) -> None:
        src_server = REPO_ROOT / "mcp" / "meshcore_mcp_server.py"
        with tempfile.TemporaryDirectory() as tmp:
            isolated_server = Path(tmp) / "meshcore_mcp_server.py"
            shutil.copy2(src_server, isolated_server)

            requests = [
                {"jsonrpc": "2.0", "id": 1, "method": "initialize", "params": {"protocolVersion": "2024-11-05"}},
                {"jsonrpc": "2.0", "method": "notifications/initialized"},
                {"jsonrpc": "2.0", "id": 2, "method": "tools/list", "params": {}},
                {
                    "jsonrpc": "2.0",
                    "id": 3,
                    "method": "tools/call",
                    "params": {"name": "meshcore_derive_hash_channel", "arguments": {"name": "#bots"}},
                },
                {
                    "jsonrpc": "2.0",
                    "id": 4,
                    "method": "tools/call",
                    "params": {
                        "name": "meshcore_check_message_length",
                        "arguments": {"text": "word " * 40, "max_bytes": 135},
                    },
                },
                {
                    "jsonrpc": "2.0",
                    "id": 5,
                    "method": "tools/call",
                    "params": {"name": "meshcore_decode_packet", "arguments": {"raw_hex": "1501AA4211220000"}},
                },
            ]
            stdin_payload = "\n".join(json.dumps(r) for r in requests) + "\n"
            proc = subprocess.run(
                [sys.executable, str(isolated_server)],
                cwd=tmp,
                input=stdin_payload,
                capture_output=True,
                text=True,
                timeout=15,
                check=False,
            )
            self.assertEqual(proc.returncode, 0, proc.stderr)
            lines = [json.loads(line) for line in proc.stdout.strip().splitlines() if line.strip()]
            self.assertEqual([r["id"] for r in lines], [1, 2, 3, 4, 5])

            tool_names = [t["name"] for t in lines[1]["result"]["tools"]]
            self.assertEqual(
                tool_names,
                ["meshcore_decode_packet", "meshcore_derive_hash_channel", "meshcore_check_message_length"],
            )

            ch_data = json.loads(lines[2]["result"]["content"][0]["text"])
            self.assertEqual(ch_data["name"], "#bots")
            self.assertEqual(len(ch_data["secret_hex"]), 32)

            len_data = json.loads(lines[3]["result"]["content"][0]["text"])
            self.assertFalse(len_data["fits_safe_cap"])
            self.assertGreater(len_data["chunk_count"], 1)
            self.assertTrue(all(len(c.encode("utf-8")) <= 135 for c in len_data["chunks"]))

            pkt_data = json.loads(lines[4]["result"]["content"][0]["text"])
            self.assertEqual(pkt_data["payload_type"], "GRP_TXT")
            self.assertEqual(pkt_data["hops"], ["AA"])


if __name__ == "__main__":
    unittest.main()
