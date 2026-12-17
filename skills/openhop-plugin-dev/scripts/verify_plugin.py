#!/usr/bin/env python3
"""Verify an openHop Repeater plugin repository and optional built wheel."""

from __future__ import annotations

import argparse
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import tomllib
import zipfile
from pathlib import Path

REQUIRED_MANIFEST_KEYS = {"schema", "id", "name", "version", "description", "runtime", "config"}
STANDARD_MANIFEST_KEYS = REQUIRED_MANIFEST_KEYS | {"ui"}
ID_PATTERN = re.compile(r"^[a-z0-9][a-z0-9._-]{0,127}$")
SEMVER_PATTERN = re.compile(r"^[0-9]+\.[0-9]+\.[0-9]+([+-][a-zA-Z0-9.-]+)?$")
ENTRYPOINT_PATTERN = re.compile(r"^[a-zA-Z0-9][a-zA-Z0-9._+-]*$")


class Reporter:
    def __init__(self) -> None:
        self.passes = 0
        self.warns = 0
        self.fails = 0

    def ok(self, message: str) -> None:
        self.passes += 1
        print(f"[PASS] {message}")

    def warn(self, message: str) -> None:
        self.warns += 1
        print(f"[WARN] {message}")

    def fail(self, message: str) -> None:
        self.fails += 1
        print(f"[FAIL] {message}")


def verify_manifest(repo_root: Path, rep: Reporter) -> dict | None:
    manifest_path = repo_root / "openhop-plugin.json"
    if not manifest_path.is_file():
        rep.fail(f"Missing manifest: {manifest_path}")
        return None

    try:
        manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    except Exception as exc:
        rep.fail(f"Invalid JSON in openhop-plugin.json: {exc}")
        return None

    if not isinstance(manifest, dict):
        rep.fail("openhop-plugin.json root must be a JSON object")
        return None

    missing = sorted(REQUIRED_MANIFEST_KEYS - set(manifest.keys()))
    if missing:
        rep.fail(f"openhop-plugin.json missing required keys: {', '.join(missing)}")
    else:
        rep.ok("openhop-plugin.json has all required top-level keys")

    extra = sorted(set(manifest.keys()) - STANDARD_MANIFEST_KEYS)
    if extra:
        rep.warn(f"openhop-plugin.json has non-standard top-level keys: {', '.join(extra)}")

    schema_val = manifest.get("schema")
    if isinstance(schema_val, int) and not isinstance(schema_val, bool) and schema_val == 1:
        rep.ok("openhop-plugin.json schema == 1")
    else:
        rep.fail(f"openhop-plugin.json schema must be integer 1 (got {schema_val!r})")

    plugin_id = manifest.get("id", "")
    if (
        isinstance(plugin_id, str)
        and plugin_id.startswith("openhop.")
        and len(plugin_id) > len("openhop.")
        and ID_PATTERN.match(plugin_id)
        and ".." not in plugin_id
        and "/" not in plugin_id
        and "\\" not in plugin_id
    ):
        rep.ok(f"Manifest id is valid: {plugin_id}")
    else:
        rep.fail(f"Manifest id must match {ID_PATTERN.pattern} and start with 'openhop.' (got {plugin_id!r})")

    version = manifest.get("version")
    if isinstance(version, str) and SEMVER_PATTERN.match(version):
        rep.ok(f"Manifest version is valid SemVer: {version}")
    else:
        rep.fail(f"Manifest version must be valid SemVer (got {version!r})")

    runtime = manifest.get("runtime")
    entrypoint = runtime.get("entrypoint") if isinstance(runtime, dict) else None
    if (
        isinstance(runtime, dict)
        and runtime.get("type") == "python"
        and isinstance(entrypoint, str)
        and ENTRYPOINT_PATTERN.match(entrypoint)
        and ":" not in entrypoint
    ):
        rep.ok(f"Manifest runtime valid: python -> {entrypoint}")
    else:
        rep.fail(
            f"Manifest runtime must have type='python' and bare console entrypoint (got {runtime!r})"
        )

    return manifest


def verify_config_defaults(repo_root: Path, manifest: dict | None, rep: Reporter) -> None:
    defaults_path = repo_root / "config.default.json"
    if not defaults_path.is_file():
        rep.fail(f"Missing config.default.json at {defaults_path}")
        return

    try:
        defaults = json.loads(defaults_path.read_text(encoding="utf-8"))
    except Exception as exc:
        rep.fail(f"Invalid JSON in config.default.json: {exc}")
        return

    if manifest is None:
        rep.warn("Skipping config.default.json parity check because manifest failed to load")
        return

    manifest_defaults = manifest.get("config", {}).get("defaults")
    if defaults == manifest_defaults:
        rep.ok("config.default.json strictly matches manifest['config']['defaults']")
    else:
        rep.fail("config.default.json does not match manifest['config']['defaults']")


