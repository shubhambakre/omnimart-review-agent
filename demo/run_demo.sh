#!/usr/bin/env bash
set -euo pipefail

cd "$(dirname "$0")/.."
export DEMO_MOCK_MODE="${DEMO_MOCK_MODE:-true}"

echo "Running OmniMart Production AI Moderation & Triage Demo (DEMO_MOCK_MODE=$DEMO_MOCK_MODE)"
if [ -x ".venv/bin/python" ]; then
  .venv/bin/python demo/run_demo.py "$@"
else
  python3 demo/run_demo.py "$@"
fi
