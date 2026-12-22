#!/usr/bin/env bash
# Connect a personal AI agent through the confined browser. Run on the Family Privacy computer.
set -euo pipefail
umask 077
root=$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)
cd "$root"
home=.private/agent-browser
code=.private/agent
export PLAYWRIGHT_BROWSERS_PATH="$root/$home/browsers"

case "${1:-help}" in
install)
  mkdir -p "$home"
  python3 -m venv "$home/env"
  "$home/env/bin/pip" install --quiet --disable-pip-version-check --require-hashes \
    --only-binary=:all: -r requirements-agent.txt
  "$home/env/bin/python" -m playwright install chromium
  echo "Installed. If the browser cannot start on Linux, install its system libraries with:"
  echo "  sudo $root/$home/env/bin/python -m playwright install-deps chromium"
  ;;
connect)
  mkdir -p .private
  # Read from the terminal so the code stays out of the command history.
  IFS= read -rsp "Paste the one-time code: " value
  echo
  if ! [[ "$value" =~ ^[A-Za-z0-9][A-Za-z0-9._-]{0,47}:[A-Za-z0-9_-]{43}$ ]]; then
    echo "That is not a complete code. Copy it again from Action Center." >&2
    exit 1
  fi
  temporary=$(mktemp "$code.XXXXXX")
  printf '%s\n' "$value" >"$temporary"
  mv "$temporary" "$code"
  echo "Saved. Ask your agent to work through your Family Privacy tasks."
  ;;
recipe|cloud)
  IFS=: read -r FP_AGENT_AUDIENCE FP_AGENT_TOKEN < "$code"
  export FP_AGENT_AUDIENCE FP_AGENT_TOKEN
  exec docker compose exec -T -e FP_AGENT_AUDIENCE -e FP_AGENT_TOKEN executor python -m app.visit_agent "$1"
  ;;
coordinated)
  # This bridge exposes only browser_advance. No host browser or local Playwright.
  IFS=: read -r FP_AGENT_AUDIENCE FP_AGENT_TOKEN < "$code"
  export FP_AGENT_AUDIENCE FP_AGENT_TOKEN
  exec docker compose --profile reviewed exec -T -e FP_AGENT_AUDIENCE -e FP_AGENT_TOKEN \
    executor python -m app.agent --coordinated
  ;;
serve)
  [ -x "$home/env/bin/python" ] || { echo "Run: bash tools/agent.sh install" >&2; exit 1; }
  exec "$home/env/bin/python" -m tools.privacy_browser --code-file "$code" "${@:2}"
  ;;
forget)
  rm -f "$code"
  echo "Removed the saved code. Revoke the session in Action Center too."
  ;;
config)
  printf '{"mcpServers":{"family-privacy":{"command":"bash","args":["%s/tools/agent.sh","serve"]}}}\n' "$root"
  ;;
*)
  echo "Usage: bash tools/agent.sh install | connect | serve [--headed] | coordinated | recipe | cloud | config | forget"
  ;;
esac
