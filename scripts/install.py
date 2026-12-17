#!/usr/bin/env python3
"""Cross-platform installer and sync utility for meshcore-agent-skills.

Supports Antigravity (plugin or loose skills), Claude Code, Codex, Gemini CLI,
Cursor, and project-local .agents/ directories without touching config.json.
"""

from __future__ import annotations

import argparse
import os
import shutil
import subprocess
import sys
from pathlib import Path

PLUGIN_NAME = "meshcore-agent-skills"
PLUGIN_ITEMS = ("plugin.json", "assets", "rules", "agents", "skills", "LICENSE", "README.md")
TARGETS = (
    "antigravity-plugin",
    "antigravity-skills",
    "claude",
    "codex",
    "gemini-cli",
    "cursor",
    "project",
)


def repo_root() -> Path:
    return Path(__file__).resolve().parents[1]


def list_skills(root: Path, selected: list[str] | None = None) -> list[Path]:
    skills_dir = root / "skills"
    available = sorted(p for p in skills_dir.iterdir() if p.is_dir() and (p / "SKILL.md").is_file())
    if not selected:
        return available
    wanted = set(selected)
    found = [p for p in available if p.name in wanted]
    missing = wanted - {p.name for p in found}
    if missing:
        raise ValueError(f"Unknown skill(s): {', '.join(sorted(missing))}")
    return found


def list_agents(root: Path) -> list[Path]:
    agents_dir = root / "agents"
    if not agents_dir.is_dir():
        return []
    return sorted(p for p in agents_dir.iterdir() if p.is_file() and p.suffix == ".md")


def _remove_path(path: Path, dry_run: bool) -> None:
    if not path.exists() and not path.is_symlink():
        return
    if dry_run:
        return
    if path.is_symlink():
        path.unlink()
    elif path.is_dir():
        # On Windows, directory junctions appear as is_dir() + os.path.islink()/reparse point
        if os.name == "nt" and getattr(os.lstat(path), "st_reparse_tag", 0):
            os.rmdir(path)
        else:
            shutil.rmtree(path)
    else:
        path.unlink()


def _create_link_or_junction(src: Path, dst: Path) -> str:
    try:
        os.symlink(src, dst, target_is_directory=src.is_dir())
        return "symlink"
    except OSError:
        if os.name == "nt" and src.is_dir():
            res = subprocess.run(
                ["cmd", "/c", "mklink", "/J", str(dst), str(src)],
                capture_output=True,
                text=True,
                check=False,
            )
            if res.returncode == 0:
                return "junction"
        raise


def _sync_entry(src: Path, dst: Path, *, mode: str, force: bool, dry_run: bool) -> str:
    exists = dst.exists() or dst.is_symlink()
    if exists:
        if not force:
            return f"SKIP (exists): {dst}"
        _remove_path(dst, dry_run=dry_run)

    if dry_run:
        return f"WOULD {mode.upper()}: {src} -> {dst}"

    dst.parent.mkdir(parents=True, exist_ok=True)
    if mode == "link":
        try:
            kind = _create_link_or_junction(src, dst)
            return f"LINKED ({kind}): {dst} -> {src}"
        except OSError as exc:
            raise RuntimeError(f"Failed to link {dst} -> {src}: {exc}. Retry with --mode copy.") from exc

    if src.is_dir():
        shutil.copytree(src, dst)
    else:
        shutil.copy2(src, dst)
    return f"COPIED: {dst}"


def _uninstall_entry(dst: Path, *, dry_run: bool) -> str:
    if not dst.exists() and not dst.is_symlink():
        return f"ABSENT: {dst}"
    if dry_run:
        return f"WOULD REMOVE: {dst}"
    _remove_path(dst, dry_run=False)
    return f"REMOVED: {dst}"


def _target_paths(target: str, dest_override: Path | None) -> dict[str, Path]:
    home = Path.home()
    if target == "antigravity-plugin":
        base = dest_override or (home / ".gemini" / "config" / "plugins" / PLUGIN_NAME)
        return {"plugin_dir": base}
    if target == "antigravity-skills":
        base = dest_override or (home / ".gemini" / "config" / "skills")
        return {"skills_dir": base}
    if target == "claude":
        base = dest_override or (home / ".claude")
        return {"skills_dir": base / "skills", "agents_dir": base / "agents"}
    if target == "codex":
        base = dest_override or (home / ".codex" / "skills")
        return {"skills_dir": base}
    if target == "gemini-cli":
        base = dest_override or (home / ".gemini" / "skills")
        return {"skills_dir": base}
    if target == "cursor":
        base = dest_override or (home / ".cursor" / "skills")
        return {"skills_dir": base}
    if target == "project":
        base = dest_override or Path.cwd()
        return {"skills_dir": base / ".agents" / "skills"}
    raise ValueError(f"Unsupported target: {target}")


