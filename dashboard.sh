#!/bin/bash
# Launch the Scaleout Utilities dashboard API server.
# Usage: ./dashboard.sh [--port 8787] [--host 0.0.0.0]
cd "$(dirname "$0")"
exec python3 scripts/scaleout_api.py --repo-root . "$@"