def verify_pyproject(
    repo_root: Path,
    manifest: dict | None,
    rep: Reporter,
) -> tuple[str | None, str | None]:
    pyproject_path = repo_root / "pyproject.toml"
    if not pyproject_path.is_file():
        rep.fail(f"Missing pyproject.toml at {pyproject_path}")
        return None, None

    try:
        data = tomllib.loads(pyproject_path.read_text(encoding="utf-8"))
    except Exception as exc:
        rep.fail(f"Invalid TOML in pyproject.toml: {exc}")
        return None, None

    project = data.get("project", {})
    scripts = project.get("scripts", {})
    pkg_slug: str | None = None
    entry_module: str | None = None

    if manifest is not None:
        m_ver = manifest.get("version")
        p_ver = project.get("version")
        if m_ver == p_ver:
            rep.ok(f"pyproject.toml version matches manifest ({p_ver})")
        else:
            rep.fail(f"Version mismatch: manifest={m_ver!r}, pyproject.toml={p_ver!r}")

        entrypoint = manifest.get("runtime", {}).get("entrypoint")
        if isinstance(entrypoint, str) and entrypoint in scripts:
            target = str(scripts[entrypoint])
            rep.ok(f"Console script '{entrypoint}' mapped to '{target}'")
            module_part = target.split(":", 1)[0].strip()
            if module_part:
                entry_module = module_part
                pkg_slug = module_part.split(".", 1)[0]
                pkg_dir = repo_root / pkg_slug
                if pkg_dir.is_dir():
                    rep.ok(f"Package directory '{pkg_slug}/' exists")
                else:
                    rep.fail(f"Package directory '{pkg_slug}/' missing for entrypoint '{target}'")
        else:
            rep.fail(f"Manifest entrypoint {entrypoint!r} missing from [project.scripts]")

        plugin_id = manifest.get("id", "")
        expected_share_key = f"share/openhop/plugins/{plugin_id}"
        data_files = data.get("tool", {}).get("setuptools", {}).get("data-files", {})
        normalized_df = {
            str(k).replace("\\", "/").rstrip("/"): v for k, v in data_files.items()
        }
        share_entries = normalized_df.get(expected_share_key, [])
        if isinstance(share_entries, list) and "openhop-plugin.json" in share_entries:
            rep.ok(f"[tool.setuptools.data-files] bundles openhop-plugin.json under {expected_share_key}")
        else:
            rep.fail(
                f"[tool.setuptools.data-files] must include 'openhop-plugin.json' under '{expected_share_key}'"
            )

    return pkg_slug, entry_module


def verify_ui(repo_root: Path, manifest: dict | None, rep: Reporter) -> str | None:
    if manifest is None or "ui" not in manifest:
        return None

    ui = manifest.get("ui")
    if not isinstance(ui, dict):
        rep.fail("manifest['ui'] must be an object")
        return None

    entry = ui.get("entry")
    if not isinstance(entry, str) or not entry.strip():
        rep.fail("manifest['ui']['entry'] is missing")
        return None

    normalized_entry = entry.replace("\\", "/")
    if normalized_entry.startswith("/") or not normalized_entry.startswith("ui/"):
        rep.fail(f"manifest['ui']['entry'] must be a relative path under 'ui/' (got {entry!r})")
    else:
        rep.ok(f"UI entry path is relative under ui/: {normalized_entry}")

    entry_path = repo_root / entry
    if entry_path.is_file():
        rep.ok(f"UI entry exists: {entry}")
    else:
        rep.fail(f"UI entry file missing: {entry_path}")

    ui_dir = repo_root / "ui"
    if ui_dir.is_dir():
        csp_ok = True
        for html_file in sorted(ui_dir.glob("*.html")):
            text = html_file.read_text(encoding="utf-8")
            if re.search(r"\bon[a-z]+\s*=", text, flags=re.IGNORECASE):
                rep.fail(f"Inline event handler found in {html_file.name} (CSP violation)")
                csp_ok = False
        for js_file in sorted(ui_dir.glob("*.js")):
            text = js_file.read_text(encoding="utf-8")
            if re.search(r"\.(innerHTML|outerHTML)\s*=", text):
                rep.fail(f"innerHTML/outerHTML assignment found in {js_file.name} (CSP violation)")
                csp_ok = False
        if csp_ok:
            rep.ok("UI assets pass CSP checks (no inline handlers or innerHTML/outerHTML)")

    return entry.replace("\\", "/")


