#!/usr/bin/env python3
from __future__ import annotations

import argparse
import os
import subprocess
import sys
from datetime import date, datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def die(msg: str, code: int = 2) -> None:
    print(f"run_digest: {msg}", file=sys.stderr)
    raise SystemExit(code)


def run(cmd: list[str]) -> None:
    proc = subprocess.run(cmd, cwd=ROOT, check=False)
    if proc.returncode != 0:
        die(f"{Path(cmd[1]).name if len(cmd) > 1 else cmd[0]} failed", proc.returncode)


def main() -> int:
    parser = argparse.ArgumentParser(description="Fetch feeds, summarize, and write an Obsidian daily digest note.")
    parser.add_argument("--feeds", default="")
    parser.add_argument("--out-dir", default="")
    parser.add_argument("--date", default="", help="YYYY-MM-DD (default: today, local)")
    parser.add_argument("--stub", action="store_true", help="Use the stub summarizer (no GEMINI_CMD)")
    parser.add_argument("--max-per-feed", type=int, default=5)
    parser.add_argument("--max-total", type=int, default=20)
    args = parser.parse_args()

    day = args.date or date.today().isoformat()
    if args.date:
        datetime.strptime(args.date, "%Y-%m-%d")

    work = ROOT / "output"
    work.mkdir(parents=True, exist_ok=True)
    items_path = work / "items.json"
    summaries_path = work / "summaries.json"
    feeds = args.feeds or str(ROOT / "feeds.txt")
    out_dir = args.out_dir or os.environ.get("DIGESTS_DIR", "output/digests")

    py = sys.executable
    run(
        [
            py,
            str(ROOT / "scripts" / "fetch.py"),
            "--feeds",
            feeds,
            "--out",
            str(items_path),
            "--max-per-feed",
            str(args.max_per_feed),
            "--max-total",
            str(args.max_total),
        ]
    )
    summarize = [
        py,
        str(ROOT / "scripts" / "summarize.py"),
        "--items",
        str(items_path),
        "--out",
        str(summaries_path),
    ]
    if args.stub:
        summarize.append("--stub")
    run(summarize)
    run(
        [
            py,
            str(ROOT / "scripts" / "write_note.py"),
            "--items",
            str(items_path),
            "--summaries",
            str(summaries_path),
            "--date",
            day,
            "--out-dir",
            out_dir,
        ]
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
