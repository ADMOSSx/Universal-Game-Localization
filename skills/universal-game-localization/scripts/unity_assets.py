#!/usr/bin/env python3
"""List Unity TextAsset objects inside .assets files and extract text. READ-ONLY.

Usage: unity_assets.py <game_Data folder or one .assets file> [--out report.json]
       [--max-mb 80.0] [--text-only]

With --out it writes a JSON report; without it, it prints a short summary to
stdout. For each TextAsset it records the name, size, and a text preview
(first 200 characters) when its bytes decode as text (UTF-8, then UTF-16).
Binary blobs are listed by name/size only, marked "binary", and never dumped.

Out of scope: this helper does NOT unpack .pck/.pak/.locres files and does
NOT extract any other asset type. Godot .pck, Unreal .pak and .locres
unpacking are out of scope here; see the engine-adapters report in the
skill for the next steps for those formats.

Safety: never writes into the game folder. --out refuses any path inside
the target folder. No binary patching, no writing into .assets files.
"""
from pathlib import Path
import argparse
import json
import sys


def decode_text(data):
    """Return decoded text if *data* looks like text, else None."""
    for encoding in ("utf-8", "utf-16"):
        try:
            text = data.decode(encoding)
        except (UnicodeDecodeError, UnicodeError):
            continue
        # Reject payloads that decode but are mostly control characters.
        printable = sum(1 for c in text if c.isprintable() or c in "\n\r\t")
        if text and printable / len(text) < 0.9:
            return None
        return text
    return None


def main():
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("target", help="<game>_Data folder or a single .assets file")
    p.add_argument("--out", default="", help="optional JSON report path (must be outside the target folder)")
    p.add_argument("--max-mb", type=float, default=80.0, help="skip .assets files larger than this")
    p.add_argument("--text-only", action="store_true",
                   help="omit binary TextAssets from the listing (they are still counted)")
    args = p.parse_args()

    try:
        import UnityPy
    except ImportError:
        print("Missing package. Run: pip install UnityPy")
        raise SystemExit(2)

    target = Path(args.target)
    if not target.exists():
        raise SystemExit(f"Target not found: {target}")
    if target.is_file():
        files = [target]
        target_dir = target.parent
    else:
        files = sorted(target.glob("*.assets"))
        target_dir = target
    if not files:
        raise SystemExit(f"No .assets files found in {target}")

    out_path = None
    if args.out:
        out_path = Path(args.out).resolve()
        target_resolved = target_dir.resolve()
        if out_path == target_resolved or target_resolved in out_path.parents:
            print(f"Refusing --out inside the target folder: {args.out}")
            raise SystemExit(2)

    scanned = found = text_count = binary_count = 0
    results = []
    for f in files:
        if f.stat().st_size > args.max_mb * 1048576:
            print(f"skip {f.name} (larger than --max-mb)")
            continue
        try:
            env = UnityPy.load(str(f))
            scanned += 1
            assets = [o for o in env.objects if o.type.name == "TextAsset"]
        except Exception as ex:
            print(f"skip {f.name}: {type(ex).__name__}")
            continue
        for obj in assets:
            d = obj.read()
            data = bytes(getattr(d, "m_Script", b"") or b"")
            found += 1
            text = decode_text(data) if data else None
            if text is None:
                binary_count += 1
                kind = "binary"
                preview = ""
            else:
                text_count += 1
                kind = "text"
                preview = text[:200]
            entry = {
                "file": f.name,
                "name": getattr(d, "m_Name", ""),
                "size": len(data),
                "kind": kind,
                "preview": preview,
            }
            if kind == "text" or not args.text_only:
                results.append(entry)
            if not out_path:
                line = f"{f.name} | {entry['name']} | {kind} | {len(data)} bytes"
                if preview:
                    line += " | " + " ".join(preview.split())
                print(line)

    summary = {
        "files_scanned": scanned,
        "text_assets_found": found,
        "text": text_count,
        "binary": binary_count,
        "assets": results,
    }
    if out_path:
        out_path.parent.mkdir(parents=True, exist_ok=True)
        out_path.write_text(json.dumps(summary, ensure_ascii=False, indent=2), encoding="utf-8")
        print(f"Wrote {out_path} ({found} TextAsset(s))")
    print(f"Scanned {scanned} file(s): {found} TextAsset(s), {text_count} text, {binary_count} binary.")
    if found == 0:
        print("No TextAssets here. Text may live in other .assets files, bundles, or another format.")


if __name__ == "__main__":
    main()
