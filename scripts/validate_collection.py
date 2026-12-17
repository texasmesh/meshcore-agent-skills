#!/usr/bin/env python3
"""Repository validator for meshcore-agent-skills.

Checks:
- plugin.json allowed fields, logo path/extension, and suggestedPrompts limits
- rules/AGENTS.md existence, no frontmatter, <24KB size, and no extra files in rules/
- skills/*/SKILL.md frontmatter (name == dir, kebab-case, non-empty description) & relative links
- agents/*.md frontmatter (name, description, subagent: true, mainAgent: false, tools list)
- Python syntax compilation across scripts/, skills/, templates/, and tests/
- Public-repo path-leak scan (no machine-local home paths)
"""

from __future__ import annotations

import json
import py_compile
import re
import sys
from pathlib import Path

ALLOWED_PLUGIN_FIELDS = {
    "name",
    "displayName",
    "version",
    "description",
    "logo",
    "author",
    "homepage",
    "repository",
    "suggestedPrompts",
    "disabled",
}
ALLOWED_LOGO_EXTS = {".png", ".svg", ".jpg", ".jpeg", ".webp"}
KEBAB_CASE_RE = re.compile(r"^[a-z0-9]+(?:-[a-z0-9]+)*$")
MD_LINK_RE = re.compile(r"\[[^\]]+\]\(([^)]+)\)")

# Built dynamically so this validator file does not trigger its own leak check
_LEAK_PATTERNS = [
    re.compile(r"C:" + r"\\Users\\", re.IGNORECASE),
    re.compile(r"/" + r"Users/[a-zA-Z0-9._-]+"),
    re.compile(r"\bdh" + r"ovi\b", re.IGNORECASE),
]
_TEXT_EXTS = {".md", ".py", ".json", ".yml", ".yaml", ".ps1", ".sh", ".svg", ".tmpl", ".txt"}


def _parse_frontmatter(text: str) -> tuple[dict[str, object] | None, str]:
    lines = text.splitlines()
    if not lines or lines[0].strip() != "---":
        return None, text
    end_idx = None
    for i in range(1, len(lines)):
        if lines[i].strip() == "---":
            end_idx = i
            break
    if end_idx is None:
        return None, text

    data: dict[str, object] = {}
    i = 1
    while i < end_idx:
        line = lines[i]
        stripped = line.strip()
        if not stripped or stripped.startswith("#"):
            i += 1
            continue
        if ":" not in line:
            i += 1
            continue
        key, raw_val = line.split(":", 1)
        key = key.strip()
        val = raw_val.strip()
        if val in (">-", "|", ">", "|-"):
            folded: list[str] = []
            i += 1
            while i < end_idx and (lines[i].startswith(" ") or lines[i].startswith("\t") or not lines[i].strip()):
                folded.append(lines[i].strip())
                i += 1
            data[key] = " ".join(part for part in folded if part).strip()
            continue
        if val.startswith("[") and val.endswith("]"):
            inner = val[1:-1].strip()
            data[key] = [x.strip().strip("'\"") for x in inner.split(",") if x.strip()] if inner else []
        elif val.lower() == "true":
            data[key] = True
        elif val.lower() == "false":
            data[key] = False
        else:
            data[key] = val.strip("'\"")
        i += 1

    body = "\n".join(lines[end_idx + 1 :])
    return data, body


