#!/usr/bin/env python3
"""Scaffold a new openHop Repeater plugin or wire an existing project in-place."""

from __future__ import annotations

import argparse
import html
import json
import re
import sys
from pathlib import Path

SLUG_PATTERN = re.compile(r"^[a-z0-9][a-z0-9-]*$")
TEMPLATES_DIR = Path(__file__).resolve().parent.parent / "resources" / "templates"


def _escape_double_quoted(value: str) -> str:
    """Escape a string for safe embedding inside double-quoted JSON/TOML/YAML/Python strings."""
    return json.dumps(value)[1:-1]


def _render_template(template_rel: str, tokens: dict[str, str], escape_mode: str) -> str:
    template_path = TEMPLATES_DIR / template_rel
    if not template_path.is_file():
        raise FileNotFoundError(f"Missing template: {template_path}")

    content = template_path.read_text(encoding="utf-8")
    for key, raw_value in tokens.items():
        if key == "DEPENDENCIES_BLOCK":
            replacement = raw_value
        elif escape_mode == "quoted":
            replacement = _escape_double_quoted(raw_value)
        elif escape_mode == "html":
            replacement = html.escape(raw_value, quote=True)
        else:
            replacement = raw_value
        content = content.replace(f"{{{{{key}}}}}", replacement)
    return content


def _write_output(
    target_path: Path,
    content: str,
    *,
    in_place: bool,
    force: bool,
) -> str:
    existed = target_path.exists()
    if existed and not force:
        if in_place:
            print(f"[SKIP]      {target_path}")
            return "skipped"
        raise FileExistsError(
            f"Target file already exists: {target_path} (use --force or --in-place)"
        )

    target_path.parent.mkdir(parents=True, exist_ok=True)
    with target_path.open("w", encoding="utf-8", newline="\n") as handle:
        handle.write(content)

    status = "[OVERWRITE]" if existed else "[CREATE]   "
    print(f"{status} {target_path}")
    return "overwritten" if existed else "created"


def build_tokens(args: argparse.Namespace) -> dict[str, str]:
    slug = args.slug
    plugin_id = f"openhop.{slug}"
    dist_name = f"openhop-{slug}"
    package_slug = f"openhop_{slug.replace('-', '_')}"
    cli_entrypoint = dist_name
    plugin_name = args.name or slug.replace("-", " ").title()
    description = args.description or f"{plugin_name} plugin for openHop Repeater."
    repo = args.repo or f"OWNER/{dist_name}"

    deps = []
    if not getattr(args, "zero_deps", False):
        if args.with_mesh:
            deps.append('    "meshcore>=2.2.0",')
        deps.append('    "requests>=2.31.0",')

    deps_block = "dependencies = []" if not deps else "dependencies = [\n" + "\n".join(deps) + "\n]"

    return {
        "PLUGIN_SLUG": slug,
        "PLUGIN_ID": plugin_id,
        "DIST_NAME": dist_name,
        "PACKAGE_SLUG": package_slug,
        "CLI_ENTRYPOINT": cli_entrypoint,
        "PLUGIN_NAME": plugin_name,
        "DESCRIPTION": description,
        "REPO": repo,
        "VERSION": args.version,
        "COMPANION_PORT": str(args.companion_port),
        "DEPENDENCIES_BLOCK": deps_block,
    }


