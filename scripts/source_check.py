#!/usr/bin/env python3
from __future__ import annotations

import argparse
import json
import sys
from datetime import UTC, datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def die(msg: str, code: int = 2) -> None:
    print(f"source_check: {msg}", file=sys.stderr)
    raise SystemExit(code)


def load_json(path: Path):
    return json.loads(path.read_text(encoding="utf-8"))


def as_items(data) -> list[dict]:
    if isinstance(data, dict):
        return list(data.get("items", []))
    return list(data)


def normalize(text: str) -> str:
    return " ".join((text or "").split())


def item_key(item: dict) -> str:
    return str(item.get("id") or item.get("url") or item.get("title") or "")


def source_text_for(item: dict) -> str:
    raw = item.get("source_text") or ""
    if raw:
        return raw
    return " ".join(part for part in (item.get("title") or "", item.get("summary") or "") if part)


def check_quote(quote: str, source_text: str) -> tuple[bool, str]:
    if not normalize(quote):
        return False, "empty quote"
    if normalize(quote) not in normalize(source_text):
        return False, "quote not found in fetched source text"
    return True, "ok"


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Drop digest items whose quoted passage is not in the fetched source text."
    )
    parser.add_argument("--items", required=True)
    parser.add_argument("--summaries", required=True)
    parser.add_argument("--log", required=True, help="Dated run-log JSON path")
    parser.add_argument("--passed-items", required=True)
    parser.add_argument("--passed-summaries", required=True)
    parser.add_argument("--date", default="")
    args = parser.parse_args()

    items_path = Path(args.items)
    summaries_path = Path(args.summaries)
    if not items_path.is_absolute():
        items_path = ROOT / items_path
    if not summaries_path.is_absolute():
        summaries_path = ROOT / summaries_path

    items_data = load_json(items_path)
    items = as_items(items_data)
    summaries = as_items(load_json(summaries_path))
    by_id = {item_key(row): row for row in summaries if item_key(row)}

    checked = 0
    flagged: list[dict] = []
    kept_items: list[dict] = []
    kept_summaries: list[dict] = []
    for item in items:
        key = item_key(item)
        row = by_id.get(key) or {}
        quote = str(row.get("quote") or "")
        analysis = str(row.get("analysis") or "")
        ok, reason = check_quote(quote, source_text_for(item))
        if not normalize(analysis):
            ok, reason = False, "empty analysis"
        checked += 1
        record = {
            "id": key,
            "title": item.get("title") or "",
            "quote": quote,
            "reason": reason,
        }
        if ok:
            kept_items.append(item)
            kept_summaries.append(row)
        else:
            flagged.append(record)

    first = "zero — no lines flagged"
    if flagged:
        first = f"{flagged[0]['id']}: {flagged[0]['quote']}"

    log = {
        "date": args.date,
        "recorded_at": datetime.now(UTC).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "lines_checked": checked,
        "lines_flagged": len(flagged),
        "first_flagged_line": first,
        "flagged": flagged,
        "kept_count": len(kept_items),
    }
    log_path = Path(args.log)
    if not log_path.is_absolute():
        log_path = ROOT / log_path
    log_path.parent.mkdir(parents=True, exist_ok=True)
    log_path.write_text(json.dumps(log, indent=2) + "\n", encoding="utf-8")

    passed_items_path = Path(args.passed_items)
    passed_summaries_path = Path(args.passed_summaries)
    if not passed_items_path.is_absolute():
        passed_items_path = ROOT / passed_items_path
    if not passed_summaries_path.is_absolute():
        passed_summaries_path = ROOT / passed_summaries_path
    items_out = dict(items_data) if isinstance(items_data, dict) else {"items": kept_items}
    if isinstance(items_data, dict):
        items_out["items"] = kept_items
        items_out["count"] = len(kept_items)
    else:
        items_out = {"items": kept_items, "count": len(kept_items)}
    passed_items_path.parent.mkdir(parents=True, exist_ok=True)
    passed_summaries_path.parent.mkdir(parents=True, exist_ok=True)
    passed_items_path.write_text(json.dumps(items_out, indent=2) + "\n", encoding="utf-8")
    passed_summaries_path.write_text(json.dumps({"items": kept_summaries}, indent=2) + "\n", encoding="utf-8")

    print(log_path)
    print(f"checked={checked} flagged={len(flagged)} kept={len(kept_items)}")
    print(f"first_flagged_line={first}")
    if not kept_items:
        die("every item failed the source check", 1)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
