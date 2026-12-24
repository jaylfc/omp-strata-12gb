#!/usr/bin/env bash
# Run the toolcases checker unit tests with the standard library only.
set -euo pipefail
cd "$(dirname "$0")/.."
exec python3 -m unittest discover -s tools/toolcases -p 'test_check.py' -t tools/toolcases -v