def validate_repo(root: Path) -> list[str]:
    errors: list[str] = []

    # 1. plugin.json
    plugin_path = root / "plugin.json"
    if not plugin_path.is_file():
        errors.append("Missing plugin.json at repository root")
    else:
        try:
            plugin = json.loads(plugin_path.read_text(encoding="utf-8"))
        except Exception as exc:
            errors.append(f"Invalid plugin.json: {exc}")
            plugin = {}
        if isinstance(plugin, dict):
            extra = set(plugin.keys()) - ALLOWED_PLUGIN_FIELDS
            if extra:
                errors.append(f"plugin.json contains unsupported top-level field(s): {sorted(extra)}")
            if not plugin.get("name") or not KEBAB_CASE_RE.match(str(plugin["name"])):
                errors.append("plugin.json 'name' must be lowercase kebab-case")
            if not str(plugin.get("description", "")).strip():
                errors.append("plugin.json 'description' must be non-empty")
            logo = plugin.get("logo")
            if logo is not None:
                logo_path = root / str(logo)
                if not logo_path.is_file() or logo_path.suffix.lower() not in ALLOWED_LOGO_EXTS:
                    errors.append(f"plugin.json 'logo' invalid or missing: {logo!r}")
            prompts = plugin.get("suggestedPrompts")
            if prompts is not None:
                if not isinstance(prompts, list) or len(prompts) > 3 or any(not str(p).strip() for p in prompts):
                    errors.append("plugin.json 'suggestedPrompts' must be a list of <= 3 non-empty strings")

    # 2. rules/AGENTS.md
    rules_dir = root / "rules"
    agents_md = rules_dir / "AGENTS.md"
    if not agents_md.is_file():
        errors.append("Missing rules/AGENTS.md")
    else:
        raw_bytes = agents_md.read_bytes()
        if len(raw_bytes) >= 24_000:
            errors.append(f"rules/AGENTS.md exceeds 24,000 bytes ({len(raw_bytes)} bytes)")
        fm, _ = _parse_frontmatter(raw_bytes.decode("utf-8"))
        if fm is not None:
            errors.append("rules/AGENTS.md inside a plugin must be plain markdown without YAML frontmatter")
    if rules_dir.is_dir():
        extra_rules = [p.name for p in rules_dir.iterdir() if p.name != "AGENTS.md"]
        if extra_rules:
            errors.append(f"Unexpected extra entries in rules/: {extra_rules} (put templates in templates/rules/)")

    # 3. skills/*/SKILL.md
    skills_dir = root / "skills"
    if not skills_dir.is_dir():
        errors.append("Missing skills/ directory")
    else:
        skill_dirs = sorted(p for p in skills_dir.iterdir() if p.is_dir())
        if not skill_dirs:
            errors.append("No skill subdirectories found in skills/")
        for sdir in skill_dirs:
            skill_md = sdir / "SKILL.md"
            if not skill_md.is_file():
                errors.append(f"Missing SKILL.md in {sdir.relative_to(root)}")
                continue
            text = skill_md.read_text(encoding="utf-8")
            fm, _ = _parse_frontmatter(text)
            if fm is None:
                errors.append(f"{skill_md.relative_to(root)} missing YAML frontmatter")
                continue
            sname = str(fm.get("name", ""))
            if sname != sdir.name:
                errors.append(f"{skill_md.relative_to(root)} frontmatter name {sname!r} != dir {sdir.name!r}")
            if not KEBAB_CASE_RE.match(sname):
                errors.append(f"{skill_md.relative_to(root)} name {sname!r} must be lowercase kebab-case")
            if not str(fm.get("description", "")).strip():
                errors.append(f"{skill_md.relative_to(root)} missing non-empty description")

            # Verify relative markdown links inside SKILL.md
            for match in MD_LINK_RE.finditer(text):
                target = match.group(1).strip()
                if not target or target.startswith(("http://", "https://", "#", "customization://", "mailto:")):
                    continue
                rel = target.split("#", 1)[0]
                if not (sdir / rel).exists():
                    errors.append(f"Broken relative link in {skill_md.relative_to(root)}: {target}")

    # 4. agents/*.md
    agents_dir = root / "agents"
    if agents_dir.is_dir():
        for apath in sorted(agents_dir.glob("*.md")):
            fm, body = _parse_frontmatter(apath.read_text(encoding="utf-8"))
            if fm is None:
                errors.append(f"{apath.relative_to(root)} missing YAML frontmatter")
                continue
            if fm.get("name") != apath.stem:
                errors.append(f"{apath.relative_to(root)} name {fm.get('name')!r} != {apath.stem!r}")
            if not str(fm.get("description", "")).strip():
                errors.append(f"{apath.relative_to(root)} missing description")
            if fm.get("subagent") is not True or fm.get("mainAgent") is not False:
                errors.append(f"{apath.relative_to(root)} must declare subagent: true and mainAgent: false")
            tools = fm.get("tools")
            if not isinstance(tools, list) or not tools:
                errors.append(f"{apath.relative_to(root)} must declare a non-empty tools list")
            if not body.strip():
                errors.append(f"{apath.relative_to(root)} has empty system prompt body")

    # 5. Python syntax check & leak scan
    for path in sorted(root.rglob("*")):
        if any(part in {".git", "__pycache__", ".pytest_cache", "dist", "build"} for part in path.parts):
            continue
        if not path.is_file():
            continue
        if path.suffix == ".py":
            try:
                py_compile.compile(str(path), doraise=True)
            except py_compile.PyCompileError as exc:
                errors.append(f"Python syntax error in {path.relative_to(root)}: {exc}")
        if path.suffix.lower() in _TEXT_EXTS and path.resolve() != Path(__file__).resolve():
            content = path.read_text(encoding="utf-8", errors="ignore")
            for pat in _LEAK_PATTERNS:
                if pat.search(content):
                    errors.append(f"Local machine path/username leak matched in {path.relative_to(root)}")
                    break

    return errors


def main() -> int:
    root = Path(__file__).resolve().parents[1]
    errors = validate_repo(root)
    if errors:
        print("Validation FAILED:", file=sys.stderr)
        for err in errors:
            print(f"  - {err}", file=sys.stderr)
        return 1

    skill_count = len([p for p in (root / "skills").iterdir() if p.is_dir()])
    agent_count = len(list((root / "agents").glob("*.md"))) if (root / "agents").is_dir() else 0
    print(f"Validation PASSED: {skill_count} skills, {agent_count} subagents, plugin.json, rules/AGENTS.md, Python compile, leak scan.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
