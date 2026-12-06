#!/usr/bin/env python3
from __future__ import annotations

import argparse
import json
import os
import shlex
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def die(msg: str, code: int = 2) -> None:
    print(f"summarize: {msg}", file=sys.stderr)
    raise SystemExit(code)


def load_items(path: Path) -> list[dict]:
    data = json.loads(path.read_text(encoding="utf-8"))
    if isinstance(data, dict):
        items = data.get("items", [])
    else:
        items = data
    if not isinstance(items, list) or not items:
        die(f"no items in {path}", 1)
    return items


def render_prompt(template: str, items: list[dict]) -> str:
    blocks = []
    for item in items:
        blocks.append(
            "\n".join(
                [
                    f"- id: {item.get('id') or item.get('url') or item.get('title')}",
                    f"  title: {item.get('title', '')}",
                    f"  source: {item.get('source', '')}",
                    f"  url: {item.get('url', '')}",
                    f"  published: {item.get('published', '')}",
                    f"  description: {item.get('summary', '')}",
                ]
            )
        )
    return template.replace("{{items}}", "\n\n".join(blocks))


def stub_summaries(items: list[dict]) -> dict:
    out = []
    for item in items:
        title = item.get("title") or "Untitled item"
        source = item.get("source") or "the source"
        out.append(
            {
                "id": item.get("id") or item.get("url") or title,
                "summary": f"{title} — a brief from {source}. This is a stub sentence for harness tests, not a model summary.",
            }
        )
    return {"items": out}


def parse_model_json(text: str) -> dict:
    text = text.strip()
    if text.startswith("```"):
        lines = text.splitlines()
        if lines and lines[0].startswith("```"):
            lines = lines[1:]
        if lines and lines[-1].strip() == "```":
            lines = lines[:-1]
        text = "\n".join(lines).strip()
    try:
        data = json.loads(text)
    except json.JSONDecodeError as exc:
        die(f"GEMINI_CMD did not return JSON: {exc}", 1)
    if not isinstance(data, dict) or "items" not in data:
        die("GEMINI_CMD JSON must be an object with an items array", 1)
    return data


def run_cmd(command: str, prompt: str, timeout: int) -> str:
    parts = shlex.split(command)
    if not parts:
        die("GEMINI_CMD is empty")
    try:
        proc = subprocess.run(
            parts,
            input=prompt,
            cwd=ROOT,
            check=False,
            capture_output=True,
            text=True,
            timeout=timeout,
        )
    except subprocess.TimeoutExpired:
        die(f"GEMINI_CMD timed out after {timeout}s", 1)
    except FileNotFoundError:
        die(f"command not found: {parts[0]}", 1)
    if proc.returncode != 0:
        err = (proc.stderr or proc.stdout or "").strip()
        die(err or f"GEMINI_CMD exited {proc.returncode}", 1)
    return proc.stdout


def main() -> int:
    parser = argparse.ArgumentParser(description="Summarize fetched items with GEMINI_CMD, or with --stub.")
    parser.add_argument("--items", required=True, help="JSON from fetch.py")
    parser.add_argument("--out", default=str(ROOT / "output" / "summaries.json"))
    parser.add_argument("--prompt", default=str(ROOT / "prompts" / "summarize.txt"))
    parser.add_argument("--stub", action="store_true", help="Write deterministic stub summaries (no model)")
    parser.add_argument("--timeout", type=int, default=180)
    args = parser.parse_args()

    items_path = Path(args.items)
    if not items_path.is_absolute():
        items_path = ROOT / items_path
    prompt_path = Path(args.prompt)
    if not prompt_path.is_absolute():
        prompt_path = ROOT / prompt_path
    items = load_items(items_path)

    if args.stub:
        payload = stub_summaries(items)
    else:
        command = os.environ.get("GEMINI_CMD", "").strip()
        if not command:
            die("set GEMINI_CMD, or pass --stub")
        if not prompt_path.is_file():
            die(f"prompt not found: {prompt_path}")
        prompt = render_prompt(prompt_path.read_text(encoding="utf-8"), items)
        payload = parse_model_json(run_cmd(command, prompt, args.timeout))

    out = Path(args.out)
    if not out.is_absolute():
        out = ROOT / out
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(payload, indent=2) + "\n", encoding="utf-8")
    print(out)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
