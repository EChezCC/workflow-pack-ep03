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
    parser = argparse.ArgumentParser(description="Fetch feeds, summarize, source-check, and write a digest note.")
    parser.add_argument("--feeds", default="")
    parser.add_argument("--out-dir", default="")
    parser.add_argument("--date", default="", help="YYYY-MM-DD (default: today, local)")
    parser.add_argument("--stub", action="store_true", help="Use the stub summarizer (no GEMINI_CMD)")
    parser.add_argument("--max-per-feed", type=int, default=5)
    parser.add_argument("--max-total", type=int, default=20)
    parser.add_argument("--log", default="", help="Source-check run-log JSON path")
    args = parser.parse_args()

    day = args.date or date.today().isoformat()
    if args.date:
        datetime.strptime(args.date, "%Y-%m-%d")

    work = ROOT / "output"
    work.mkdir(parents=True, exist_ok=True)
    items_path = work / "items.json"
    summaries_path = work / "summaries.json"
    passed_items = work / "items-passed.json"
    passed_summaries = work / "summaries-passed.json"
    log_path = Path(args.log) if args.log else ROOT / "logs" / f"source-check-{day}.json"
    if not log_path.is_absolute():
        log_path = ROOT / log_path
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
            str(ROOT / "scripts" / "source_check.py"),
            "--items",
            str(items_path),
            "--summaries",
            str(summaries_path),
            "--log",
            str(log_path),
            "--passed-items",
            str(passed_items),
            "--passed-summaries",
            str(passed_summaries),
            "--date",
            day,
        ]
    )
    run(
        [
            py,
            str(ROOT / "scripts" / "write_note.py"),
            "--items",
            str(passed_items),
            "--summaries",
            str(passed_summaries),
            "--date",
            day,
            "--out-dir",
            out_dir,
        ]
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
