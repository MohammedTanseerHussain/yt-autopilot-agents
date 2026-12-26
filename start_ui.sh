#!/usr/bin/env bash
set -e
cd "$(dirname "$0")"
echo "Starting YT Autopilot Agents Studio UI..."
python3 launch.py "$@"
