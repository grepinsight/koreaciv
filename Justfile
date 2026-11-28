# koreaciv: South Korea as a Civilization-style hex map. Python standard library only; no npm.

default:
  @just --list

# Python unit tests, then every node test under web/dev (each is a plain script that exits non-zero on a failure).
test:
  #!/usr/bin/env bash
  set -euo pipefail
  uv run python -m unittest discover -s tests
  shopt -s nullglob
  for t in web/dev/*.test.mjs; do
    node "$t"
  done

# Pyflakes-level errors in Python, a syntax check of every JS file, every relative JS import resolving, and no
# interface text outside the dictionaries (web/dev/i18n.check.mjs says what it can and cannot see).
lint:
  #!/usr/bin/env bash
  set -euo pipefail
  uvx ruff check pipeline tests
  while IFS= read -r f; do
    node --check "$f"
  done < <(git ls-files 'web/*.js' 'web/*.mjs')
  node web/dev/imports.check.mjs
  node web/dev/i18n.check.mjs

# Rebuild web/data from the publishers (cached downloads are reused), then validate it.
build:
  uv run python -m pipeline all

# The same without touching the network: fails if a raw file is not cached.
build-offline:
  uv run python -m pipeline all --offline

# Validate web/data and print the data-quality report.
check:
  uv run python -m pipeline check

# Rewrite the counts, yields, lenses and sources tables of README.md from web/data (a test compares them).
readme:
  uv run python -m pipeline.dev.readme_tables --write

# Serve web/ on 127.0.0.1 with caching off, so a rebuild shows on reload.
serve port='8796':
  uv run python -m pipeline serve --port {{port}}

# Publish web/ to koreaciv.grepinsight.com (static assets only; see wrangler.jsonc).
deploy: test
  npx wrangler deploy
