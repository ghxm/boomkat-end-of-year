# /// script
# requires-python = ">=3.12"
# dependencies = ["httpx==0.28.1", "pyjwt[crypto]==2.15.1"]
# [tool.uv]
# exclude-newer = "2026-12-16T00:00:00Z"
# ///
# Writes docs/token.txt, the Apple Music token for the import buttons on the page.
# The token is public, limited to ORIGIN and renewed by .github/workflows/token.yml.
# Usage: uv run --env-file <.env> apple_music/page_token.py

import os

from client import developer_token

ORIGIN = 'https://ghxm.github.io'
VALID = 90 * 24 * 3600
OUT = os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'docs', 'token.txt')


if __name__ == '__main__':
    with open(OUT, 'w') as f:
        f.write(developer_token(VALID, origin=[ORIGIN]))