def scaffold(args: argparse.Namespace) -> int:
    if not SLUG_PATTERN.match(args.slug):
        print(
            f"Error: --slug '{args.slug}' must match ^[a-z0-9][a-z0-9-]*$",
            file=sys.stderr,
        )
        return 2

    if not (1 <= args.companion_port <= 65535):
        print("Error: --companion-port must be between 1 and 65535", file=sys.stderr)
        return 2

    tokens = build_tokens(args)
    pkg = tokens["PACKAGE_SLUG"]
    out_dir = Path(args.output) if args.output else Path.cwd() / tokens["DIST_NAME"]

    if out_dir.exists() and any(out_dir.iterdir()) and not args.in_place and not args.force:
        print(
            f"Error: output directory '{out_dir}' is not empty. "
            "Pass --in-place to add missing plugin files or --force to overwrite.",
            file=sys.stderr,
        )
        return 2

    out_dir.mkdir(parents=True, exist_ok=True)

    file_plan: list[tuple[Path, str | None, str]] = [
        (out_dir / "openhop-plugin.json", "openhop-plugin.json.tmpl", "quoted"),
        (out_dir / "config.default.json", "config.default.json.tmpl", "quoted"),
        (out_dir / "pyproject.toml", "pyproject.toml.tmpl", "quoted"),
        (out_dir / "catalogue_entry.json", "catalogue_entry.json.tmpl", "quoted"),
        (out_dir / ".github" / "workflows" / "release-plugin.yml", "release-plugin.yml.tmpl", "quoted"),
        (out_dir / "README.md", "README.md.tmpl", "plain"),
        (out_dir / pkg / "__init__.py", None, "init"),
        (out_dir / pkg / "main.py", "main.py.tmpl", "quoted"),
        (out_dir / pkg / "config.py", "config.py.tmpl", "quoted"),
        (out_dir / pkg / "core" / "__init__.py", None, "empty"),
        (out_dir / pkg / "core" / "runtime_writer.py", "runtime_writer.py.tmpl", "quoted"),
        (out_dir / "ui" / "index.html", "ui/index.html.tmpl", "html"),
        (out_dir / "ui" / "app.js", "ui/app.js.tmpl", "quoted"),
        (out_dir / "ui" / "styles.css", "ui/styles.css.tmpl", "plain"),
        (out_dir / "tests" / "__init__.py", None, "empty"),
        (out_dir / "tests" / "test_packaging.py", "tests/test_packaging.py.tmpl", "quoted"),
    ]

    counts = {"created": 0, "overwritten": 0, "skipped": 0}
    for dest, tmpl, mode in file_plan:
        if mode == "init":
            content = f'"""{tokens["PLUGIN_NAME"]} openHop plugin package."""\n\n__version__ = "{_escape_double_quoted(tokens["VERSION"])}"\n'
        elif mode == "empty":
            content = ""
        else:
            assert tmpl is not None
            content = _render_template(tmpl, tokens, mode)

        result = _write_output(
            dest,
            content,
            in_place=args.in_place,
            force=args.force,
        )
        counts[result] += 1

    print("\nSummary:")
    print(f"  Plugin ID : {tokens['PLUGIN_ID']}")
    print(f"  Package   : {tokens['PACKAGE_SLUG']}")
    print(f"  Directory : {out_dir.resolve()}")
    print(
        f"  Files     : {counts['created']} created, "
        f"{counts['overwritten']} overwritten, {counts['skipped']} skipped"
    )
    print("\nNext steps:")
    print(f"  cd \"{out_dir}\"")
    print("  python -m unittest discover -s tests -p \"test_*.py\" -v")
    print(f"  python \"{Path(__file__).resolve().parent / 'verify_plugin.py'}\" .")
    print("  python -m build --wheel")
    return 0


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Scaffold a new openHop Repeater plugin or wire an existing project in-place."
    )
    parser.add_argument(
        "--slug",
        required=True,
        help="Lowercase hyphenated plugin slug (e.g., ups-monitor -> openhop.ups-monitor).",
    )
    parser.add_argument("--name", help="Human-readable plugin display name.")
    parser.add_argument("--description", help="Concise description of the plugin.")
    parser.add_argument("--repo", help="GitHub repository slug (e.g., Owner/openhop-slug).")
    parser.add_argument("--version", default="0.1.0", help="Initial SemVer (default: 0.1.0).")
    parser.add_argument(
        "--companion-port",
        type=int,
        default=5050,
        help="Default Virtual Companion TCP port (default: 5050).",
    )
    mesh_group = parser.add_mutually_exclusive_group()
    mesh_group.add_argument(
        "--with-mesh",
        dest="with_mesh",
        action="store_true",
        default=True,
        help="Include meshcore>=2.2.0 dependency in pyproject.toml (default).",
    )
    mesh_group.add_argument(
        "--no-mesh",
        "--no-with-mesh",
        dest="with_mesh",
        action="store_false",
        help="Omit meshcore>=2.2.0 dependency from pyproject.toml.",
    )
    mesh_group.add_argument(
        "--zero-deps",
        dest="zero_deps",
        action="store_true",
        default=False,
        help="Scaffold with dependencies = [] for zero-dependency stdlib plugins.",
    )
    parser.add_argument(
        "-o",
        "--output",
        help="Target output directory (default: ./openhop-<slug>).",
    )
    parser.add_argument(
        "--in-place",
        action="store_true",
        help="Scaffold into an existing project directory, skipping existing files unless --force.",
    )
    parser.add_argument(
        "--force",
        action="store_true",
        help="Overwrite existing files.",
    )
    return parser.parse_args(argv)


if __name__ == "__main__":
    raise SystemExit(scaffold(parse_args()))
