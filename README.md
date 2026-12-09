# workflow-pack-ep03

A starter pack for a daily AI news digest that writes a markdown note into an Obsidian vault.

The pipeline is small: a list of public RSS feeds, a fetch step that dedupes items, a versioned prompt, a pluggable summarize step, and a writer that drops `YYYY-MM-DD.md` into a folder you choose. Each item keeps its source link, a sourced technical analysis line (workflow impact, what breaks, and when to ignore), and a quoted passage from the fetched source. Items whose quote is not found in the fetched text are dropped before the note is written.

Use a paid Gemini API key or the official CLI for real summaries. Personal-login access to Gemini CLI ended on June 18, 2026, so it is not used here. API usage is billed. This repository never stores a key.

## Quick start

```bash
git clone https://github.com/EChezCC/workflow-pack-ep03.git
cd workflow-pack-ep03

# Prove the pipeline with local fixture feeds and a stub summarizer (no API key, no network).
python3 scripts/run_digest.py --stub --feeds fixtures/sample-feeds.txt --date 2026-01-15 --out-dir output/digests
cat output/digests/2026-01-15.md
```

For a live run, keep your key in a password manager and inject it at runtime as an environment variable your official client already supports. Point `GEMINI_CMD` at that client. The command must read the prompt on stdin and write a JSON object with an `items` array to stdout.

```bash
export DIGESTS_DIR="/path/to/your-vault/digests"
export GEMINI_CMD="python3 /path/to/your-gemini-wrapper.py"
python3 scripts/run_digest.py --out-dir "$DIGESTS_DIR"
```

Do not put API keys in the repo, in a note, or on the command line if you can avoid it. `DIGESTS_DIR` can also be passed as `--out-dir`.

### Google AI Ultra plan path: official `agy -p` ($0 extra API cost)

If you have a Google AI Ultra plan, you can use the official, unmodified Antigravity CLI (`agy`) in headless print mode instead of a billed Gemini API key. `scripts/agy_summarizer.py` is a thin bridge: it reads the prompt on stdin, runs `agy --output-format json --disable-slash-commands -p=...` with the plan-included login, checks that the response is a JSON object with an `items` array, and writes that JSON to stdout. It needs no API key.

```bash
export DIGESTS_DIR="/path/to/your-vault/digests"
export GEMINI_CMD='python3.11 scripts/agy_summarizer.py'
python3.11 scripts/run_digest.py --out-dir "$DIGESTS_DIR"
```

- **Python 3.11+** is required for this path.
- Point `AGY_BIN` at the `agy` binary if it is not on `PATH`.
- Set `AGY_USAGE_LOG=/path/to/usage.jsonl` to append one usage record per call (status, duration, token counts).
- `launchd/com.example.ai-digest.plist` is a macOS launchd template that runs the digest daily at 07:00 with this path. Replace the `/path/to/...` placeholders before loading it.

The 2026-12-09 run used this path on the official `agy` CLI (version 1.5.27, Python 3.11.18): 41.3 s wall clock, 6 lines checked, 0 flagged, 6 kept, 22,226 tokens, **$0 extra API cost**. Its outputs are in `logs/2026-12-09-agy-digest.md`, `logs/2026-12-09-agy-source-check.json`, `logs/2026-12-09-agy-usage.jsonl`, and `run_meta.json`.

`GEMINI_CMD` stays a pluggable hook: any command that reads the prompt on stdin and writes a JSON object with an `items` array to stdout can be used, including your own Gemini API wrapper.

## Folder layout

```
.
├── feeds.txt                 # Public RSS sources (Name | URL)
├── fixtures/                 # Local feeds used by tests and CI
├── prompts/summarize.txt     # Versioned summarization prompt
├── templates/digest.md       # Obsidian note template
├── templates/item.md         # One heading, source link, analysis, quote
├── scripts/fetch.py
├── scripts/summarize.py
├── scripts/source_check.py
├── scripts/write_note.py
├── scripts/run_digest.py
├── scripts/agy_summarizer.py # Optional bridge to the official agy -p CLI (Ultra plan)
├── launchd/                  # macOS launchd template for a daily run
├── run_meta.json             # Metadata for the 2026-12-09 agy run
├── tests/
└── .github/workflows/digest.yml
```

## Scripts

- `scripts/fetch.py` — pulls each feed, dedupes by link or id, writes `output/items.json`. HTTP(S) URLs and local fixture files are both supported. A failed feed is skipped; the run fails only if nothing remains.
- `scripts/summarize.py` — renders `prompts/summarize.txt` and calls `GEMINI_CMD`, or `--stub` for a deterministic stand-in. The stub labels itself as a harness stub and intentionally emits one failing quote so the source check can be tested.
- `scripts/source_check.py` — keeps an item only when its quoted passage appears in the fetched source text. Writes a dated run-log JSON with `lines_checked`, `lines_flagged`, and `first_flagged_line` (or an explicit zero-flag statement).
- `scripts/write_note.py` — fills the templates and writes `<out-dir>/YYYY-MM-DD.md` from items that passed the source check.
- `scripts/run_digest.py` — runs fetch, summarize, source-check, and write in order.
- `scripts/agy_summarizer.py` — optional `GEMINI_CMD` bridge to the official unmodified `agy -p` CLI, covered by the Google AI Ultra plan at $0 extra API cost.

Useful flags: `--feeds`, `--date`, `--out-dir`, `--max-per-feed`, `--max-total`, `--stub`.

## Note shape

The writer produces ordinary markdown with YAML frontmatter, one heading per item, the source name and URL, an analysis line, and a quoted passage. Obsidian only needs to open the folder. There is no blank "My take" field.

## GitHub Action

On push to `main`, a daily schedule (`0 12 * * *` UTC), and `workflow_dispatch`, `.github/workflows/digest.yml` fetches the fixture feeds, runs the stub summarizer (including one failing quote), drops the flagged item, and renders a note. No secrets are required. A green run means the pipeline and source check work, not that a model was called.

To run this every morning on a machine you control, schedule `scripts/run_digest.py` yourself and point `--out-dir` at your vault. If that machine is off, no note is written.

## License

MIT. See [LICENSE](LICENSE).
