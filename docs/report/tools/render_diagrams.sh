#!/usr/bin/env bash
# diagrams/*.mmd → img/*.png (Mermaid CLI). 크롬이 없으면 PUPPETEER_EXECUTABLE 로 Chromium 경로를 준다.
#   PUPPETEER_EXECUTABLE=~/Library/Caches/ms-playwright/chromium_headless_shell-1255/chrome-headless-shell-mac-arm64/chrome-headless-shell \
#     bash docs/report/tools/render_diagrams.sh
set -euo pipefail
cd "$(dirname "$0")/../diagrams"
cfg=$(mktemp)
if [[ -n "${PUPPETEER_EXECUTABLE:-}" ]]; then
  printf '{"executablePath": "%s", "args": ["--no-sandbox"], "headless": "shell"}' "$PUPPETEER_EXECUTABLE" > "$cfg"
else
  printf '{"args": ["--no-sandbox"]}' > "$cfg"
fi
for f in *.mmd; do
  w=1100; [[ $f == fig5-* ]] && w=900
  npx -y @mermaid-js/mermaid-cli@11.4.2 -q -i "$f" -o "../img/${f%.mmd}.png" -c config.json -p "$cfg" -b white -s 2 -w "$w"
done
rm -f "$cfg"
