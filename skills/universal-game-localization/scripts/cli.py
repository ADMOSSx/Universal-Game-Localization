#!/usr/bin/env python3
"""Run Universal-Game-Localization helper scripts: `ugl <script> [args...]`."""
import subprocess
import sys
from pathlib import Path

SCRIPTS_DIR = Path(__file__).resolve().parent


def discover_scripts():
    """Return {name: path} for the runnable helper scripts in this directory."""
    scripts = {}
    for path in sorted(SCRIPTS_DIR.glob("*.py")):
        if path.name == "cli.py" or path.name.startswith("_"):
            continue
        scripts[path.stem] = path
    return scripts


def script_description(path):
    """First line of a script's module docstring, read without importing it."""
    try:
        lines = path.read_text(encoding="utf-8").splitlines()
    except OSError:
        return ""
    for index, line in enumerate(lines):
        stripped = line.strip()
        if not stripped or stripped.startswith("#"):
            continue
        for quote in ('"""', "'''"):
            if stripped.startswith(quote):
                body = stripped[len(quote):]
                if quote in body:
                    return body[: body.index(quote)].strip()
                collected = [body]
                for following in lines[index + 1:]:
                    if quote in following:
                        collected.append(following[: following.index(quote)])
                        break
                    collected.append(following)
                for text_line in collected:
                    if text_line.strip():
                        return text_line.strip()
                return ""
        return ""
    return ""


def print_usage(scripts):
    """Print usage and the available scripts."""
    print("Usage: ugl <script> [args...]")
    print("       ugl list")
    print("       ugl --help")
    print()
    print("Available scripts:")
    for name in sorted(scripts):
        description = script_description(scripts[name])
        suffix = " - " + description if description else ""
        print("  " + name + suffix)


def main(argv=None):
    """Dispatch to a helper script, list scripts, or print usage."""
    args = list(sys.argv[1:] if argv is None else argv)
    scripts = discover_scripts()
    if not args or args[0] in ("--help", "-h", "help"):
        print_usage(scripts)
        return 0
    if args[0] == "list":
        for name in sorted(scripts):
            description = script_description(scripts[name])
            suffix = " - " + description if description else ""
            print(name + suffix)
        return 0
    name = args[0]
    if name not in scripts:
        print("ugl: unknown script '" + name + "'", file=sys.stderr)
        print("Run `ugl list` to see the available scripts.", file=sys.stderr)
        return 2
    result = subprocess.run([sys.executable, str(scripts[name])] + args[1:])
    return result.returncode


if __name__ == "__main__":
    sys.exit(main())