def run_install(
    *,
    root: Path,
    targets: list[str],
    mode: str = "copy",
    skills_filter: list[str] | None = None,
    dest_override: Path | None = None,
    force: bool = False,
    dry_run: bool = False,
    uninstall: bool = False,
) -> list[str]:
    actions: list[str] = []
    skills = list_skills(root, skills_filter)
    agents = list_agents(root)

    for target in targets:
        paths = _target_paths(target, dest_override)
        if target == "antigravity-plugin":
            plugin_dir = paths["plugin_dir"]
            if uninstall:
                actions.append(_uninstall_entry(plugin_dir, dry_run=dry_run))
                continue
            if skills_filter:
                raise ValueError("--skill filter cannot be combined with antigravity-plugin; install the full bundle or use antigravity-skills")
            if mode == "link":
                actions.append(_sync_entry(root, plugin_dir, mode="link", force=force, dry_run=dry_run))
            else:
                if (plugin_dir.exists() or plugin_dir.is_symlink()) and not force:
                    actions.append(f"SKIP (exists): {plugin_dir}")
                else:
                    if not dry_run:
                        if plugin_dir.exists() or plugin_dir.is_symlink():
                            _remove_path(plugin_dir, dry_run=False)
                        plugin_dir.mkdir(parents=True, exist_ok=True)
                    for item in PLUGIN_ITEMS:
                        src = root / item
                        if src.exists():
                            actions.append(
                                _sync_entry(src, plugin_dir / item, mode="copy", force=True, dry_run=dry_run)
                            )
            actions.append(f"Antigravity plugin link: [{PLUGIN_NAME}](customization://{PLUGIN_NAME})")
            continue

        skills_dir = paths["skills_dir"]
        for skill in skills:
            dst = skills_dir / skill.name
            if uninstall:
                actions.append(_uninstall_entry(dst, dry_run=dry_run))
            else:
                actions.append(_sync_entry(skill, dst, mode=mode, force=force, dry_run=dry_run))

        if "agents_dir" in paths and not skills_filter:
            agents_dir = paths["agents_dir"]
            for agent in agents:
                dst = agents_dir / agent.name
                if uninstall:
                    actions.append(_uninstall_entry(dst, dry_run=dry_run))
                else:
                    actions.append(_sync_entry(agent, dst, mode=mode, force=force, dry_run=dry_run))

    return actions


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Install or sync meshcore-agent-skills across AI coding tools")
    parser.add_argument(
        "--target",
        required=True,
        choices=[*TARGETS, "all"],
        help="Destination agent/tool or 'all'",
    )
    parser.add_argument("--mode", choices=["copy", "link"], default="copy", help="Copy files (default) or symlink/junction")
    parser.add_argument("--skill", action="append", dest="skills", help="Install only specific skill(s) (repeatable)")
    parser.add_argument("--dest", type=Path, help="Override destination root path")
    parser.add_argument("--force", action="store_true", help="Overwrite existing target files/directories")
    parser.add_argument("--dry-run", action="store_true", help="Preview actions without modifying the filesystem")
    parser.add_argument("--uninstall", action="store_true", help="Remove installed skills/plugin from target")
    args = parser.parse_args(argv)

    targets = list(TARGETS[:-1]) if args.target == "all" else [args.target]
    if args.target == "all" and args.dest is not None:
        parser.error("--dest cannot be used with --target all")

    try:
        actions = run_install(
            root=repo_root(),
            targets=targets,
            mode=args.mode,
            skills_filter=args.skills,
            dest_override=args.dest,
            force=args.force,
            dry_run=args.dry_run,
            uninstall=args.uninstall,
        )
    except (ValueError, RuntimeError) as exc:
        print(f"Error: {exc}", file=sys.stderr)
        return 1

    for line in actions:
        print(line)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
