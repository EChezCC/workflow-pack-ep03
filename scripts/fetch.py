#!/usr/bin/env python3
from __future__ import annotations

import argparse
import json
import sys
import urllib.error
import urllib.request
from datetime import UTC, datetime
from email.utils import parsedate_to_datetime
from html import unescape
from pathlib import Path
from xml.etree import ElementTree as ET

ROOT = Path(__file__).resolve().parents[1]
ATOM = "http://www.w3.org/2005/Atom"
USER_AGENT = "workflow-pack-ep03/1.0 (feed fetch; +https://github.com/EChezCC/workflow-pack-ep03)"


def die(msg: str, code: int = 2) -> None:
    print(f"fetch: {msg}", file=sys.stderr)
    raise SystemExit(code)


def parse_feeds(path: Path) -> list[tuple[str, str]]:
    feeds: list[tuple[str, str]] = []
    for raw in path.read_text(encoding="utf-8").splitlines():
        line = raw.strip()
        if not line or line.startswith("#"):
            continue
        if "|" in line:
            name, url = [part.strip() for part in line.split("|", 1)]
        else:
            name, url = "", line
        if not url:
            continue
        if not name:
            name = url
        feeds.append((name, url))
    if not feeds:
        die(f"no feeds in {path}")
    return feeds


def resolve_source(url: str, feeds_file: Path) -> tuple[str, Path | None]:
    if url.startswith(("http://", "https://")):
        return url, None
    path = Path(url)
    if not path.is_absolute():
        for base in (feeds_file.parent, ROOT):
            candidate = (base / url).resolve()
            if candidate.is_file():
                return str(candidate), candidate
        path = (ROOT / url).resolve()
    return str(path), path


def load_source(url: str, feeds_file: Path, timeout: int) -> str:
    resolved, local = resolve_source(url, feeds_file)
    if local is not None:
        return local.read_text(encoding="utf-8")
    request = urllib.request.Request(resolved, headers={"User-Agent": USER_AGENT, "Accept": "application/rss+xml, application/atom+xml, application/xml, text/xml"})
    with urllib.request.urlopen(request, timeout=timeout) as response:
        return response.read().decode("utf-8", errors="replace")


def local_name(tag: str) -> str:
    if tag.startswith("{") and "}" in tag:
        return tag.split("}", 1)[1]
    return tag


def child(element: ET.Element, name: str) -> ET.Element | None:
    for item in list(element):
        if local_name(item.tag) == name:
            return item
    return None


def child_text(element: ET.Element, name: str) -> str:
    node = child(element, name)
    if node is None:
        return ""
    text = "".join(node.itertext()).strip()
    return unescape(text)


def link_href(element: ET.Element) -> str:
    for node in list(element):
        if local_name(node.tag) != "link":
            continue
        href = (node.attrib.get("href") or "").strip()
        if href:
            rel = node.attrib.get("rel", "alternate")
            if rel in ("alternate", ""):
                return href
        if (node.text or "").strip():
            return node.text.strip()
    return child_text(element, "link")


def parse_date(value: str) -> str:
    value = value.strip()
    if not value:
        return ""
    try:
        parsed = parsedate_to_datetime(value)
    except (TypeError, ValueError):
        try:
            parsed = datetime.fromisoformat(value)
        except ValueError:
            return value
    if parsed.tzinfo is None:
        parsed = parsed.replace(tzinfo=UTC)
    return parsed.astimezone(UTC).strftime("%Y-%m-%dT%H:%M:%SZ")


