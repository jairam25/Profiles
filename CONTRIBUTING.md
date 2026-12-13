# Contributing

Thanks for considering a contribution!

## Getting started

```bash
git clone https://github.com/your-github-username/iggrab.git
cd iggrab
pip install -e ".[dev]"
pytest
ruff check .
```

## Ground rules

- **Python 3.10+** — no code requiring newer versions.
- Keep the CLI surface small: new features should fit the "paste link →
  get everything" philosophy. Post options as flags only when genuinely
  needed; prefer sensible defaults.
- Tests for new code in `tests/`. Unit tests must not touch the network —
  mock instaloader where needed (network behavior is instaloader's domain).
- Run `ruff check .` and `pytest` before pushing; CI enforces both.
- Keep the README's example output in sync with real behavior.

## Suggested good first issues

- More URL form edge cases in `tests/test_urls.py`
- A `--limit N` flag (download only the newest N posts) via
  `posts_download_loop(max_count=N)`
- Translating the CLI help into more languages
