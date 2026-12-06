#!/usr/bin/env python3
from __future__ import annotations

import argparse
import json
import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def die(msg: str, code: int = 2) -> None:
    print(f"write_note: {msg}", file=sys.stderr)
    raise SystemExit(code)


def load_json(path: Path):
    return json.loads(path.read_text(encoding="utf-8"))


def items_from(path: Path) -> list[dict]:
    data = load_json(path)
    if isinstance(data, dict):
        return list(data.get("items", []))
    return list(data)


def summaries_by_id(path: Path | None) -> dict[str, str]:
    if path is None or not path.is_file():
        return {}
    data = load_json(path)
    items = data.get("items", data) if isinstance(data, dict) else data
    found: dict[str, str] = {}
    if isinstance(items, list):
        for item in items:
            if isinstance(item, dict) and item.get("summary"):
                key = str(item.get("id") or item.get("url") or item.get("title") or "")
                if key:
                    found[key] = str(item["summary"])
    return found


def fill(template: str, values: dict[str, str]) -> str:
    text = template
    for key, value in values.items():
        text = text.replace("{{" + key + "}}", value)
    return text


def main() -> int:
    parser = argparse.ArgumentParser(description="Write an Obsidian digest note with source links and empty My take lines.")
    parser.add_argument("--items", required=True)
    parser.add_argument("--summaries", default="")
    parser.add_argument("--date", required=True, help="Note date, YYYY-MM-DD")
    parser.add_argument("--out-dir", default="", help="Folder to write YYYY-MM-DD.md into (or set DIGESTS_DIR)")
    parser.add_argument("--note-template", default=str(ROOT / "templates" / "digest.md"))
    parser.add_argument("--item-template", default=str(ROOT / "templates" / "item.md"))
    args = parser.parse_args()

    items_path = Path(args.items)
    if not items_path.is_absolute():
        items_path = ROOT / items_path
    items = items_from(items_path)
    if not items:
        die("no items to write", 1)

    summaries_path = Path(args.summaries) if args.summaries else None
    if summaries_path is not None and not summaries_path.is_absolute():
        summaries_path = ROOT / summaries_path
    summaries = summaries_by_id(summaries_path)

    note_template = Path(args.note_template)
    item_template = Path(args.item_template)
    if not note_template.is_absolute():
        note_template = ROOT / note_template
    if not item_template.is_absolute():
        item_template = ROOT / item_template

    out_dir_raw = args.out_dir or os.environ.get("DIGESTS_DIR", "output/digests")
    out_dir = Path(out_dir_raw)
    if not out_dir.is_absolute():
        out_dir = ROOT / out_dir
    out_dir.mkdir(parents=True, exist_ok=True)

    item_tmpl = item_template.read_text(encoding="utf-8")
    blocks = []
    for item in items:
        item_id = str(item.get("id") or item.get("url") or item.get("title") or "")
        summary = summaries.get(item_id) or item.get("summary") or ""
        blocks.append(
            fill(
                item_tmpl,
                {
                    "title": item.get("title") or "Untitled",
                    "summary": summary,
                    "source": item.get("source") or "Source",
                    "url": item.get("url") or "",
                    "date": args.date,
                },
            ).rstrip()
        )
    body = fill(
        note_template.read_text(encoding="utf-8"),
        {"date": args.date, "items": "\n\n".join(blocks)},
    )
    dest = out_dir / f"{args.date}.md"
    dest.write_text(body if body.endswith("\n") else body + "\n", encoding="utf-8")
    print(dest)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