def parse_items(xml_text: str, source: str, feed_url: str) -> list[dict[str, str]]:
    try:
        root = ET.fromstring(xml_text)
    except ET.ParseError as exc:
        raise ValueError(f"invalid XML: {exc}") from exc
    items: list[dict[str, str]] = []
    root_name = local_name(root.tag)
    entries: list[ET.Element]
    if root_name == "rss" or child(root, "channel") is not None:
        channel_node = child(root, "channel")
        channel = channel_node if channel_node is not None else root
        if not source or source == feed_url:
            source = child_text(channel, "title") or source or feed_url
        entries = [node for node in list(channel) if local_name(node.tag) == "item"]
        for entry in entries:
            url = child_text(entry, "link") or child_text(entry, "guid")
            title = child_text(entry, "title")
            summary = child_text(entry, "description") or child_text(entry, "summary")
            published = parse_date(child_text(entry, "pubDate") or child_text(entry, "date"))
            guid = child_text(entry, "guid") or url or title
            items.append(make_item(source, feed_url, guid, title, url, summary, published))
    else:
        if not source or source == feed_url:
            source = child_text(root, "title") or source or feed_url
        entries = [node for node in root.iter() if local_name(node.tag) == "entry" and node is not root]
        # Prefer direct children if present
        direct = [node for node in list(root) if local_name(node.tag) == "entry"]
        if direct:
            entries = direct
        for entry in entries:
            url = link_href(entry)
            title = child_text(entry, "title")
            summary = child_text(entry, "summary") or child_text(entry, "content")
            published = parse_date(
                child_text(entry, "updated") or child_text(entry, "published") or child_text(entry, "date")
            )
            guid = child_text(entry, "id") or url or title
            items.append(make_item(source, feed_url, guid, title, url, summary, published))
    return items


def make_item(source: str, feed_url: str, guid: str, title: str, url: str, summary: str, published: str) -> dict[str, str]:
    source_text = " ".join(f"{title}\n{summary}".split())
    return {
        "id": guid or url or title,
        "title": title,
        "url": url,
        "source": source,
        "feed_url": feed_url,
        "summary": " ".join(summary.split()),
        "source_text": source_text,
        "published": published,
    }


def dedupe(items: list[dict[str, str]]) -> list[dict[str, str]]:
    seen: set[str] = set()
    unique: list[dict[str, str]] = []
    for item in items:
        key = (item.get("url") or item.get("id") or "").strip().lower()
        if not key:
            key = (item.get("source", "") + "|" + item.get("title", "")).strip().lower()
        if key in seen:
            continue
        seen.add(key)
        unique.append(item)
    unique.sort(key=lambda item: item.get("published") or "", reverse=True)
    return unique


def fetch_all(feeds_file: Path, timeout: int, max_per_feed: int, max_total: int) -> tuple[list[dict[str, str]], list[str]]:
    errors: list[str] = []
    collected: list[dict[str, str]] = []
    for name, url in parse_feeds(feeds_file):
        try:
            xml_text = load_source(url, feeds_file, timeout)
            batch = parse_items(xml_text, name, url)
            if max_per_feed > 0:
                batch = batch[:max_per_feed]
            collected.extend(batch)
        except (urllib.error.URLError, urllib.error.HTTPError, TimeoutError, ValueError, OSError) as exc:
            errors.append(f"{name}: {exc}")
    items = dedupe(collected)
    if max_total > 0:
        items = items[:max_total]
    return items, errors


def main() -> int:
    parser = argparse.ArgumentParser(description="Fetch RSS/Atom feeds and write a deduped items JSON file.")
    parser.add_argument("--feeds", default=str(ROOT / "feeds.txt"), help="Feeds list (Name | URL)")
    parser.add_argument("--out", default=str(ROOT / "output" / "items.json"))
    parser.add_argument("--timeout", type=int, default=20)
    parser.add_argument("--max-per-feed", type=int, default=5)
    parser.add_argument("--max-total", type=int, default=20)
    args = parser.parse_args()
    feeds_file = Path(args.feeds)
    if not feeds_file.is_absolute():
        feeds_file = (ROOT / feeds_file).resolve()
    if not feeds_file.is_file():
        die(f"feeds list not found: {feeds_file}")
    items, errors = fetch_all(feeds_file, args.timeout, args.max_per_feed, args.max_total)
    for err in errors:
        print(f"fetch: warning: {err}", file=sys.stderr)
    if not items:
        die("no items fetched", 1)
    out = Path(args.out)
    if not out.is_absolute():
        out = ROOT / out
    out.parent.mkdir(parents=True, exist_ok=True)
    payload = {
        "fetched_at": datetime.now(UTC).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "feeds_file": str(feeds_file),
        "count": len(items),
        "items": items,
    }
    out.write_text(json.dumps(payload, indent=2) + "\n", encoding="utf-8")
    print(out)
    print(f"{len(items)} items")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