def verify_isolated_import(
    repo_root: Path,
    pkg_slug: str | None,
    entry_module: str | None,
    rep: Reporter,
) -> None:
    if not pkg_slug or not entry_module:
        rep.warn("Skipping isolated import test (package entrypoint could not be resolved)")
        return

    pkg_dir = repo_root / pkg_slug
    if not pkg_dir.is_dir():
        rep.fail(f"Cannot run isolated import test; missing {pkg_dir}")
        return

    with tempfile.TemporaryDirectory() as tmp:
        shutil.copytree(pkg_dir, Path(tmp) / pkg_slug)
        env = {k: v for k, v in os.environ.items() if k != "PYTHONPATH"}
        env["PYTHONPATH"] = ""
        res = subprocess.run(
            [sys.executable, "-c", f"import {entry_module}; print('IMPORT_OK')"],
            cwd=tmp,
            env=env,
            capture_output=True,
            text=True,
        )
        if res.returncode == 0 and "IMPORT_OK" in res.stdout:
            rep.ok(f"Isolated site-packages import passed ({entry_module})")
        else:
            rep.fail(f"Isolated import failed for {entry_module}:\n{res.stderr.strip()}")


def verify_wheel(
    wheel_path: Path,
    manifest: dict | None,
    ui_entry: str | None,
    rep: Reporter,
) -> None:
    if not wheel_path.is_file():
        rep.fail(f"Wheel not found: {wheel_path}")
        return

    with zipfile.ZipFile(wheel_path) as zf:
        names = [n.replace("\\", "/") for n in zf.namelist()]

        manifests = [n for n in names if n.endswith("/openhop-plugin.json") or n == "openhop-plugin.json"]
        if len(manifests) == 1:
            rep.ok(f"Wheel contains single manifest ({manifests[0]})")
            if manifest is not None and isinstance(manifest.get("id"), str):
                expected_suffix = f"share/openhop/plugins/{manifest['id']}/openhop-plugin.json"
                if manifests[0].endswith(expected_suffix):
                    rep.ok(f"Wheel manifest resides at {expected_suffix}")
                else:
                    rep.fail(f"Wheel manifest path {manifests[0]} does not end with {expected_suffix}")
        else:
            rep.fail(f"Wheel must contain exactly 1 openhop-plugin.json; found {len(manifests)}: {manifests}")

        ep_files = [n for n in names if n.endswith("/entry_points.txt") or n == "entry_points.txt"]
        if ep_files:
            ep_text = zf.read(ep_files[0]).decode("utf-8", errors="replace")
            entrypoint = manifest.get("runtime", {}).get("entrypoint") if manifest else None
            if entrypoint and re.search(rf"^\s*{re.escape(entrypoint)}\s*=", ep_text, flags=re.MULTILINE):
                rep.ok(f"Wheel entry_points.txt defines console script '{entrypoint}'")
            elif entrypoint:
                rep.fail(f"Wheel entry_points.txt missing console script '{entrypoint}'")
        else:
            rep.fail(f"Wheel missing dist-info/entry_points.txt ({wheel_path.name})")

    if any(n.endswith("/config.default.json") or n == "config.default.json" for n in names):
        rep.ok(f"Wheel contains config.default.json ({wheel_path.name})")
    else:
        rep.fail(f"Wheel missing config.default.json ({wheel_path.name})")

    if ui_entry:
        if any(n.endswith(f"/{ui_entry}") or n == ui_entry for n in names):
            rep.ok(f"Wheel contains UI entrypoint ({ui_entry})")
        else:
            rep.fail(f"Wheel missing UI entrypoint ({ui_entry})")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="Verify openHop plugin manifest, config parity, CSP, imports, and wheel."
    )
    parser.add_argument(
        "repo_path",
        nargs="?",
        default=".",
        help="Path to the openHop plugin repository (default: current directory).",
    )
    parser.add_argument(
        "--wheel",
        help="Path to a .whl file to verify (defaults to newest dist/*.whl if present).",
    )
    parser.add_argument(
        "--skip-import-test",
        action="store_true",
        help="Skip isolated subprocess import test.",
    )
    args = parser.parse_args(argv)

    repo_root = Path(args.repo_path).resolve()
    rep = Reporter()

    manifest = verify_manifest(repo_root, rep)
    verify_config_defaults(repo_root, manifest, rep)
    pkg_slug, entry_module = verify_pyproject(repo_root, manifest, rep)
    ui_entry = verify_ui(repo_root, manifest, rep)

    if args.skip_import_test:
        rep.warn("Isolated import test skipped (--skip-import-test)")
    else:
        verify_isolated_import(repo_root, pkg_slug, entry_module, rep)

    wheel_target: Path | None = None
    if args.wheel:
        wheel_target = Path(args.wheel).resolve()
    else:
        dist_wheels = sorted(
            (repo_root / "dist").glob("*.whl"),
            key=lambda p: p.stat().st_mtime,
        )
        if dist_wheels:
            wheel_target = dist_wheels[-1]

    if wheel_target is not None:
        verify_wheel(wheel_target, manifest, ui_entry, rep)
    else:
        rep.warn("No wheel checked (no --wheel provided and no dist/*.whl found)")

    print(
        f"\nVerification Summary: {rep.passes} passed, {rep.warns} warnings, {rep.fails} failed"
    )
    return 0 if rep.fails == 0 else 1


if __name__ == "__main__":
    raise SystemExit(main())
