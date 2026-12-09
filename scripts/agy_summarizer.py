#!/usr/bin/env python3
"""Official unmodified headless Antigravity CLI (agy -p) bridge for summarize.py.

Usage:
  GEMINI_CMD='python3.11 scripts/agy_summarizer.py' python3.11 scripts/run_digest.py
"""
from __future__ import annotations

import json
import os
import re
import shutil
import subprocess
import sys
from datetime import datetime, timezone
from pathlib import Path

AGY_BIN = os.environ.get("AGY_BIN") or shutil.which("agy") or "agy"


def die(msg: str, code: int = 2) -> None:
    print(f"agy_summarizer: {msg}", file=sys.stderr)
    raise SystemExit(code)


def strip_outer_fence(text: str) -> str:
    s = text.strip()
    m = re.fullmatch(r"```[a-zA-Z0-9_-]*\n([\s\S]*?)\n```", s)
    if m:
        return m.group(1).strip()
    return s


def main() -> int:
    prompt = sys.stdin.read().strip()
    if not prompt:
        die("empty prompt on stdin")

    full_prompt = (
        "Do not call tools or read external files. "
        "Return ONLY raw valid JSON matching the exact schema requested below "
        "(no markdown code fences, no prose).\n\n"
        + prompt
    )
    cmd = [
        AGY_BIN,
        "--output-format",
        "json",
        "--disable-slash-commands",
        f"-p={full_prompt}",
    ]
    proc = subprocess.run(
        cmd,
        stdin=subprocess.DEVNULL,
        capture_output=True,
        text=True,
        check=False,
    )
    if proc.returncode != 0:
        err = (proc.stderr or proc.stdout or "").strip()
        die(f"agy exited {proc.returncode}: {err[-400:]}", proc.returncode)

    try:
        payload = json.loads(proc.stdout)
    except json.JSONDecodeError as exc:
        die(f"invalid agy json stdout: {exc}: {proc.stdout[:240]}", 1)

    if payload.get("status") != "SUCCESS":
        die(f"agy status={payload.get('status')}: {str(payload)[:240]}", 1)

    raw_response = strip_outer_fence(str(payload.get("response") or ""))
    try:
        inner = json.loads(raw_response)
    except json.JSONDecodeError as exc:
        die(f"agy response is not valid JSON: {exc}: {raw_response[:240]}", 1)

    if not isinstance(inner, dict) or not isinstance(inner.get("items"), list):
        die("agy response JSON must be an object with an items array", 1)

    usage_log = os.environ.get("AGY_USAGE_LOG", "").strip()
    if usage_log:
        log_path = Path(usage_log)
        log_path.parent.mkdir(parents=True, exist_ok=True)
        entry = {
            "logged_at": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
            "status": payload.get("status"),
            "duration_seconds": payload.get("duration_seconds"),
            "num_turns": payload.get("num_turns"),
            "usage": payload.get("usage"),
        }
        with log_path.open("a", encoding="utf-8") as fh:
            fh.write(json.dumps(entry) + "\n")

    print(json.dumps(inner, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
